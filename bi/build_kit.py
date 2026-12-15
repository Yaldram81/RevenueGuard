"""Generate import-ready Power BI data dimensions and typed Power Query M queries."""
from pathlib import Path
import pandas as pd,json,shutil
ROOT=Path(__file__).resolve().parents[1]
def main(out=ROOT/'outputs'):
    out=Path(out); dest=ROOT/'bi/data'; dest.mkdir(exist_ok=True); mdir=ROOT/'bi/queries'; mdir.mkdir(exist_ok=True)
    t=pd.read_csv(out/'transaction_cube.csv'); e=pd.read_csv(out/'exception_cube.csv');
    for field in ['date','region','product','channel']: assert set(e[field])<=set(t[field])
    for name,data in [('Transactions',t),('Exceptions',e),('Date',pd.DataFrame({'date':sorted(t.date.unique())})),('Region',pd.DataFrame({'region':sorted(t.region.unique())})),('Product',pd.DataFrame({'product':sorted(t['product'].unique())})),('Channel',pd.DataFrame({'channel':sorted(t.channel.unique())})),('Control',e[['control_id','family']].drop_duplicates().sort_values('control_id'))]:
        data.to_csv(dest/(name+'.csv'),index=False); types=[]
        for col in data.columns:
            typ='type date' if col=='date' else ('Int64.Type' if col in ['events','count','expected_paisa','primary_billed_paisa','exposure_paisa'] else 'type text');types.append('{"'+col+'", '+typ+'}')
        (mdir/(name+'.pq')).write_text('let\n    Source = Csv.Document(File.Contents(DataFolder & "\\'+name+'.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),\n    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),\n    Typed = Table.TransformColumnTypes(Headers, {'+', '.join(types)+'}, "en-US")\nin\n    Typed\n')
    assert int(t.events.sum())==100000; assert int(e['count'].sum())==8304; assert int(e.loc[e.family=='Revenue leakage','exposure_paisa'].sum())==46681583
    theme={'name':'RevenueGuard Assurance','dataColors':['#087F83','#143447','#CF9A43','#577E9C','#A44544','#8E9DA6'],'background':'#F5F8FA','foreground':'#143447','tableAccent':'#087F83'};(ROOT/'bi/theme.json').write_text(json.dumps(theme,indent=2)); print('BI kit: dimension coverage and three key aggregates verified.')
if __name__=='__main__':main()
