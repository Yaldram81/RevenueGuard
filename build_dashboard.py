"""Build portable dashboard HTML with compressed dimensional aggregates and sample evidence."""
from pathlib import Path
import json, argparse
import pandas as pd
from revenueguard.database import connect
ROOT=Path(__file__).resolve().parent

def build(out):
    out=Path(out); summary=json.loads((out/'summary.json').read_text()); scope=pd.read_csv(out/'transaction_cube.csv'); ex=pd.read_csv(out/'exception_cube.csv')
    scope=scope.groupby(['date','region','product'],as_index=False)[['events','expected_paisa','primary_billed_paisa']].sum(); ex=ex.groupby(['date','region','product','control_id','family'],as_index=False)[['count','exposure_paisa']].sum()
    samples=[]; details={}
    with connect(out/'assurance.sqlite') as c:
        for control in [x['id'] for x in summary['controls']]+['FR01']:
            samples.extend(dict(r) for r in c.execute('SELECT c.*,e.region,e.product,e.event_ts FROM cases c JOIN events e ON c.event_id=e.event_id WHERE control_id=? ORDER BY COALESCE(exposure_paisa,0) DESC,c.case_id LIMIT 8',(control,)))
        for case in samples:
            eid=case['event_id']; e=dict(c.execute('SELECT * FROM reconciliation_snapshot WHERE event_id=?',(eid,)).fetchone()); f=c.execute('SELECT * FROM fraud_scores WHERE event_id=?',(eid,)).fetchone(); audit=[dict(r) for r in c.execute('SELECT * FROM case_history WHERE case_id=? ORDER BY history_id DESC',(case['case_id'],))]
            ledgers={name:[dict(r) for r in c.execute(q,(eid,))] for name,q in [('invoices','SELECT * FROM invoices WHERE event_id=?'),('payments','SELECT p.* FROM payments p JOIN invoices i ON p.invoice_id=i.invoice_id WHERE i.event_id=?'),('commissions','SELECT * FROM commissions WHERE event_id=?'),('settlements','SELECT * FROM settlements WHERE event_id=?')]}
            details[case['case_id']]={'case':case,'evidence':e,'fraud':dict(f) if f else None,'ledgers':ledgers,'audit':audit}
    payload={'summary':summary,'scope':scope.values.tolist(),'exceptions':ex.values.tolist(),'sample':samples,'sampleDetails':details}
    html=(ROOT/'static/dashboard_template.html').read_text().replace('__DATA__',json.dumps(payload,separators=(',',':')).replace('</','<\\/')); (ROOT/'static/dashboard.html').write_text(html)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',default=str(ROOT/'outputs'));a=p.parse_args();build(a.output)
