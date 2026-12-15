"""Preventive posting gate: review-only, synthetic source. No real ledger writes."""
from datetime import datetime,timezone
from revenueguard.database import connect
from pydantic import BaseModel,Field
from typing import Literal
import uuid
SCHEMA='''CREATE TABLE IF NOT EXISTS posting_proposals(id TEXT PRIMARY KEY,event_id INTEGER NOT NULL REFERENCES events(event_id),kind TEXT NOT NULL CHECK(kind IN ('invoice','commission')),amount_paisa INTEGER NOT NULL CHECK(amount_paisa>0),maker TEXT NOT NULL,checker TEXT,reason TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('Pending','Blocked','Approved','Rejected')),created_at TEXT NOT NULL,decided_at TEXT,decision_note TEXT); CREATE TABLE IF NOT EXISTS posting_audit(id INTEGER PRIMARY KEY AUTOINCREMENT,proposal_id TEXT NOT NULL REFERENCES posting_proposals(id),actor TEXT NOT NULL,status TEXT NOT NULL,note TEXT NOT NULL,at TEXT NOT NULL); CREATE TRIGGER IF NOT EXISTS gate_no_audit_update BEFORE UPDATE ON posting_audit BEGIN SELECT RAISE(ABORT,'Append-only audit'); END; CREATE TRIGGER IF NOT EXISTS gate_no_audit_delete BEFORE DELETE ON posting_audit BEGIN SELECT RAISE(ABORT,'Append-only audit'); END;'''
class Proposal(BaseModel):
    event_id:int=Field(gt=0); kind:Literal['invoice','commission']; amount_paisa:int=Field(gt=0,le=100000000); maker:str=Field(min_length=1,max_length=80)
class Decision(BaseModel):
    checker:str=Field(min_length=1,max_length=80); approve:bool; note:str=Field(min_length=5,max_length=500)
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def initialize(db):
    with connect(db) as c: c.executescript(SCHEMA)
def checks(c,p,ignore=None):
    r=c.execute('SELECT * FROM reconciliation_snapshot WHERE event_id=?',(p['event_id'],)).fetchone()
    if r is None: raise LookupError('Unknown event')
    errors=[]
    if p['kind']=='invoice':
        if r['invoice_count']>0: errors.append('PG01 existing invoice; duplicate blocked')
        if p['amount_paisa']!=r['expected_paisa']: errors.append('PG02 amount differs from effective tariff')
    else:
        if r['channel']!='Retail': errors.append('PG03 non-retail commission ineligible')
        if r['commission_count']>0: errors.append('PG04 existing commission; duplicate blocked')
        if p['amount_paisa']!=r['expected_commission_paisa']: errors.append('PG05 amount differs from approved commission')
    if c.execute("SELECT 1 FROM posting_proposals WHERE event_id=? AND kind=? AND status='Approved' AND id<>?",(p['event_id'],p['kind'],ignore or '')).fetchone(): errors.append('PG06 approved proposal already exists')
    return errors

def submit(db,proposal):
    initialize(db); p=proposal.model_dump(); p['maker']=p['maker'].strip()
    if not p['maker']: raise ValueError('Maker required')
    with connect(db) as c:
        c.execute('BEGIN IMMEDIATE'); errors=checks(c,p); status='Blocked' if errors else 'Pending'; reason='; '.join(errors) if errors else 'Passed preventive checks; awaiting independent review'; pid=str(uuid.uuid4()); t=now(); c.execute('INSERT INTO posting_proposals(id,event_id,kind,amount_paisa,maker,reason,status,created_at) VALUES (?,?,?,?,?,?,?,?)',(pid,p['event_id'],p['kind'],p['amount_paisa'],p['maker'],reason,status,t)); c.execute('INSERT INTO posting_audit(proposal_id,actor,status,note,at) VALUES (?,?,?,?,?)',(pid,p['maker'],status,reason,t)); return dict(c.execute('SELECT * FROM posting_proposals WHERE id=?',(pid,)).fetchone())

def decide(db,pid,decision):
    initialize(db); checker=decision.checker.strip(); note=decision.note.strip()
    if not checker or len(note)<5: raise ValueError('Checker and note required')
    with connect(db) as c:
        c.execute('BEGIN IMMEDIATE'); row=c.execute('SELECT * FROM posting_proposals WHERE id=?',(pid,)).fetchone()
        if row is None: raise LookupError('Proposal not found')
        if row['status']!='Pending': raise ValueError('Only pending proposals may be decided')
        if row['maker'].casefold()==checker.casefold(): raise ValueError('Maker cannot approve or reject their own proposal')
        errors=checks(c,dict(row),pid) if decision.approve else []; status='Blocked' if errors else ('Approved' if decision.approve else 'Rejected'); note=note+('; '+ '; '.join(errors) if errors else ''); t=now(); c.execute('UPDATE posting_proposals SET checker=?,status=?,decided_at=?,decision_note=? WHERE id=?',(checker,status,t,note,pid)); c.execute('INSERT INTO posting_audit(proposal_id,actor,status,note,at) VALUES (?,?,?,?,?)',(pid,checker,status,note,t)); return dict(c.execute('SELECT * FROM posting_proposals WHERE id=?',(pid,)).fetchone())

def listing(db):
    initialize(db)
    with connect(db) as c: return [dict(r) for r in c.execute('SELECT * FROM posting_proposals ORDER BY created_at DESC,id LIMIT 100')]
