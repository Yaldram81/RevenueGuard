"""Incremental source ingestion and point-in-time full control refresh on a separate replay database."""
from pathlib import Path
import hashlib,json,sqlite3
import pandas as pd
from revenueguard.database import connect, SCHEMA
ROOT=Path(__file__).resolve().parents[1]
LEDGERS={'events':'event_ts','invoices':'invoice_date','payments':'payment_date','commissions':'posting_date','settlements':'settlement_date'}
CUTOFFS=['2026-10-01','2026-11-01','2026-12-01','2026-12-15']
def start(source,target):
    if target.exists(): raise FileExistsError('Choose new replay database; no overwrite')
    with connect(target) as c:
        c.executescript(SCHEMA); c.execute("INSERT INTO config VALUES ('2026-09-01 00:00:00')"); c.executescript((ROOT/'sql/controls.sql').read_text()); c.execute('CREATE TABLE batch_log(batch_id TEXT PRIMARY KEY,cutoff TEXT NOT NULL UNIQUE,digest TEXT NOT NULL,rows_added INTEGER NOT NULL,events INTEGER NOT NULL,exceptions INTEGER NOT NULL,leakage_paisa INTEGER NOT NULL)'); c.execute('CREATE TABLE batch_control(batch_id TEXT REFERENCES batch_log(batch_id),control_id TEXT,count INTEGER,exposure_paisa INTEGER,PRIMARY KEY(batch_id,control_id))')
        with connect(source) as s:
            for t in ['tariffs','customers','partners']:
                rows=s.execute(f'SELECT * FROM {t}').fetchall(); c.executemany(f'INSERT INTO {t} VALUES ({",".join("?" for _ in rows[0])})',[tuple(r) for r in rows])
def ingest(source,target,cutoff):
    end=cutoff+' 00:00:00'; batch_id='replay-'+cutoff
    with connect(source) as s,connect(target) as c:
        c.execute('BEGIN IMMEDIATE'); prior=c.execute('SELECT * FROM batch_log WHERE batch_id=?',(batch_id,)).fetchone()
        if prior: return {'status':'already_applied','batch_id':batch_id}
        begin=c.execute('SELECT cutoff FROM config').fetchone()[0];
        if end<=begin: raise ValueError('Out-of-order cutoff')
        source_end=s.execute('SELECT cutoff FROM config').fetchone()[0]
        if end>source_end: raise ValueError('Replay cannot exceed source snapshot cutoff')
        digest=hashlib.sha256(); count=0
        for table,col in LEDGERS.items():
            lo=begin if table=='events' else begin[:10]; hi=end if table=='events' else end[:10]
            rows=s.execute(f'SELECT * FROM {table} WHERE {col}>=? AND {col}<? ORDER BY 1',(lo,hi)).fetchall(); values=[tuple(r) for r in rows]; digest.update(json.dumps([table,values],separators=(',',':')).encode()); count+=len(rows)
            if rows: c.executemany(f'INSERT INTO {table} VALUES ({",".join("?" for _ in rows[0])})',values)
        c.execute('UPDATE config SET cutoff=?',(end,)); c.execute('DROP TABLE IF EXISTS replay_reconciliation'); c.execute('DROP TABLE IF EXISTS replay_exceptions'); c.execute('CREATE TABLE replay_reconciliation AS SELECT * FROM reconciled'); c.execute('CREATE UNIQUE INDEX replay_event_id ON replay_reconciliation(event_id)'); c.execute('CREATE TABLE replay_exceptions AS SELECT * FROM control_exceptions'); n=c.execute('SELECT COUNT(*) FROM replay_reconciliation').fetchone()[0]; ne=c.execute('SELECT COUNT(*) FROM replay_exceptions').fetchone()[0]; leak=c.execute("SELECT COALESCE(SUM(exposure_paisa),0) FROM replay_exceptions WHERE family='Revenue leakage'").fetchone()[0]; c.execute('INSERT INTO batch_log VALUES(?,?,?,?,?,?,?)',(batch_id,end,digest.hexdigest(),count,n,ne,leak)); c.execute('INSERT INTO batch_control SELECT ?,control_id,COUNT(*),SUM(exposure_paisa) FROM replay_exceptions GROUP BY control_id',(batch_id,)); assert not c.execute('PRAGMA foreign_key_check').fetchall()
        return {'status':'applied','batch_id':batch_id,'rows_added':count,'events':n,'exceptions':ne,'leakage_pkr':leak/100}
def main(out=ROOT/'outputs'):
    out=Path(out); dest=out/'replay'; dest.mkdir(exist_ok=True); source=out/'assurance.sqlite'; target=dest/'replay.sqlite'; start(source,target); results=[ingest(source,target,x) for x in CUTOFFS]; repeated=ingest(source,target,CUTOFFS[-1]); assert repeated['status']=='already_applied'
    with connect(target) as c:
        c.execute('ATTACH DATABASE ? AS original',(str(source),)); assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok';
        for replay,original in [('replay_reconciliation','reconciliation_snapshot'),('replay_exceptions','exceptions_snapshot')]:
            for a,b in [(replay,'original.'+original),('original.'+original,replay)]: assert c.execute(f'SELECT COUNT(*) FROM (SELECT * FROM {a} EXCEPT SELECT * FROM {b})').fetchone()[0]==0
        pd.read_sql_query('SELECT * FROM batch_log ORDER BY cutoff',c).to_csv(dest/'batch_log.csv',index=False); pd.read_sql_query('SELECT * FROM batch_control ORDER BY batch_id,control_id',c).to_csv(dest/'batch_controls.csv',index=False)
    result={'mode':'Historical incremental ingestion; full snapshot control refresh per batch','results':results,'duplicate_batch':repeated,'final_rowwise_equivalence':True,'limitations':'No CDC, source correction/upsert, or streaming; isolated from case workflow.'}; (dest/'verification.json').write_text(json.dumps(result,indent=2)); print(json.dumps(result,indent=2)); return result
if __name__=='__main__': main()
