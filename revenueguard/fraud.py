"""Causal unsupervised fraud review: chronological holdout and frozen thresholds."""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, RobustScaler
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.metrics import average_precision_score, roc_auc_score, precision_score, recall_score, f1_score, confusion_matrix, precision_recall_curve
TRAIN_END='2026-11-01'; VAL_END='2026-11-16'; ALERT_BUDGET=.025
NUM=['log_units','log_amount','failed_attempts','device_changed','away_from_home','night','prior_customer_events','prior_gap_hours','account_age_days']
CAT=['product','channel','region']
def features(snapshot,customers):
    d=snapshot.merge(customers,on='customer_id',validate='many_to_one').sort_values(['event_ts','event_id']).reset_index(drop=True)
    d['ts']=pd.to_datetime(d.event_ts); d['log_units']=np.log1p(d.units); d['log_amount']=np.log1p(d.expected_paisa/100)
    d['away_from_home']=(d.region!=d.home_region).astype(int); d['night']=(d.ts.dt.hour<6).astype(int)
    g=d.groupby('customer_id',sort=False); d['prior_customer_events']=g.cumcount(); d['prior_gap_hours']=(g.ts.diff().dt.total_seconds()/3600).fillna(24*105).clip(0,24*105)
    d['account_age_days']=(d.ts-pd.to_datetime(d.activation_date)).dt.days
    return d

def percentiles(scores,reference):
    return np.searchsorted(np.sort(reference),scores,side='right')/len(reference)

def evaluate(y,score,pred):
    tn,fp,fn,tp=confusion_matrix(y,pred,labels=[0,1]).ravel()
    return {'n':int(len(y)),'positives':int(y.sum()),'alerts':int(pred.sum()),'precision':float(precision_score(y,pred,zero_division=0)), 'recall':float(recall_score(y,pred,zero_division=0)), 'f1':float(f1_score(y,pred,zero_division=0)), 'false_positive_rate':float(fp/max(1,fp+tn)), 'average_precision':float(average_precision_score(y,score)), 'roc_auc':float(roc_auc_score(y,score)), 'tp':int(tp),'fp':int(fp),'tn':int(tn),'fn':int(fn)}

def run(snapshot,customers,labels,seed=42):
    d=features(snapshot,customers); train=d.ts<TRAIN_END; val=(d.ts>=TRAIN_END)&(d.ts<VAL_END); test=d.ts>=VAL_END
    x=d[NUM+CAT]; prep=ColumnTransformer([('numeric',RobustScaler(),NUM),('category',OneHotEncoder(handle_unknown='ignore'),CAT)])
    model=Pipeline([('features',prep),('forest',IsolationForest(n_estimators=140,max_samples=512,random_state=seed,n_jobs=2))])
    model.fit(x[train]); ml=-model.score_samples(x)
    rule=(1.5*(d.failed_attempts>=2)+2*(d.failed_attempts>=4)+1.5*d.device_changed+1.25*d.away_from_home+.75*d.night+1.5*(d.units>=d.loc[train].groupby('product').units.quantile(.98).reindex(d['product']).to_numpy())).to_numpy(float)
    ml_pct=percentiles(ml,ml[val]); rule_pct=percentiles(rule,rule[val]); hybrid=.7*ml_pct+.3*rule_pct
    y=labels.set_index('event_id').loc[d.event_id,'fraud_label'].to_numpy()
    metrics={}; curves={}; results=d.loc[test,['event_id','event_ts','region','product','channel']].copy()
    for name,score in [('Rules',rule),('Isolation Forest',ml),('Hybrid',hybrid)]:
        threshold=float(np.quantile(score[val],1-ALERT_BUDGET)); pred=score[test]>threshold
        m=evaluate(y[test],score[test],pred); m['threshold']=threshold; m['validation_alert_rate']=float((score[val]>threshold).mean()); m['test_alert_rate']=float(pred.mean()); metrics[name]=m
        p,r,_=precision_recall_curve(y[test],score[test]); idx=np.linspace(0,len(p)-1,min(len(p),180)).astype(int); curves[name]={'precision':p[idx].tolist(),'recall':r[idx].tolist()}
        results[name.lower().replace(' ','_')+'_score']=score[test]; results[name.lower().replace(' ','_')+'_alert']=pred.astype(int)
    results['score_percentile']=ml_pct[test]; results['fraud_label']=y[test]
    results['risk_indicators']=[', '.join(a for a,b in [('Multiple failed attempts',r.failed_attempts>=2),('Device change',r.device_changed),('Region differs from home',r.away_from_home),('Night activity',r.night)] if b) or 'Multivariate anomaly; inspect source evidence' for r in d.loc[test].itertuples()]
    k=max(1,int(test.sum()*ALERT_BUDGET)); equal={}
    for name,score in [('Rules',rule),('Isolation Forest',ml),('Hybrid',hybrid)]:
        ranking=np.argsort(-score[test],kind='stable'); pred=np.zeros(test.sum(),dtype=bool); pred[ranking[:k]]=True; equal[name]=evaluate(y[test],score[test],pred)
    split={'train':int(train.sum()),'validation':int(val.sum()),'test':int(test.sum()),'train_end_exclusive':TRAIN_END,'validation_end_exclusive':VAL_END,'target_alert_rate':ALERT_BUDGET,'test_prevalence':float(y[test].mean()),'operational_model':'Hybrid','equal_budget_alerts':k}
    return model,results,{'split':split,'fixed_threshold':metrics,'equal_budget':equal,'precision_recall_curves':curves}
