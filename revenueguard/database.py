"""SQLite source ledger, control results and append-only case history."""
from pathlib import Path
import sqlite3
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
SCHEMA='''
PRAGMA foreign_keys=ON;
CREATE TABLE config(cutoff TEXT NOT NULL);
CREATE TABLE tariffs(tariff_id TEXT PRIMARY KEY, product TEXT NOT NULL, effective_date TEXT NOT NULL, unit_price_paisa INTEGER NOT NULL CHECK(unit_price_paisa>0), commission_bps INTEGER NOT NULL CHECK(commission_bps BETWEEN 0 AND 10000), UNIQUE(product,effective_date));
CREATE TABLE customers(customer_id INTEGER PRIMARY KEY, home_region TEXT NOT NULL, activation_date TEXT NOT NULL);
CREATE TABLE partners(partner_id INTEGER PRIMARY KEY, region TEXT NOT NULL);
CREATE TABLE events(event_id INTEGER PRIMARY KEY, event_ts TEXT NOT NULL, customer_id INTEGER NOT NULL REFERENCES customers(customer_id), product TEXT NOT NULL, channel TEXT NOT NULL, region TEXT NOT NULL, partner_id INTEGER NOT NULL REFERENCES partners(partner_id), units INTEGER NOT NULL CHECK(units>0), failed_attempts INTEGER NOT NULL CHECK(failed_attempts>=0), device_changed INTEGER NOT NULL CHECK(device_changed IN(0,1)));
CREATE TABLE invoices(invoice_id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(event_id), invoice_date TEXT NOT NULL, due_date TEXT NOT NULL, amount_paisa INTEGER NOT NULL CHECK(amount_paisa>=0));
CREATE TABLE payments(payment_id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(invoice_id), payment_date TEXT NOT NULL, amount_paisa INTEGER NOT NULL CHECK(amount_paisa>=0));
CREATE TABLE commissions(commission_id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(event_id), partner_id INTEGER NOT NULL REFERENCES partners(partner_id), posting_date TEXT NOT NULL, amount_paisa INTEGER NOT NULL CHECK(amount_paisa>=0));
CREATE TABLE settlements(settlement_id INTEGER PRIMARY KEY, event_id INTEGER UNIQUE NOT NULL REFERENCES events(event_id), partner_id INTEGER NOT NULL REFERENCES partners(partner_id), settlement_date TEXT NOT NULL, expected_paisa INTEGER NOT NULL CHECK(expected_paisa>=0), received_paisa INTEGER NOT NULL CHECK(received_paisa>=0));
CREATE INDEX ix_tariffs_product ON tariffs(product,effective_date);
CREATE INDEX ix_events_date ON events(event_ts);
CREATE INDEX ix_invoices_event ON invoices(event_id);
CREATE INDEX ix_payments_invoice ON payments(invoice_id);
CREATE INDEX ix_commissions_event ON commissions(event_id);
CREATE TABLE cases(case_id TEXT PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(event_id), control_id TEXT NOT NULL, category TEXT NOT NULL, title TEXT NOT NULL, exposure_paisa INTEGER, severity TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open','Investigating','Resolved','False positive')), assignee TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0, UNIQUE(event_id,control_id));
CREATE INDEX ix_cases_status ON cases(status,severity);
CREATE TABLE case_history(history_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(case_id), old_status TEXT NOT NULL, new_status TEXT NOT NULL, actor TEXT NOT NULL, note TEXT NOT NULL, changed_at TEXT NOT NULL, old_assignee TEXT NOT NULL, new_assignee TEXT NOT NULL);
CREATE TRIGGER history_no_update BEFORE UPDATE ON case_history BEGIN SELECT RAISE(ABORT,'Audit history is append-only'); END;
CREATE TRIGGER history_no_delete BEFORE DELETE ON case_history BEGIN SELECT RAISE(ABORT,'Audit history is append-only'); END;
'''

def connect(path):
    c=sqlite3.connect(path,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c

def init_db(path,tables,cutoff):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists(): path.unlink() # caller writes into a new staging directory; do not overwrite case DB without explicit rebuild
    with connect(path) as c:
        c.executescript(SCHEMA); c.execute('INSERT INTO config VALUES (?)',(cutoff,))
        for name,frame in tables.items(): frame.to_sql(name,c,if_exists='append',index=False)
        c.executescript((ROOT/'sql/controls.sql').read_text())
        # materialize immutable snapshot evidence once for reproducible dashboard and quick case detail.
        c.executescript('CREATE TABLE reconciliation_snapshot AS SELECT * FROM reconciled; CREATE UNIQUE INDEX ix_snapshot_event ON reconciliation_snapshot(event_id); CREATE TABLE exceptions_snapshot AS SELECT * FROM control_exceptions; CREATE INDEX ix_exceptions_event ON exceptions_snapshot(event_id);')
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
        assert c.execute('SELECT COUNT(*) FROM reconciliation_snapshot').fetchone()[0]==len(tables['events'])

def seed_cases(path,exceptions,alerts,cutoff):
    # Scores are review signals; ML cases deliberately have null monetary exposure.
    def severity(x): return 'High' if x>=50000 else ('Medium' if x>=10000 else 'Low')
    rows=[(f'{r.control_id}-{r.event_id}',int(r.event_id),r.control_id,r.family,r.control_name,int(r.exposure_paisa),severity(r.exposure_paisa),cutoff,cutoff) for r in exceptions.itertuples()]
    rows += [(f'FR01-{r.event_id}',int(r.event_id),'FR01','Fraud review','Behavioral anomaly review',None,'High' if r.score_percentile>=.99 else 'Medium',cutoff,cutoff) for r in alerts.itertuples()]
    with connect(path) as c:
        c.executemany('INSERT INTO cases(case_id,event_id,control_id,category,title,exposure_paisa,severity,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)',rows)
        c.executemany('INSERT INTO case_history(case_id,old_status,new_status,actor,note,changed_at,old_assignee,new_assignee) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',[(r[0],'','Open','system','Snapshot control exception or ML review signal',cutoff,'','') for r in rows])
