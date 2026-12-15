import shutil
import json
from pathlib import Path
import sqlite3
import pytest
from fastapi.testclient import TestClient
from revenueguard.database import connect
from revenueguard.generate import generate
from revenueguard.fraud import features
import serve
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'
@pytest.fixture
def db(tmp_path,monkeypatch):
    path=tmp_path/'assurance.sqlite';shutil.copy2(OUT/'assurance.sqlite',path);monkeypatch.setattr(serve,'DB',path);return path

def test_data_integrity_and_cutoff():
    with connect(OUT/'assurance.sqlite') as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
        assert c.execute('SELECT COUNT(*) FROM reconciliation_snapshot').fetchone()[0]==100000
        assert c.execute('SELECT COUNT(*) FROM events WHERE event_ts >= (SELECT cutoff FROM config)').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM payments WHERE payment_date>=date((SELECT cutoff FROM config))').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM reconciliation_snapshot WHERE invoice_count=0 AND billing_mature=0 AND event_id IN (SELECT event_id FROM exceptions_snapshot WHERE control_id=\'RA01\')').fetchone()[0]==0

def test_reconciliation_and_labels():
    s=json.loads((OUT/'summary.json').read_text())
    assert all(r['missed']==0 and r['false_alerts']==0 for r in s['control_verification'])
    with connect(OUT/'assurance.sqlite') as c:
        assert c.execute('SELECT COUNT(*) FROM exceptions_snapshot').fetchone()[0]==s['kpis']['exception_count']
        assert c.execute("SELECT SUM(exposure_paisa) FROM exceptions_snapshot WHERE family='Revenue leakage'").fetchone()[0]==round(s['kpis']['families']['Revenue leakage']*100)
        assert c.execute('SELECT COUNT(*) FROM cases').fetchone()[0]==s['kpis']['exception_count']+s['kpis']['fraud_alerts']
        assert c.execute("SELECT COUNT(*) FROM cases WHERE category='Fraud review' AND exposure_paisa IS NOT NULL").fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM reconciliation_snapshot WHERE commission_count>1 AND event_id IN (SELECT event_id FROM exceptions_snapshot WHERE control_id=\'RA06\')').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM reconciliation_snapshot WHERE date(event_ts)>=\'2026-10-20\' AND tariff_id NOT LIKE \'%-2\'').fetchone()[0]==0

def test_monetary_source_constraints(db):
    with connect(db) as c:
        with pytest.raises(sqlite3.IntegrityError): c.execute('UPDATE invoices SET amount_paisa=-1 WHERE invoice_id=(SELECT MIN(invoice_id) FROM invoices)')
        with pytest.raises(sqlite3.IntegrityError): c.execute('UPDATE case_history SET note=\'rewrite\' WHERE history_id=1')
        with pytest.raises(sqlite3.IntegrityError): c.execute('DELETE FROM case_history WHERE history_id=1')

def test_temporal_metrics():
    s=json.loads((OUT/'summary.json').read_text()); split=s['metrics']['split']; assert sum(split[x] for x in ['train','validation','test'])==100000
    for m in s['metrics']['fixed_threshold'].values():
        assert m['tp']+m['fp']+m['tn']+m['fn']==split['test']
        assert m['tp']+m['fp']==m['alerts']
        assert m['tp']+m['fn']==m['positives']
    assert len(set(m['alerts'] for m in s['metrics']['equal_budget'].values()))==1

def test_case_api_and_workflow(db):
    client=TestClient(serve.app); assert client.get('/api/health').json()['status']=='ok'
    r=client.get('/api/cases?limit=5&category=Revenue%20leakage'); assert r.status_code==200; assert len(r.json()['items'])==5
    case=r.json()['items'][0]; url='/api/cases/'+case['case_id']; d=client.get(url).json(); assert d['evidence']['event_id']==case['event_id']; assert len(d['audit'])==1
    body={'status':'Resolved','assignee':'Analyst A','actor':'Tester','note':'Reconciled sample ledger','version':0}; headers={'X-RG-Local':'1'}
    assert client.patch(url,json=body).status_code==403
    assert client.patch(url,json=body,headers=headers).status_code==422
    body['status']='Investigating'; assert client.patch(url,json=body,headers=headers).status_code==200
    assert client.patch(url,json=body,headers=headers).status_code==409
    body.update(status='Resolved',version=1); done=client.patch(url,json=body,headers=headers); assert done.status_code==200; assert len(done.json()['audit'])==3; assert done.json()['case']['version']==2
    assert client.get('/api/cases?status=Resolved').json()['total']==1
    assert client.get('/api/export/summary.json').status_code==200
    assert client.get('/api/export/assurance.sqlite').status_code==404
    assert client.get('/api/cases/missing').status_code==404

def test_causal_feature_prefix():
    import pandas as pd
    with connect(OUT/'assurance.sqlite') as c:
        small=pd.read_sql_query('SELECT * FROM reconciliation_snapshot ORDER BY event_ts,event_id LIMIT 500',c); customers=pd.read_sql_query('SELECT * FROM customers',c)
    full=features(small,customers); prefix=features(small.iloc[:250],customers)
    assert full.iloc[:250].prior_customer_events.tolist()==prefix.prior_customer_events.tolist()
    assert full.iloc[:250].prior_gap_hours.tolist()==prefix.prior_gap_hours.tolist()
