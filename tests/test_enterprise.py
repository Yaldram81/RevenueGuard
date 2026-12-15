import json,shutil,sqlite3
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from revenueguard.database import connect
import serve
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'outputs'
@pytest.fixture
def client(tmp_path,monkeypatch):
    p=tmp_path/'assurance.sqlite';shutil.copy2(OUT/'assurance.sqlite',p);monkeypatch.setattr(serve,'DB',p);return TestClient(serve.app),p

def test_gate_and_separation(client):
    c,p=client; h={'X-RG-Local':'1'}; url='/api/posting-proposals'; data={'event_id':24,'kind':'invoice','amount_paisa':35000,'maker':'A'}
    assert c.post(url,json=data).status_code==403
    assert c.post(url,json={**data,'amount_paisa':1},headers=h).json()['status']=='Blocked'
    first=c.post(url,json=data,headers=h).json(); second=c.post(url,json=data,headers=h).json(); assert first['status']==second['status']=='Pending'
    decision={'checker':'a','approve':True,'note':'Reviewed source ledger'}; path=lambda x:url+'/'+x['id']+'/decision'
    assert c.post(path(first),json=decision,headers=h).status_code==422
    decision['checker']='B'; assert c.post(path(first),json=decision,headers=h).json()['status']=='Approved'; assert c.post(path(second),json=decision,headers=h).json()['status']=='Blocked'; assert c.post(path(first),json=decision,headers=h).status_code==422
    with connect(p) as db:
        assert db.execute('SELECT COUNT(*) FROM invoices WHERE event_id=24').fetchone()[0]==0
        with pytest.raises(sqlite3.IntegrityError): db.execute('DELETE FROM posting_audit')

def test_prevent_duplicate_and_report(client):
    c,p=client
    with connect(p) as db: row=db.execute('SELECT event_id,expected_paisa FROM reconciliation_snapshot WHERE invoice_count=1 LIMIT 1').fetchone()
    r=c.post('/api/posting-proposals',headers={'X-RG-Local':'1'},json={'event_id':row[0],'amount_paisa':row[1],'kind':'invoice','maker':'A'}).json(); assert r['status']=='Blocked' and 'PG01' in r['reason']; brief=c.get('/api/cases/RA01-24/brief'); assert brief.status_code==200 and '350.00' in brief.text and 'Not confirmed recovery' in brief.text
    assert c.get('/api/cases/invalid/brief').status_code==404

def test_challenger_and_replay(client):
    c,p=client; m=c.get('/api/model-lab').json(); assert m['chosen']==max(m['validation_ap'],key=m['validation_ap'].get); assert len({v['alerts'] for v in m['equal_budget'].values()})==1; assert m['fixed_threshold'][m['chosen']]['tp']+m['fixed_threshold'][m['chosen']]['fn']==495
    r=c.get('/api/replay').json(); assert r['final_rowwise_equivalence'] and r['duplicate_batch']['status']=='already_applied'; assert r['results'][-1]['exceptions']==8304
    assert c.get('/enterprise').status_code==200

def test_commission_and_rejection(client):
    c,p=client; h={'X-RG-Local':'1'}; u='/api/posting-proposals'
    with connect(p) as db:
        non=db.execute("SELECT event_id FROM reconciliation_snapshot WHERE channel<>'Retail' LIMIT 1").fetchone()[0]
        retail=db.execute("SELECT event_id,expected_commission_paisa FROM reconciliation_snapshot WHERE channel='Retail' AND commission_count>0 LIMIT 1").fetchone()
    r=c.post(u,json={'event_id':non,'kind':'commission','amount_paisa':100,'maker':'A'},headers=h).json();assert r['status']=='Blocked' and 'PG03' in r['reason']
    r=c.post(u,json={'event_id':retail[0],'kind':'commission','amount_paisa':retail[1],'maker':'A'},headers=h).json();assert r['status']=='Blocked' and 'PG04' in r['reason']
    r=c.post(u,json={'event_id':24,'kind':'invoice','amount_paisa':35000,'maker':'A'},headers=h).json();assert c.post(u+'/'+r['id']+'/decision',json={'checker':'B','approve':False,'note':'Rejected by reviewer'},headers=h).json()['status']=='Rejected'
    assert c.post(u,json={'event_id':999999999,'kind':'invoice','amount_paisa':1,'maker':'A'},headers=h).status_code==404

def test_replay_idempotence_and_cutoff(tmp_path):
    from enterprise.replay import start,ingest
    p=tmp_path/'replay.sqlite';source=OUT/'assurance.sqlite';start(source,p);first=ingest(source,p,'2026-10-01');assert first['events']==28428;assert ingest(source,p,'2026-10-01')['status']=='already_applied'
    with pytest.raises(ValueError):ingest(source,p,'2026-09-15')
    with pytest.raises(ValueError):ingest(source,p,'2026-12-16')
    with connect(p) as db:assert db.execute('SELECT COUNT(*) FROM batch_log').fetchone()[0]==1;assert db.execute('SELECT COUNT(*) FROM events').fetchone()[0]==28428

def test_workbook_cached_values():
    from openpyxl import load_workbook
    w=load_workbook(OUT/'RevenueGuard_Reconciliation.xlsx',data_only=True);assert w['Exceptions'].max_row==8308
    assert all(w['Executive'].cell(r,4).value==0 for r in range(5,15));assert all(w['Controls'].cell(r,8).value==0 for r in range(5,13));assert all(w['Evidence sample'].cell(r,7).value==0 for r in range(5,21));assert all(w['QA checks'].cell(r,8).value=='PASS' for r in range(5,13))
