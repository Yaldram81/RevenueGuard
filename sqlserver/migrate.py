"""Optional SQL Server migration; requires a dedicated empty database and pyodbc. No SQL Server in test environment."""
from pathlib import Path
import os,sqlite3,re,argparse
ROOT=Path(__file__).resolve().parents[1]
TABLES=['config','tariffs','customers','partners','events','invoices','payments','commissions','settlements']
def main(source):
    import pyodbc
    cs=os.environ.get('RG_SQLSERVER_CONNECTION');
    if not cs: raise SystemExit('Set RG_SQLSERVER_CONNECTION to a dedicated empty database connection string (do not commit it).')
    s=sqlite3.connect(f'file:{Path(source).resolve().as_posix()}?mode=ro',uri=True); target=pyodbc.connect(cs,autocommit=False); q=target.cursor()
    try:
        db=q.execute('SELECT DB_NAME()').fetchone()[0]
        if db.lower() in ('master','model','msdb','tempdb'): raise RuntimeError('System database forbidden')
        if q.execute("SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0").fetchone()[0]: raise RuntimeError('Target must be an empty dedicated database')
        q.execute((ROOT/'sqlserver/schema.sql').read_text())
        for t in TABLES:
            rows=s.execute(f'SELECT * FROM {t}'); cols=[d[0] for d in rows.description]; marks=','.join('?' for _ in cols); n=0
            while batch:=rows.fetchmany(2000):
                q.executemany(f'INSERT INTO dbo.{t} ({",".join(cols)}) VALUES ({marks})',batch); n+=len(batch)
            assert q.execute(f'SELECT COUNT_BIG(*) FROM dbo.{t}').fetchone()[0]==n;print(t,n)
        for file in [ROOT/'sql/sql_server_reference.sql',ROOT/'sqlserver/reporting.sql']:
            for batch in re.split(r'^\s*GO\s*$',file.read_text(),flags=re.M|re.I):
                if batch.strip():q.execute(batch)
        local=list(s.execute('SELECT control_id,COUNT(*),SUM(exposure_paisa) FROM exceptions_snapshot GROUP BY control_id ORDER BY control_id')); remote=[tuple(x) for x in q.execute('SELECT control_id,COUNT_BIG(*),SUM(exposure_paisa) FROM dbo.control_exceptions_reference GROUP BY control_id ORDER BY control_id').fetchall()]; assert local==remote,(local,remote)
        assert q.execute('SELECT COUNT_BIG(*) FROM dbo.reconciliation_snapshot_reference').fetchone()[0]==s.execute('SELECT COUNT(*) FROM reconciliation_snapshot').fetchone()[0]
        target.commit();print('Committed: row counts and all control totals agree with SQLite snapshot.')
    except BaseException:
        target.rollback();raise
    finally: target.close();s.close()
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',default=str(ROOT/'outputs/assurance.sqlite'));main(p.parse_args().source)
