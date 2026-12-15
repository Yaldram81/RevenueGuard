"""Local-only API and case workbench. Not an authenticated production service."""
from pathlib import Path
from datetime import datetime, timezone
import os, sqlite3
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, FileResponse, PlainTextResponse
from enterprise.gate import Proposal, Decision, submit, decide, listing
from enterprise.report import brief
from pydantic import BaseModel, Field
from revenueguard.controls import CONTROL_CATALOG, FAMILY_DEFINITIONS, get_control_analytics
from revenueguard.database import connect
from revenueguard.etl import get_etl_status
ROOT=Path(__file__).resolve().parent
OUTPUT=Path(os.environ.get('RG_OUTPUT',str(ROOT/'outputs')))
DB=OUTPUT/'assurance.sqlite'
app=FastAPI(title='RevenueGuard AI',version='2.0.0')
ALLOWED={'Open':{'Investigating','False positive'},'Investigating':{'Open','Resolved','False positive'},'Resolved':{'Investigating'},'False positive':{'Investigating'}}
class Change(BaseModel):
    status:str
    assignee:str=Field(max_length=80)
    actor:str=Field(min_length=1,max_length=80)
    note:str=Field(min_length=5,max_length=500)
    version:int=Field(ge=0)
@app.get('/',response_class=HTMLResponse)
def home():
    return (ROOT/'static/dashboard.html').read_text(encoding='utf8').replace('const live=false','const live=true',1).replace('</body>', '<a href="/enterprise" style="position:fixed;bottom:18px;right:18px;background:#0f766e;color:white;padding:12px 18px;border-radius:6px;z-index:10000;text-decoration:none;font:600 13px sans-serif">Enterprise workbench v2</a></body>')
@app.get('/api/health')
def health(): return {'status':'ok','synthetic':True,'mode':'local demo'}
@app.get('/api/etl/health')
def etl_health():
    st=get_etl_status(DB)
    return {'status':st['status'],'initialized':st['initialized'],'watermark':st.get('watermark'),'latest_batch':st['runs'][0] if st.get('runs') else None,'quarantine_summary':st.get('quarantine_summary',[])}
@app.get('/api/etl/runs')
def etl_runs():
    return get_etl_status(DB)
@app.get('/api/controls/catalog')
def controls_catalog():
    from dataclasses import asdict
    return {'version':'2.0.0','family_definitions':FAMILY_DEFINITIONS,'controls':[asdict(c) for c in CONTROL_CATALOG]}
@app.get('/api/controls/runs')
def controls_runs():
    with connect(DB) as c:
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='control_runs'").fetchone() is None:
            return {'initialized':False,'runs':[]}
        runs=[dict(r) for r in c.execute('SELECT * FROM control_runs ORDER BY started_at DESC LIMIT 25').fetchall()]
        for r in runs:
            r['stats']=[dict(s) for s in c.execute('SELECT * FROM control_run_stats WHERE run_id=? ORDER BY control_id',(r['run_id'],)).fetchall()]
        return {'initialized':True,'runs':runs}
@app.get('/api/controls/analytics')
def controls_analytics(family:str='',control_id:str='',start:str='',end:str='',region:str='',product:str='',channel:str=''):
    return get_control_analytics(DB,family=family,control_id=control_id,start=start,end=end,region=region,product=product,channel=channel)
@app.get('/api/cases')
def cases(status:str='',category:str='',region:str='',product:str='',start:str='',end:str='',q:str='',limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0)):
    where=[]; args=[]
    for value,col in [(status,'c.status'),(category,'c.category'),(region,'e.region'),(product,'e.product')]:
        if value: where.append(col+'=?'); args.append(value)
    if start: where.append('date(e.event_ts)>=?');args.append(start)
    if end: where.append('date(e.event_ts)<=?');args.append(end)
    if q: where.append('(c.case_id LIKE ? OR c.title LIKE ? OR c.assignee LIKE ?)');args.extend(['%'+q[:80]+'%']*3)
    clause=' WHERE '+' AND '.join(where) if where else ''; join=' FROM cases c JOIN events e ON e.event_id=c.event_id'
    with connect(DB) as c:
        total=c.execute('SELECT COUNT(*)'+join+clause,args).fetchone()[0]
        rows=c.execute('SELECT c.*,e.region,e.product,e.event_ts'+join+clause+" ORDER BY CASE c.status WHEN 'Open' THEN 0 WHEN 'Investigating' THEN 1 ELSE 2 END,CASE c.severity WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END,COALESCE(c.exposure_paisa,0) DESC,c.case_id LIMIT ? OFFSET ?",args+[limit,offset]).fetchall()
    return {'total':total,'items':[dict(r) for r in rows]}
@app.get('/api/cases/{case_id}')
def detail(case_id:str):
    with connect(DB) as c:
        case=c.execute('SELECT * FROM cases WHERE case_id=?',(case_id,)).fetchone()
        if case is None: raise HTTPException(404,'Case not found')
        event=case['event_id']; evidence=c.execute('SELECT * FROM reconciliation_snapshot WHERE event_id=?',(event,)).fetchone()
        fraud=c.execute('SELECT * FROM fraud_scores WHERE event_id=?',(event,)).fetchone()
        invoices=c.execute('SELECT * FROM invoices WHERE event_id=?',(event,)).fetchall(); payments=c.execute('SELECT p.* FROM payments p JOIN invoices i ON p.invoice_id=i.invoice_id WHERE i.event_id=?',(event,)).fetchall()
        commissions=c.execute('SELECT * FROM commissions WHERE event_id=?',(event,)).fetchall(); settlements=c.execute('SELECT * FROM settlements WHERE event_id=?',(event,)).fetchall()
        audit=c.execute('SELECT * FROM case_history WHERE case_id=? ORDER BY history_id DESC',(case_id,)).fetchall()
    return {'case':dict(case),'evidence':dict(evidence),'fraud':dict(fraud) if fraud else None,'ledgers':{'invoices':[dict(r) for r in invoices],'payments':[dict(r) for r in payments],'commissions':[dict(r) for r in commissions],'settlements':[dict(r) for r in settlements]},'audit':[dict(r) for r in audit]}
@app.patch('/api/cases/{case_id}')
def change(case_id:str,body:Change,request:Request):
    # Browser cross-origin writes blocked by required custom header; no CORS enabled.
    if request.headers.get('x-rg-local')!='1': raise HTTPException(403,'Local application header required')
    if not body.actor.strip() or len(body.note.strip())<5: raise HTTPException(422,'Actor and investigation note are required')
    if body.status not in ALLOWED: raise HTTPException(422,'Invalid status')
    with connect(DB) as c:
        c.execute('BEGIN IMMEDIATE'); row=c.execute('SELECT * FROM cases WHERE case_id=?',(case_id,)).fetchone()
        if row is None: raise HTTPException(404,'Case not found')
        if row['version']!=body.version: raise HTTPException(409,'Case changed; reload and retry')
        if body.status!=row['status'] and body.status not in ALLOWED[row['status']]: raise HTTPException(422,'Invalid status transition')
        if body.status=='Investigating' and not body.assignee.strip(): raise HTTPException(422,'Assign an owner before investigating')
        now=datetime.now(timezone.utc).isoformat(timespec='seconds')
        c.execute('UPDATE cases SET status=?,assignee=?,updated_at=?,version=version+1 WHERE case_id=?',(body.status,body.assignee.strip(),now,case_id))
        c.execute('INSERT INTO case_history(case_id,old_status,new_status,actor,note,changed_at,old_assignee,new_assignee) VALUES (?,?,?,?,?,?,?,?)',(case_id,row['status'],body.status,body.actor.strip(),body.note.strip(),now,row['assignee'],body.assignee.strip()))
    return detail(case_id)
@app.get('/api/export/{name}')
def export(name:str):
    if name not in {'control_exceptions.csv','control_summary.csv','daily_kpis.csv','fraud_scores.csv.gz','fraud_metrics.csv','control_verification.csv','summary.json','transaction_cube.csv','exception_cube.csv'}: raise HTTPException(404,'Export not available')
    return FileResponse(OUTPUT/name,filename=name)
@app.get('/enterprise',response_class=HTMLResponse)
def enterprise_home(): return (ROOT/'static/enterprise.html').read_text()
@app.get('/api/model-lab')
def model_lab():
    import json
    return json.loads((OUTPUT/'model_lab/evaluation.json').read_text())
@app.get('/api/replay')
def replay_summary():
    import json
    return json.loads((OUTPUT/'replay/verification.json').read_text())
@app.get('/api/cases/{case_id}/brief',response_class=PlainTextResponse)
def case_brief(case_id:str): return brief(detail(case_id))
@app.get('/api/posting-proposals')
def proposals(): return listing(DB)
@app.post('/api/posting-proposals')
def propose(body:Proposal,request:Request):
    if request.headers.get('x-rg-local')!='1': raise HTTPException(403,'Local header required')
    try: return submit(DB,body)
    except LookupError as e: raise HTTPException(404,str(e))
    except ValueError as e: raise HTTPException(422,str(e))
@app.post('/api/posting-proposals/{pid}/decision')
def decision(pid:str,body:Decision,request:Request):
    if request.headers.get('x-rg-local')!='1': raise HTTPException(403,'Local header required')
    try: return decide(DB,pid,body)
    except LookupError as e: raise HTTPException(404,str(e))
    except ValueError as e: raise HTTPException(422,str(e))
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8000)
