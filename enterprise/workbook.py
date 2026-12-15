"""Excel assurance pack, driven by independently reconciled CSV and SQLite outputs."""
from pathlib import Path
import json,datetime
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table,TableStyleInfo
from openpyxl.formatting.rule import CellIsRule
from openpyxl.chart import LineChart,Reference
from openpyxl.comments import Comment
from revenueguard.database import connect
ROOT=Path(__file__).resolve().parents[1]
NAVY='143447'; TEAL='087F83'; GREEN='008000'; GRAY='596B78'; BLACK='17232D'; ORANGE='BA631D'; BLUE='2454B2'; LIGHT='E9F2F3'; PALE='F8E8D6'; WHITE='FFFFFF'
MONEY='#,##0.00;[Red](#,##0.00);"-"'; INT='#,##0;[Red](#,##0);"-"'; PCT='0.0%;[Red](0.0%);"-"'
def write(out=ROOT/'outputs'):
    out=Path(out); w=Workbook(); w.remove(w.active); s=json.loads((out/'summary.json').read_text()); exc=pd.read_csv(out/'control_exceptions.csv'); day=pd.read_csv(out/'daily_kpis.csv'); checks=pd.read_csv(out/'control_verification.csv'); lab=json.loads((out/'model_lab/evaluation.json').read_text())
    def sheet(name,title,subtitle,widths):
        ws=w.create_sheet(name); ws.sheet_view.showGridLines=False; ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=len(widths)); c=ws.cell(1,1,title); c.fill=PatternFill('solid',fgColor=NAVY); c.font=Font(name='Aptos',size=17,bold=True,color=WHITE); c.alignment=Alignment(vertical='center');ws.row_dimensions[1].height=34; ws.merge_cells(start_row=2,start_column=1,end_row=2,end_column=len(widths)); ws.cell(2,1,subtitle).font=Font(name='Aptos',size=10,color=GRAY);ws.cell(2,1).alignment=Alignment(wrap_text=True,vertical='center');ws.row_dimensions[2].height=30
        for i,width in enumerate(widths,1): ws.column_dimensions[get_column_letter(i)].width=width
        ws.freeze_panes='A5'; return ws
    def put(ws,row,col,value,kind='static',fmt=None,source=None):
        c=ws.cell(row,col,value); c.font=Font(name='Aptos',size=10,color={'static':GRAY,'import':GREEN,'formula':BLACK,'input':BLUE,'caution':ORANGE}.get(kind,BLACK));c.alignment=Alignment(vertical='center',wrap_text=isinstance(value,str) and not value.startswith('='));c.number_format=fmt or 'General';
        if source: c.comment=Comment(source,'RevenueGuard AI')
        return c
    def hdr(ws,labels,row=4):
        for i,label in enumerate(labels,1):
            c=ws.cell(row,i,label);c.fill=PatternFill('solid',fgColor=TEAL);c.font=Font(name='Aptos',bold=True,color=WHITE,size=10);c.alignment=Alignment(wrap_text=True,vertical='center')
        ws.row_dimensions[row].height=30
    def table(ws,name,last,cols):
        t=Table(displayName=name,ref=f'A4:{get_column_letter(cols)}{last}'); t.tableStyleInfo=TableStyleInfo(name='TableStyleMedium2',showFirstColumn=False,showLastColumn=False,showRowStripes=True,showColumnStripes=False); ws.add_table(t)
    guide=sheet('Read me','RevenueGuard AI | Assurance workbook','Synthetic telecom data only. Snapshot cutoff: 15 Dec 2026. PKR; 100 paisa = PKR 1.',[29,100]); hdr(guide,['Worksheet','Purpose'])
    for i,(a,b) in enumerate([('Executive','KPIs, independent source-to-workbook validation and separate exposure families.'),('Controls','Eight control counts and exposures computed from the raw exception ledger.'),('Daily','Daily expected charges, primary billed amounts and leakage; formula-based rate.'),('Exceptions','All 8,304 source exceptions, imported; no confirmed financial loss implied.'),('Evidence sample','Two source examples per control. Formula recomputes exposure from the observed financial values.'),('Model lab','Fixed-budget model performance; training/test labels are simulated.'),('QA checks','Source verification counts and computed residuals.'),('Source files','outputs/summary.json, control_exceptions.csv, daily_kpis.csv, control_verification.csv, assurance.sqlite, model_lab/evaluation.json'),('Industry references','https://www.tmforum.org/revenue-assurance/'),('Industry references','https://aws.amazon.com/blogs/industries/revolutionizing-telecom-revenue-assurance-the-aws-ai-driven-framework-for-next-generation-solutions/'),('Caution','Financial families may overlap. Never sum them as one loss figure. The workbook is an analytical snapshot, not an operational posting system.'),('Colors','Green = imported values; black = calculated; gray = labels; orange = caution.')],5): put(guide,i,1,a);put(guide,i,2,b,'caution' if a=='Caution' else 'static');guide.row_dimensions[i].height=32
    ex=sheet('Executive','Executive assurance overview','All figures are simulated. Do not combine exposure families into a total.',[36,24,24,24,38]); hdr(ex,['Metric','Workbook result','Source snapshot','Difference','Interpretation'])
    daily=sheet('Daily','Daily revenue reconciliation','Imported daily financial amounts; leakage rate calculated from expected charges.',[17,16,24,24,24,18]);hdr(daily,['Date','Rated events','Expected charges (PKR)','Primary billed (PKR)','Potential leakage (PKR)','Leakage rate'])
    for i,r in enumerate(day.itertuples(),5):
        for j,v in enumerate([datetime.date.fromisoformat(r.date),int(r.events),r.expected_pkr,r.primary_billed_pkr,r.leakage_pkr],1):put(daily,i,j,v,'import','yyyy-mm-dd' if j==1 else INT if j==2 else MONEY,source='outputs/daily_kpis.csv' if i==5 else None)
        put(daily,i,6,f'=IFERROR(E{i}/C{i},0)','formula',PCT)
    lastd=4+len(day);table(daily,'DailyRevenue',lastd,6)
    raw=sheet('Exceptions','Exception ledger | 8,304 records','Imported exception-level data. Exposure in integer paisa; filter by control, region, product or channel.',[14,14,34,28,19,23,17,16,16,14]);hdr(raw,['Event ID','Control ID','Control name','Family','Exposure (paisa)','Event timestamp','Region','Product','Channel','Partner ID']);
    for i,r in enumerate(exc.itertuples(),5):
        for j,v in enumerate([int(r.event_id),r.control_id,r.control_name,r.family,int(r.exposure_paisa),datetime.datetime.fromisoformat(r.event_ts),r.region,r.product,r.channel,int(r.partner_id)],1):put(raw,i,j,v,'import','yyyy-mm-dd hh:mm' if j==6 else INT if j==5 else None)
    laste=4+len(exc);table(raw,'ExceptionLedger',laste,10)
    cs=sheet('Controls','SQL control register','Calculated directly from imported exception records. Financial family classifications are not additive.',[14,32,28,18,24,20,24,20]);hdr(cs,['Control','Control name','Family','Count','Exposure (PKR)','Source count','Source exposure (PKR)','Variance (PKR)'])
    for i,r in enumerate(s['controls'],5):
        for j,v in enumerate([r['id'],r['name'],r['family']],1):put(cs,i,j,v,'import')
        put(cs,i,4,f'=COUNTIF(Exceptions!$B$5:$B${laste},A{i})','formula',INT);put(cs,i,5,f'=SUMIF(Exceptions!$B$5:$B${laste},A{i},Exceptions!$E$5:$E${laste})/100','formula',MONEY);put(cs,i,6,r['count'],'import',INT);put(cs,i,7,r['exposure_pkr'],'import',MONEY);put(cs,i,8,f'=ROUND(E{i}-G{i},2)','formula',MONEY)
    cs.conditional_formatting.add('H5:H12',CellIsRule(operator='notEqual',formula=['0'],fill=PatternFill('solid',fgColor='FCE8E6')))
    vals=[('Rated events',f'=SUM(Daily!B5:B{lastd})',s['meta']['events'],INT,'All source usage events'),('Expected charges (PKR)',f'=SUM(Daily!C5:C{lastd})',s['kpis']['expected_pkr'],MONEY,'Effective tariff times units'),('Primary billed (PKR)',f'=SUM(Daily!D5:D{lastd})',s['kpis']['primary_billed_pkr'],MONEY,'Excludes duplicate invoice amounts'),('Control exceptions','=SUM(Controls!D5:D12)',s['kpis']['exception_count'],INT,'Control findings, not unique events'),('Potential leakage (PKR)','=SUMIF(Controls!C5:C12,"Revenue leakage",Controls!E5:E12)',s['kpis']['families']['Revenue leakage'],MONEY,'Missing mature invoice + underbilling'),('Leakage rate','=IFERROR(B9/B6,0)',s['kpis']['leakage_rate'],PCT,'Potential leakage / expected charges')]
    for family in ['Overdue receivable','Customer overcharge','Partner settlement','Commission cost']:
        vals.append((family+' (PKR)',f'=SUMIF(Controls!C5:C12,"{family}",Controls!E5:E12)',s['kpis']['families'][family],MONEY,'Separate exposure category'))
    for i,(label,formula,source,fmt,note) in enumerate(vals,5):
        put(ex,i,1,label);put(ex,i,2,formula,'formula',fmt);put(ex,i,3,source,'import',fmt,source='outputs/summary.json');put(ex,i,4,f'=ROUND(B{i}-C{i},'+('10)' if fmt==PCT else '2)'),'formula',fmt);put(ex,i,5,note);ex.row_dimensions[i].height=30
        if i in (5,6,9,10): ex.cell(i,2).fill=PatternFill('solid',fgColor=LIGHT);ex.cell(i,2).font=Font(name='Aptos',bold=True,size=12,color=BLACK)
    ex.conditional_formatting.add('D5:D14',CellIsRule(operator='notEqual',formula=['0'],fill=PatternFill('solid',fgColor='FCE8E6')))
    chart=LineChart();chart.title='Daily potential leakage (PKR)';chart.y_axis.title='PKR';chart.add_data(Reference(daily,min_col=5,min_row=4,max_row=lastd),titles_from_data=True);chart.set_categories(Reference(daily,min_col=1,min_row=5,max_row=lastd));chart.width=24;chart.height=9;chart.legend=None;ex.add_chart(chart,'A17')
    ev=sheet('Evidence sample','Evidence drill-down | control recomputation','Two source examples per control. Evidence fields vary with control type; all monetary values in paisa except exposure PKR.',[14,14,31,21,21,23,23,20]);hdr(ev,['Event','Control','Expected / reference (paisa)','Observed (paisa)','Exposure formula (PKR)','Recorded exposure (PKR)','Variance (PKR)','Source evidence'])
    with connect(out/'assurance.sqlite') as c:
        sampled=c.execute('SELECT a.*,r.* FROM exceptions_snapshot a JOIN reconciliation_snapshot r ON r.event_id=a.event_id WHERE a.event_id IN (SELECT event_id FROM exceptions_snapshot GROUP BY control_id HAVING COUNT(*)>0) LIMIT 0').fetchall() # schema validation
        index=5
        for control in s['controls']:
            for r in c.execute('SELECT a.control_id,a.exposure_paisa,r.* FROM exceptions_snapshot a JOIN reconciliation_snapshot r ON r.event_id=a.event_id WHERE a.control_id=? ORDER BY a.event_id LIMIT 2',(control['id'],)):
                cid=r['control_id']; pair={'RA01':('expected_paisa','primary_billed_paisa'), 'RA02':('expected_paisa','primary_billed_paisa'),'RA03':('primary_billed_paisa','expected_paisa'),'RA04':('billed_paisa','primary_billed_paisa'),'RA05':('primary_billed_paisa','paid_paisa'),'RA06':('commission_paid_paisa','expected_commission_paisa'),'RA07':('commission_paid_paisa','expected_commission_paisa'),'RA08':('settlement_expected_paisa','settlement_received_paisa')}[cid]
                for j,v in enumerate([r['event_id'],cid,r[pair[0]],r[pair[1]]],1):put(ev,index,j,v,'import',INT if j>2 else None)
                put(ev,index,5,f'=MAX(C{index}-D{index},0)/100','formula',MONEY);put(ev,index,6,r['exposure_paisa']/100,'import',MONEY);put(ev,index,7,f'=ROUND(E{index}-F{index},2)','formula',MONEY);put(ev,index,8,pair[0]+' less '+pair[1]);ev.row_dimensions[index].height=42;index+=1
    model=sheet('Model lab','Fraud model comparison','Equal investigation budget of 691 alerts. Synthetic historical labels. Recall and precision are calculated from counts.',[24,16,16,16,16,16,16,18,18]);hdr(model,['Model','Alerts','True positives','False positives','False negatives','Precision','Recall','Average precision','ROC-AUC'])
    for i,(name,m) in enumerate(lab['equal_budget'].items(),5):
        for j,v in enumerate([name,m['alerts'],m['tp'],m['fp'],m['fn']],1):put(model,i,j,v,'import',INT if j>1 else None)
        put(model,i,6,f'=IFERROR(C{i}/B{i},0)','formula',PCT);put(model,i,7,f'=IFERROR(C{i}/(C{i}+E{i}),0)','formula',PCT);put(model,i,8,m['average_precision'],'import','0.000');put(model,i,9,m['roc_auc'],'import','0.000')
    qa=sheet('QA checks','Control verification','Planted synthetic scenarios vs detected exceptions; independent checks from executed SQL.',[14,22,20,19,20,18,18,18]);hdr(qa,['Control','Eligible planted','Flagged','Matched','False alerts','Missed','Count variance','Check'])
    for i,r in enumerate(checks.itertuples(),5):
        for j,v in enumerate([r.control_id,r.eligible_planted,r.flagged,r.matched,r.false_alerts,r.missed],1):put(qa,i,j,v,'import',INT if j>1 else None)
        put(qa,i,7,f'=C{i}-B{i}','formula',INT);put(qa,i,8,f'=IF(AND(E{i}=0,F{i}=0,G{i}=0),"PASS","REVIEW")','formula')
    # Order for analyst use.
    w._sheets=[guide,ex,cs,daily,raw,ev,model,qa];path=out/'RevenueGuard_Reconciliation.xlsx';w.save(path);print(path);return path
if __name__=='__main__': write()
