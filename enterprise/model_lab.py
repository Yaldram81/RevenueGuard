"""Supervised challenger using historical simulator labels; leaves original case queue intact."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import joblib
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
from revenueguard.database import connect
from revenueguard.generate import generate
from revenueguard.fraud import features, NUM, CAT, TRAIN_END, VAL_END, evaluate, ALERT_BUDGET
ROOT=Path(__file__).resolve().parents[1]
def budget(y,s):
    k=max(1,int(len(y)*ALERT_BUDGET)); pred=np.zeros(len(y),dtype=bool); pred[np.argsort(-s,kind='stable')[:k]]=True
    return evaluate(y,s,pred)
def frame(s,c,l): return features(s,c).merge(l[['event_id','fraud_label','fraud_scenario']],on='event_id',validate='one_to_one',sort=False)
def independent():
    t,l=generate(50000,137); e=t['events'].copy(); rate=dict(zip(t['tariffs'].tariff_id,t['tariffs'].unit_price_paisa)); e['expected_paisa']=[int(u)*rate[f'{p}-{2 if ts[:10]>="2026-10-20" else 1}'] for p,u,ts in zip(e['product'],e.units,e.event_ts)]; return frame(e,t['customers'],l)
def intervals(d,pred,seed=42):
    y=d.fraud_label.to_numpy(); g=pd.DataFrame({'day':d.ts.dt.date,'tp':pred*y,'fp':pred*(1-y),'pos':y}).groupby('day').sum().to_numpy(); rng=np.random.default_rng(seed); b=g[rng.integers(0,len(g),(500,len(g)))].sum(axis=1); q=np.quantile(np.column_stack((b[:,0]/np.maximum(1,b[:,0]+b[:,1]),b[:,0]/np.maximum(1,b[:,2]))),[.025,.975],axis=0); return {'precision_ci':q[:,0].tolist(),'recall_ci':q[:,1].tolist(),'ci_method':'500 day-block bootstrap draws, conditional on fitted model and simulation'}
def main(out=ROOT/'outputs'):
    out=Path(out); dest=out/'model_lab'; dest.mkdir(exist_ok=True)
    with connect(out/'assurance.sqlite') as c:
        s=pd.read_sql_query('SELECT * FROM reconciliation_snapshot ORDER BY event_id',c); customers=pd.read_sql_query('SELECT * FROM customers',c)
    d=frame(s,customers,pd.read_csv(out/'simulation_labels.csv.gz')); x=d[NUM+CAT]; y=d.fraud_label.to_numpy(); train=d.ts<TRAIN_END; val=(d.ts>=TRAIN_END)&(d.ts<VAL_END); test=d.ts>=VAL_END
    models={}; validation={}; scores={}; fixed={}; equal={}
    for name,est in [('Logistic regression',LogisticRegression(max_iter=300,class_weight='balanced',random_state=42)),('Gradient boosting',HistGradientBoostingClassifier(max_iter=150,max_leaf_nodes=15,min_samples_leaf=45,l2_regularization=2,class_weight='balanced',random_state=42))]:
        p=Pipeline([('prep',ColumnTransformer([('numeric',StandardScaler(),NUM),('category',OneHotEncoder(handle_unknown='ignore',sparse_output=False),CAT)])),('classifier',est)])
        p.fit(x[train],y[train]); vs=p.predict_proba(x[val])[:,1]; validation[name]=float(average_precision_score(y[val],vs)); threshold=float(np.quantile(vs,1-ALERT_BUDGET)); ts=p.predict_proba(x[test])[:,1]; fixed[name]=evaluate(y[test],ts,ts>threshold); fixed[name]['threshold']=threshold; equal[name]=budget(y[test],ts); models[name]=p; scores[name]=ts
    chosen=max(validation,key=validation.get); threshold=fixed[chosen]['threshold']; pred=scores[chosen]>threshold; td=d.loc[test].reset_index(drop=True); fixed[chosen].update(intervals(td,pred)); scenarios={}
    for scenario in sorted(td.fraud_scenario.unique()):
        mask=td.fraud_scenario==scenario; scenarios[scenario]={'count':int(mask.sum()),'alerts':int(pred[mask].sum()),'alert_rate':float(pred[mask].mean())}
    alt=independent(); alt=alt[alt.ts>=VAL_END].reset_index(drop=True); score=models[chosen].predict_proba(alt[NUM+CAT])[:,1]; af=evaluate(alt.fraud_label,score,score>threshold); af.update(intervals(alt,score>threshold,137)); base=json.loads((out/'summary.json').read_text())['metrics']; result={'purpose':'Experimental challenger; unchanged v1 operational queue','synthetic':True,'label_assumption':'Historical simulator labels, not adjudicated real fraud','selection':'Highest validation average precision, no test selection','validation_ap':validation,'chosen':chosen,'fixed_threshold':{**base['fixed_threshold'],**fixed},'equal_budget':{**base['equal_budget'],**equal},'chosen_scenarios':scenarios,'independent_seed_137':{'n_total':50000,'test_n':len(alt),'fixed_threshold':af,'equal_budget':budget(alt.fraud_label,score)},'note':'Second seed uses same generator, not independent real fraud distribution.'}
    (dest/'evaluation.json').write_text(json.dumps(result,indent=2)); pd.DataFrame(result['fixed_threshold']).T.to_csv(dest/'fixed_threshold.csv'); pd.DataFrame(result['equal_budget']).T.to_csv(dest/'equal_budget.csv'); pd.DataFrame(scenarios).T.to_csv(dest/'scenario_recall.csv'); td.assign(challenger_score=scores[chosen],challenger_alert=pred.astype(int))[['event_id','event_ts','fraud_label','fraud_scenario','challenger_score','challenger_alert']].to_csv(dest/'challenger_holdout.csv.gz',index=False); joblib.dump(models[chosen],dest/'challenger.joblib',compress=3); print(json.dumps({'chosen':chosen,'validation':validation,'fixed':fixed[chosen],'equal':equal[chosen],'alternate':af},indent=2)); return result
if __name__=='__main__': main()
