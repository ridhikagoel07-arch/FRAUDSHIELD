"""Shared, deterministic views of persisted records; no invented fallback statistics."""
from datetime import datetime,timedelta,timezone
from collections import Counter,defaultdict
IST=timezone(timedelta(hours=5,minutes=30))
from sqlalchemy import select
from app.models.models import Transaction,CaseEvent,Report

def utc(v):return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)
def serialize(tx):
    data={c.name:getattr(tx,c.name) for c in tx.__table__.columns}
    data['model_output']=data.pop('fraud_probability')
    for key in ['timestamp','created_at']:data[key]=utc(data[key]).isoformat()
    return data
async def all_transactions(db):return list((await db.scalars(select(Transaction).order_by(Transaction.timestamp.desc()))).all())

def executive(transactions,days=7):
    now=datetime.now(timezone.utc);since=now-timedelta(days=days)
    rows=[t for t in transactions if since<=utc(t.timestamp)<=now]
    previous=[t for t in transactions if since-timedelta(days=days)<=utc(t.timestamp)<since]
    flagged=[t for t in rows if t.risk_score>=60]
    unresolved=[t for t in flagged if t.case_status not in ['confirmed','cleared']]
    open_cases=[t for t in rows if t.case_status in ['investigating','verification','escalated']]
    exposure=defaultdict(float);confirmed=defaultdict(float)
    for t in flagged:
        if t.case_status!='cleared':exposure[t.currency]+=t.amount
    for t in rows:
        if t.case_status=='confirmed':confirmed[t.currency]+=t.amount
    risks={level:sum(t.risk_level==level for t in rows) for level in ['critical','high','medium','low']}
    statuses={key:sum(t.case_status==key for t in rows) for key in ['unreviewed','investigating','verification','escalated','confirmed','cleared']}
    evidence=Counter(e['title'] for t in flagged for e in t.analysis.get('evidence',[]))
    regions=Counter(t.location_city for t in flagged)
    trend=[]
    first=since.astimezone(IST).date();last=now.astimezone(IST).date()
    for i in range((last-first).days+1):
        day=first+timedelta(days=i);segment=[t for t in rows if utc(t.timestamp).astimezone(IST).date()==day]
        trend.append({'date':day.isoformat(),'total_count':len(segment),'flagged_count':sum(t.risk_score>=60 for t in segment)})
    rate=round(len(flagged)/max(len(rows),1)*100,2)
    previous_rate=round(sum(t.risk_score>=60 for t in previous)/max(len(previous),1)*100,2) if previous else None
    priorities=sorted(unresolved,key=lambda t:(-t.risk_score,-utc(t.timestamp).timestamp()))[:8]
    insights=[]
    if evidence:
        title,count=evidence.most_common(1)[0];insights.append({'title':'Most frequent observed signal','detail':f'{title} was observed on {count} of {len(flagged)} flagged payments.','count':count})
    if regions:
        city,count=regions.most_common(1)[0];insights.append({'title':'Largest flagged location group','detail':f'{city} accounts for {count} flagged payments in this period. This describes sample payment locations, not regional fraud prevalence.','count':count})
    insights.append({'title':'Review backlog','detail':f'{len(unresolved)} flagged payments await a recorded outcome; {sum(t.assigned_to=="Unassigned" for t in unresolved)} are unassigned.','count':len(unresolved)})
    narrative=f'In the last {days} days, {len(rows)} payments were evaluated and {len(flagged)} ({rate:.2f}%) reached the high-risk review threshold. {risks["critical"]} were critical. {len(open_cases)} investigations are open; {statuses["confirmed"]} confirmed demo outcome(s) and {statuses["cleared"]} cleared payment(s) are recorded. '
    narrative+=f'{len(unresolved)} flagged payments still need an outcome. Prioritize critical cases, verify the customer through an established channel, and record the evidence before deciding.'
    return {'generated_at':now.isoformat(),'source':'local_model','scope':{'start':since.isoformat(),'end':now.isoformat(),'days':days,'transaction_count':len(rows)},'summary':narrative,'metrics':{'total_transactions':len(rows),'flagged_transactions':len(flagged),'flagged_rate':rate,'critical_transactions':risks['critical'],'open_investigations':len(open_cases),'confirmed_outcomes':statuses['confirmed'],'cleared_outcomes':statuses['cleared'],'unresolved_flagged':len(unresolved),'unassigned_flagged':sum(t.assigned_to=='Unassigned' for t in unresolved),'exposure_by_currency':{k:round(v,2) for k,v in exposure.items()},'confirmed_amount_by_currency':{k:round(v,2) for k,v in confirmed.items()},'previous_flagged_rate':previous_rate,'rate_change_points':round(rate-previous_rate,2) if previous_rate is not None else None},'risk_distribution':risks,'case_distribution':statuses,'signal_patterns':[{'signal':s,'count':n} for s,n in evidence.most_common()],'locations':[{'city':c,'flagged_count':n,'total_count':sum(t.location_city==c for t in rows)} for c,n in regions.most_common()],'category_distribution':[{'category':c,'count':n} for c,n in Counter(t.merchant_category for t in flagged).most_common()],'trend':trend,'insights':insights,'priorities':[serialize(t) for t in priorities],'limitations':['Synthetic demo records and synthetic-trained models.','Flagged payments are not automatically confirmed fraud.','Exposure is summed separately for each currency; no FX conversion is performed.','The selected window uses payment timestamps; case outcomes are their current saved state.']}
async def create_report(db,kind='executive',tx_id=None,days=7):
    if kind=='investigation':
        tx=await db.scalar(select(Transaction).where(Transaction.tx_id==tx_id))
        if tx is None:return None
        events=(await db.scalars(select(CaseEvent).where(CaseEvent.tx_id==tx_id).order_by(CaseEvent.timestamp))).all()
        snapshot={'transaction':serialize(tx),'events':[{'status':e.status,'analyst':e.analyst,'note':e.note,'timestamp':utc(e.timestamp).isoformat()} for e in events],'generated_at':datetime.now(timezone.utc).isoformat()}
        title=f'Investigation · {tx_id}'
    else:
        snapshot=executive(await all_transactions(db),days);title=f'Executive fraud summary · {days} days'
    report=Report(kind=kind,title=title,tx_id=tx_id,snapshot=snapshot)
    db.add(report);await db.flush();await db.refresh(report)
    return report

def report_meta(report):return {'id':report.id,'kind':report.kind,'title':report.title,'tx_id':report.tx_id,'created_at':utc(report.created_at).isoformat(),'download_url':f'/api/v1/reports/{report.id}/pdf'}
