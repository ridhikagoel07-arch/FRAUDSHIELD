"""Synthetic XGBoost + Isolation Forest with exact tree contribution explanations."""
from functools import lru_cache
from pathlib import Path
import os,hashlib,json
from datetime import datetime,timezone,timedelta
import numpy as np
import xgboost as xgb
from sklearn.ensemble import IsolationForest

NAMES=['amount_ratio','inactive_hour','velocity_1h','new_location','new_device','vpn']
LABELS=['Amount versus baseline','Inactive hours','Payment velocity','Location mismatch','New device','VPN or proxy']
VERSION='ensemble-v3-synthetic-148'
WEIGHTS={'classifier':.45,'anomaly':.25,'behaviour':.20,'evidence':.10}
IST=timezone(timedelta(hours=5,minutes=30))

def features(tx):
    ts=tx.get('timestamp') or datetime.now(timezone.utc)
    if isinstance(ts,str):ts=datetime.fromisoformat(ts.replace('Z','+00:00'))
    if ts.tzinfo is None:ts=ts.replace(tzinfo=timezone.utc)
    hour=ts.astimezone(IST).hour
    return np.array([min(float(tx['amount'])/max(float(tx['baseline_amount']),1),40),int(hour<6),int(tx['velocity_1h']),int(tx['location_city'].casefold()!=tx['home_city'].casefold()),int(tx['new_device']),int(tx['is_vpn'])],dtype=np.float32)

@lru_cache(maxsize=1)
def get_fraud_model():
    return FraudDetectionModel()

class FraudDetectionModel:
    def __init__(self):
        rng=np.random.default_rng(148)
        def samples(n,suspicious):
            return np.column_stack([rng.lognormal(1.7 if suspicious else -.2,.9,n).clip(.02,40),rng.binomial(1,.65 if suspicious else .12,n),rng.poisson(8 if suspicious else 1.2,n).clip(0,60),rng.binomial(1,.7 if suspicious else .1,n),rng.binomial(1,.75 if suspicious else .1,n),rng.binomial(1,.5 if suspicious else .03,n)]).astype(np.float32)
        normal=samples(3500,False);abnormal=samples(1500,True)
        train=np.vstack([normal,abnormal]);labels=np.r_[np.zeros(len(normal)),np.ones(len(abnormal))]
        # Artificial classes are for a reproducible demonstration, not performance claims.
        self.classifier=xgb.XGBClassifier(n_estimators=70,max_depth=3,learning_rate=.1,n_jobs=2,random_state=148,eval_metric='logloss')
        self.classifier.fit(train,labels)
        self.forest=IsolationForest(n_estimators=60,max_samples=256,random_state=148,n_jobs=2).fit(normal)
        self.reference=np.sort(-self.forest.score_samples(normal))
        self.training_samples=len(train)
        self.fingerprint=hashlib.sha256(self.classifier.get_booster().save_raw()).hexdigest()[:12]
    def scores(self,f):
        dm=xgb.DMatrix(f.reshape(1,-1),feature_names=None)
        probability=float(self.classifier.get_booster().predict(dm)[0])
        raw=-self.forest.score_samples(f.reshape(1,-1))[0]
        anomaly=float(np.searchsorted(self.reference,raw)/len(self.reference)*100)
        active=[f[0]>3,f[1]>0,f[2]>=5,f[3]>0,f[4]>0,f[5]>0]
        behaviour=min(100,sum(weight for is_active,weight in zip(active,[30,10,20,15,15,10]) if is_active))
        evidence=min(100,sum(active)*20)
        components={'classifier':round(probability*100,3),'anomaly':round(anomaly,3),'behaviour':float(behaviour),'evidence':float(evidence)}
        score=round(sum(components[k]*WEIGHTS[k] for k in WEIGHTS))
        return score,components,active
    def analyze(self,tx):
        f=features(tx);score,components,active=self.scores(f)
        level='critical' if score>=80 else 'high' if score>=60 else 'medium' if score>=35 else 'low'
        facts=[f"Amount {tx['currency']} {tx['amount']:,.2f} is {f[0]:.1f} times the supplied baseline of {tx['baseline_amount']:,.2f}.","Payment occurred between 00:00 and 05:59 IST.",f"{int(f[2])} payments were recorded or supplied for the preceding hour.",f"Payment city {tx['location_city']} differs from the supplied usual city {tx['home_city']}.","The device is marked as new for this customer.","The payment input indicates a VPN or proxy."]
        checks=['Verify the amount and beneficiary with the customer.','Check whether the customer recognizes the payment time.','Review recent beneficiaries and payment sequences.','Confirm the location through an approved contact channel.','Verify the device through the established customer channel.','Review the device and network evidence before deciding.']
        evidence=[{'id':f'E{i+1}','feature':NAMES[i],'title':LABELS[i],'observed':facts[i],'recommended_check':checks[i]} for i in range(6) if active[i]]
        dm=xgb.DMatrix(f.reshape(1,-1))
        values=self.classifier.get_booster().predict(dm,pred_contribs=True)[0]
        margin=float(self.classifier.get_booster().predict(dm,output_margin=True)[0])
        contributions=[{'feature':name,'label':LABELS[i],'value':round(float(f[i]),3),'contribution':round(float(values[i]),6),'direction':'raises' if values[i]>0 else 'lowers'} for i,name in enumerate(NAMES)]
        contributions.sort(key=lambda x:-abs(x['contribution']))
        alternatives=[(0,1.,'Amount at the usual baseline'),(1,0.,'Payment during active hours'),(2,1.,'One payment in the preceding hour'),(3,0.,'Payment from the usual city'),(4,0.,'Previously known device'),(5,0.,'No VPN indicator')]
        what_if=[]
        for index,value,label in alternatives:
            if f[index]!=value and active[index]:
                changed=f.copy();changed[index]=value;new_score,_,_=self.scores(changed)
                what_if.append({'feature':NAMES[index],'scenario':label,'original_score':score,'simulated_score':new_score,'difference':score-new_score})
        code='escalate' if score>=80 else 'verify_customer' if score>=60 else 'review' if score>=35 else 'monitor'
        actions={'escalate':('Escalate for immediate analyst review','Verify customer, device and beneficiary before any intervention. A reviewer must authorize any hold.'),'verify_customer':('Verify the payment with the customer','Use the established contact channel and review recent payments. Escalate if evidence remains unexplained.'),'review':('Review the observed deviations','Compare the supplied baseline and available customer history before deciding.'),'monitor':('Continue routine monitoring','No high-risk threshold was reached. This does not establish that a payment is legitimate.')}
        title,rationale=actions[code]
        summary=f"{tx['currency']} {tx['amount']:,.2f} at {tx['merchant']} received a {level} review score of {score}/100. "
        summary+=f"The engine identified {len(evidence)} observed signal(s). "+(' '.join(e['observed'] for e in evidence[:3]) if evidence else 'No configured behaviour threshold was crossed in the supplied fields.')
        return {'score':score,'risk_level':level,'model_output':round(components['classifier']/100,6),'components':[{'key':k,'label':{'classifier':'XGBoost classifier','anomaly':'Isolation Forest','behaviour':'Behaviour rules','evidence':'Signal breadth'}[k],'score':v,'weight':WEIGHTS[k],'weighted_points':round(v*WEIGHTS[k],3)} for k,v in components.items()], 'evidence':evidence,'summary':summary,'source':'local_model','provider_message':'Local model explanation. No external AI service was called.','generated_at':datetime.now(timezone.utc).isoformat(),'model_version':VERSION,'model_fingerprint':self.fingerprint,'baseline_source':'Supplied demo baseline, not independently verified bank history','contributions':contributions,'shap_bias':round(float(values[-1]),6),'raw_margin':round(margin,6),'contribution_units':'XGBoost raw margin (log-odds); not points in the combined review score','what_if':what_if,'recommended_action':{'code':code,'title':title,'rationale':rationale,'steps':[e['recommended_check'] for e in evidence] or ['Continue monitoring and review if new evidence appears.'],'requires_human_review':True},'limitations':['Synthetic training data; no real-world performance validation.','Model output is not a calibrated probability of fraud.','Feature contributions describe model behaviour, not causal proof.','Sensitivity scenarios change one input while holding others fixed.','A high score does not establish confirmed fraud.']}
