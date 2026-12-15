"""Reproduce a complete snapshot in a new directory; never overwrite case history."""
from pathlib import Path
import argparse, json, hashlib, time, platform
import pandas as pd
import sklearn, joblib
from revenueguard.generate import generate, AS_OF
from revenueguard.database import init_db, connect, seed_cases
from revenueguard.fraud import run
ROOT=Path(__file__).resolve().parent

def money(i): return round(float(i)/100,2)

def main(n,seed,dest):
    dest=Path(dest).resolve(); dest.mkdir(parents=True,exist_ok=True)
    if (dest/'assurance.sqlite').exists(): raise SystemExit('Refusing to overwrite existing case database. Choose a new --output directory.')
    start=time.monotonic(); tables,labels=generate(n,seed); cutoff=str(AS_OF); db=dest/'assurance.sqlite'; init_db(db,tables,cutoff)
    with connect(db) as c:
        snapshot=pd.read_sql_query('SELECT * FROM reconciliation_snapshot ORDER BY event_id',c); exceptions=pd.read_sql_query('SELECT * FROM exceptions_snapshot ORDER BY event_id,control_id',c)
    model,scores,metrics=run(snapshot,tables['customers'],labels,seed)
    alerts=scores[scores.hybrid_alert==1].copy(); seed_cases(db,exceptions,alerts,cutoff)
    merged=exceptions.merge(snapshot[['event_id','event_ts','region','product','channel','partner_id']],on='event_id',validate='many_to_one'); merged['exposure_pkr']=merged.exposure_paisa/100
    labels.to_csv(dest/'simulation_labels.csv.gz',index=False,compression={'method':'gzip','mtime':0}); scores.to_csv(dest/'holdout_evaluation.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    scores.drop(columns='fraud_label').to_csv(dest/'fraud_scores.csv.gz',index=False,compression={'method':'gzip','mtime':0}); merged.to_csv(dest/'control_exceptions.csv',index=False)
    with connect(db) as c:
        c.execute('CREATE TABLE fraud_scores(event_id INTEGER PRIMARY KEY REFERENCES events(event_id), rules_score REAL NOT NULL, isolation_forest_score REAL NOT NULL, hybrid_score REAL NOT NULL, hybrid_alert INTEGER NOT NULL, score_percentile REAL NOT NULL, risk_indicators TEXT NOT NULL)')
        scores[['event_id','rules_score','isolation_forest_score','hybrid_score','hybrid_alert','score_percentile','risk_indicators']].to_sql('fraud_scores',c,if_exists='append',index=False)
        integrity=c.execute('PRAGMA integrity_check').fetchone()[0]; assert integrity=='ok'
    joblib.dump(model,dest/'isolation_forest.joblib',compress=3)
    base=snapshot.merge(labels,on='event_id',validate='one_to_one')
    truth={'RA01':(base.billing_scenario=='missing_bill')&(base.billing_mature==1),'RA02':base.billing_scenario=='underbill','RA03':base.billing_scenario=='overbill','RA04':base.billing_scenario=='duplicate_bill','RA05':(base.payment_scenario.isin(['missing_payment','partial_payment']))&(base.payment_overdue==1)&(base.invoice_count>0),'RA06':base.commission_scenario=='commission_overpay','RA07':base.commission_scenario=='duplicate_commission','RA08':base.settlement_scenario=='settlement_shortfall'}
    checks=[]
    for control,mask in truth.items():
        expected=set(base.loc[mask,'event_id']); found=set(exceptions.loc[exceptions.control_id==control,'event_id']); checks.append({'control_id':control,'eligible_planted':len(expected),'flagged':len(found),'matched':len(expected&found),'false_alerts':len(found-expected),'missed':len(expected-found)})
    assert all(c['false_alerts']==c['missed']==0 for c in checks),checks
    control_summary=[]
    for (cid,name,family),d in merged.groupby(['control_id','control_name','family']): control_summary.append({'id':cid,'name':name,'family':family,'count':int(len(d)),'exposure_pkr':money(d.exposure_paisa.sum())})
    families={k:money(v) for k,v in merged.groupby('family').exposure_paisa.sum().items()}
    daily=snapshot.assign(date=snapshot.event_ts.str[:10]).groupby('date').agg(events=('event_id','size'),expected_paisa=('expected_paisa','sum'),primary_billed_paisa=('primary_billed_paisa','sum')).reset_index()
    leak=merged[merged.family=='Revenue leakage'].assign(date=lambda x:x.event_ts.str[:10]).groupby('date').exposure_paisa.sum(); daily['leakage_pkr']=daily.date.map(leak).fillna(0)/100; daily['expected_pkr']=daily.expected_paisa/100; daily['primary_billed_pkr']=daily.primary_billed_paisa/100
    region=merged.groupby(['region','family']).agg(count=('event_id','size'),exposure_pkr=('exposure_pkr','sum')).reset_index()
    egroup=merged.assign(date=merged.event_ts.str[:10]).groupby(['date','region','product','channel','control_id','family']).agg(count=('event_id','size'),exposure_paisa=('exposure_paisa','sum')).reset_index()
    scope=snapshot.assign(date=snapshot.event_ts.str[:10]).groupby(['date','region','product','channel']).agg(events=('event_id','size'),expected_paisa=('expected_paisa','sum'),primary_billed_paisa=('primary_billed_paisa','sum')).reset_index()
    data={'meta':{'project':'RevenueGuard AI','version':'1.0.0','seed':seed,'cutoff':cutoff,'events':n,'customers':len(tables['customers']),'partners':len(tables['partners']),'synthetic':True,'currency':'PKR','runtime_seconds':round(time.monotonic()-start,2),'python':platform.python_version(),'sklearn':sklearn.__version__,'sqlite_integrity':integrity},'kpis':{'expected_pkr':money(snapshot.expected_paisa.sum()),'billed_pkr':money(snapshot.billed_paisa.sum()),'primary_billed_pkr':money(snapshot.primary_billed_paisa.sum()),'exception_events':int(exceptions.event_id.nunique()),'exception_count':len(exceptions),'fraud_alerts':len(alerts),'families':families,'leakage_rate':float(merged.loc[merged.family=='Revenue leakage','exposure_paisa'].sum()/snapshot.expected_paisa.sum())},'controls':control_summary,'control_verification':checks,'daily':daily[['date','events','expected_pkr','primary_billed_pkr','leakage_pkr']].to_dict('records'),'region':region.to_dict('records'),'metrics':metrics,'ledger_counts':{k:len(v) for k,v in tables.items()}}
    (dest/'summary.json').write_text(json.dumps(data,indent=2)); egroup.to_csv(dest/'exception_cube.csv',index=False); scope.to_csv(dest/'transaction_cube.csv',index=False); daily.to_csv(dest/'daily_kpis.csv',index=False); pd.DataFrame(control_summary).to_csv(dest/'control_summary.csv',index=False); pd.DataFrame(checks).to_csv(dest/'control_verification.csv',index=False)
    pd.DataFrame(metrics['fixed_threshold']).T.to_csv(dest/'fraud_metrics.csv'); print(json.dumps({'meta':data['meta'],'kpis':data['kpis'],'controls':control_summary,'control_verification':checks,'metrics':metrics['fixed_threshold'],'split':metrics['split']},indent=2))
    files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dest.iterdir()) if p.is_file()}; (dest/'manifest.json').write_text(json.dumps({'sha256':files,'note':'Database hash represents the original snapshot; changes to case state will change it.'},indent=2))
    return data
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--events',type=int,default=100000); p.add_argument('--seed',type=int,default=42); p.add_argument('--output',default=str(ROOT/'outputs')); a=p.parse_args()
    if a.events<5000: p.error('At least 5,000 events required for the temporal evaluation.')
    main(a.events,a.seed,a.output)
