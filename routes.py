"""Connected workspace APIs. All explanations and summaries derive from saved records."""
import asyncio,csv,io,re,uuid
from datetime import datetime,timezone,timedelta
from fastapi import APIRouter,Depends,HTTPException,Query,WebSocket,WebSocketDisconnect
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select,desc,or_
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.database import get_db
from app.models.models import Transaction,CaseEvent,Report,ReportSchedule
from app.models.schemas import TransactionCreate,CaseUpdate,Simulation,ChatRequest,ReportRequest,ScheduleUpdate,ANALYSTS
from app.ml.fraud_model import get_fraud_model,VERSION,IST
from app.services.workspace import serialize,all_transactions,executive,create_report,report_meta,utc
from app.services.explanation_service import explain
from app.services.pdf_service import render_pdf
from app.services.scheduler import next_run
from app.services.seed import CITIES
router=APIRouter(prefix='/api/v1')
clients:set[WebSocket]=set()

async def publish(kind,data):
    for ws in list(clients):
        try:await ws.send_json({'type':kind,'data':data})
        except Exception:clients.discard(ws)
async def find_tx(db,tx_id):
    tx=await db.scalar(select(Transaction).where(Transaction.tx_id==tx_id))
    if tx is None:raise HTTPException(404,'Transaction not found in saved workspace records.')
    return tx
async def insert(db,payload):
    values=payload.model_dump();values['timestamp']=values['timestamp'] or datetime.now(timezone.utc)
    model=get_fraud_model();a=await run_in_threadpool(model.analyze,values)
    coords=CITIES.get(values['location_city'],(None,None))
    tx=Transaction(**values,tx_id='TX-'+uuid.uuid4().hex[:12].upper(),location_lat=coords[0],location_lon=coords[1],risk_score=a['score'],risk_level=a['risk_level'],fraud_probability=a['model_output'],recommended_action=a['recommended_action']['code'],analysis=a)
    db.add(tx);await db.commit();await db.refresh(tx)
    await publish('transaction',serialize(tx));return tx

@router.get('/workspace')
async def workspace(days:int=Query(7,ge=1,le=90),db:AsyncSession=Depends(get_db)):
    rows=await all_transactions(db)
    return {'transactions':[serialize(t) for t in rows],'executive':executive(rows,days),'analysts':ANALYSTS,'model':{'version':VERSION,'fingerprint':get_fraud_model().fingerprint,'training_samples':get_fraud_model().training_samples,'training_data':'synthetic','external_ai_configured':bool(__import__('os').getenv('GOOGLE_API_KEY') or __import__('os').getenv('GEMINI_API_KEY'))}}

@router.get('/transactions/')
async def list_transactions(page:int=Query(1,ge=1),page_size:int=Query(25,ge=1,le=200),risk_level:str|None=None,case_status:str|None=None,q:str=Query('',max_length=100),db:AsyncSession=Depends(get_db)):
    rows=await all_transactions(db)
    rows=[t for t in rows if (not risk_level or t.risk_level==risk_level) and (not case_status or t.case_status==case_status) and q.casefold() in f'{t.tx_id} {t.customer_id} {t.customer_name} {t.merchant} {t.location_city}'.casefold()]
    return {'total':len(rows),'page':page,'page_size':page_size,'items':[serialize(t) for t in rows[(page-1)*page_size:page*page_size]]}

@router.post('/transactions/',status_code=201)
async def create_transaction(payload:TransactionCreate,db:AsyncSession=Depends(get_db)):return serialize(await insert(db,payload))

@router.post('/transactions/simulate',status_code=201)
async def simulate(payload:Simulation,db:AsyncSession=Depends(get_db)):
    suspicious=payload.scenario=='suspicious';now=datetime.now(timezone.utc)
    when=now.astimezone(IST).replace(hour=2,minute=10).astimezone(timezone.utc) if suspicious else now
    if when>now:when-=timedelta(days=1)
    data=TransactionCreate(customer_id='CUS-DEMO-RISK' if suspicious else 'CUS-DEMO-ROUTINE',customer_name='Synthetic customer',merchant='Orbit Electronics' if suspicious else 'Everyday Market',merchant_category='electronics' if suspicious else 'groceries',amount=96500 if suspicious else 2450,baseline_amount=5500,location_city='Mumbai' if suspicious else 'Delhi',home_city='Delhi',velocity_1h=12 if suspicious else 1,new_device=suspicious,is_vpn=suspicious,timestamp=when)
    return serialize(await insert(db,data))

@router.get('/transactions/{tx_id}')
async def transaction(tx_id:str,db:AsyncSession=Depends(get_db)):return serialize(await find_tx(db,tx_id))

@router.get('/transactions/{tx_id}/explanation')
async def explanation(tx_id:str,db:AsyncSession=Depends(get_db)):return (await find_tx(db,tx_id)).analysis

@router.post('/transactions/{tx_id}/explain')
async def regenerate(tx_id:str,db:AsyncSession=Depends(get_db)):
    tx=await find_tx(db,tx_id);values=serialize(tx)
    a=await run_in_threadpool(get_fraud_model().analyze,values)
    tx.analysis=await explain(a,values);await db.commit();return serialize(tx)

@router.get('/transactions/{tx_id}/history')
async def history(tx_id:str,db:AsyncSession=Depends(get_db)):
    await find_tx(db,tx_id)
    events=(await db.scalars(select(CaseEvent).where(CaseEvent.tx_id==tx_id).order_by(desc(CaseEvent.timestamp)))).all()
    return {'items':[{'id':e.id,'status':e.status,'analyst':e.analyst,'note':e.note,'timestamp':utc(e.timestamp).isoformat()} for e in events]}

@router.patch('/transactions/{tx_id}/case')
async def update_case(tx_id:str,payload:CaseUpdate,db:AsyncSession=Depends(get_db)):
    tx=await find_tx(db,tx_id);note=payload.note.strip()
    if payload.status in ['confirmed','cleared'] and (not note or payload.analyst=='Unassigned'):raise HTTPException(422,'Record an analyst and supporting note before saving an outcome.')
    if tx.case_status==payload.status and tx.assigned_to==payload.analyst and not note:raise HTTPException(422,'Change the assignment or status, or add a note.')
    tx.case_status=payload.status;tx.assigned_to=payload.analyst
    db.add(CaseEvent(tx_id=tx_id,status=payload.status,analyst=payload.analyst,note=note))
    await db.commit();await publish('case_update',serialize(tx));return serialize(tx)

@router.get('/analytics/executive')
async def executive_summary(days:int=Query(7,ge=1,le=90),db:AsyncSession=Depends(get_db)):return executive(await all_transactions(db),days)

@router.get('/reports/schedule')
async def schedule_get(db:AsyncSession=Depends(get_db)):
    s=await db.get(ReportSchedule,1)
    return {'enabled':s.enabled,'frequency':s.frequency,'hour_ist':s.hour_ist,'days':s.days,'next_run':utc(s.next_run).isoformat() if s.next_run else None,'last_run':utc(s.last_run).isoformat() if s.last_run else None,'timezone':'Asia/Kolkata','runtime_note':'The backend must be running. Missed scheduled runs are generated once after restart.'}
@router.put('/reports/schedule')
async def schedule_update(payload:ScheduleUpdate,db:AsyncSession=Depends(get_db)):
    s=await db.get(ReportSchedule,1)
    for key,value in payload.model_dump().items():setattr(s,key,value)
    s.next_run=next_run(s.hour_ist,s.frequency) if s.enabled else None
    await db.commit();return await schedule_get(db)
@router.post('/reports/schedule/run',status_code=201)
async def schedule_run(db:AsyncSession=Depends(get_db)):
    s=await db.get(ReportSchedule,1);r=await create_report(db,days=s.days);s.last_run=datetime.now(timezone.utc)
    await db.commit();return report_meta(r)

@router.get('/reports')
async def reports(db:AsyncSession=Depends(get_db)):
    rows=(await db.scalars(select(Report).order_by(desc(Report.created_at)))).all()
    return {'items':[report_meta(r) for r in rows]}
@router.post('/reports',status_code=201)
async def generate_report(payload:ReportRequest,db:AsyncSession=Depends(get_db)):
    if payload.kind=='investigation' and not payload.tx_id:raise HTTPException(422,'Choose a transaction for an investigation report.')
    r=await create_report(db,payload.kind,payload.tx_id,payload.days)
    if r is None:raise HTTPException(404,'Transaction not found.')
    await run_in_threadpool(render_pdf,r)
    await db.commit();return report_meta(r)
@router.get('/reports/export.csv')
async def export_csv(db:AsyncSession=Depends(get_db)):
    output=io.StringIO();writer=csv.writer(output)
    writer.writerow(['Transaction','Customer reference','Merchant','Currency','Amount','Review score','Risk','Case status','Analyst','Explanation source'])
    def safe(value):
        text=str(value);return "'"+text if text.startswith(('=','+','-','@','\t','\r')) else text
    for t in await all_transactions(db):writer.writerow([safe(v) for v in [t.tx_id,t.customer_id,t.merchant,t.currency,t.amount,t.risk_score,t.risk_level,t.case_status,t.assigned_to,t.analysis.get('source','local_model')]])
    return Response(output.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="FraudShield_Ledger.csv"'})
@router.get('/reports/{report_id}/pdf')
async def report_download(report_id:str,db:AsyncSession=Depends(get_db)):
    if not re.fullmatch(r'[a-f0-9-]{36}',report_id):raise HTTPException(404,'Report not found.')
    r=await db.get(Report,report_id)
    if r is None:raise HTTPException(404,'Report not found.')
    pdf=await run_in_threadpool(render_pdf,r)
    return Response(pdf,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="FraudShield_{r.kind}_{r.id[:8]}.pdf"'})
@router.get('/reports/{report_id}')
async def report_snapshot(report_id:str,db:AsyncSession=Depends(get_db)):
    r=await db.get(Report,report_id)
    if r is None:raise HTTPException(404,'Report not found.')
    return {**report_meta(r),'snapshot':r.snapshot}

@router.post('/agents/chat')
async def chat(payload:ChatRequest,db:AsyncSession=Depends(get_db)):
    rows=await all_transactions(db);text=payload.message.strip();query=text.casefold();window=1 if ('today' in query or '24 hours' in query) else 30 if '30 days' in query else 7;summary=executive(rows,window)
    tx_ids=re.findall(r'TX-[A-Za-z0-9-]+',text,re.I)
    citations=[]
    if tx_ids:
        tx=next((t for t in rows if t.tx_id.casefold()==tx_ids[0].casefold()),None)
        if tx:
            reply=tx.analysis['summary']+'\n\nRecommended action: '+tx.analysis['recommended_action']['title']+'. '+tx.analysis['recommended_action']['rationale'];citations=[{'label':tx.tx_id,'href':'/investigation?tx='+tx.tx_id}]
        else:reply='That transaction is not in the saved workspace. Search the transaction monitor or provide an existing transaction ID.'
    elif 'signal' in query or 'anomal' in query or 'pattern' in query:
        reply=f'Observed signals on flagged payments in the last {window} days:\n'+'\n'.join(f"• {x['signal']}: {x['count']} payments" for x in summary['signal_patterns']) if summary['signal_patterns'] else 'No flagged signals were found in the selected 7-day window.'
    elif 'action' in query or 'priorit' in query or 'review' in query:
        reply=f"{summary['metrics']['unresolved_flagged']} flagged payments need an outcome. Start with these saved cases:\n"+'\n'.join(f"• {t['tx_id']}: {t['risk_score']}/100; {t['analysis']['recommended_action']['title']}" for t in summary['priorities'][:4]);citations=[{'label':t['tx_id'],'href':'/investigation?tx='+t['tx_id']} for t in summary['priorities'][:4]]
    elif 'expos' in query or 'amount' in query:
        reply=f'Flagged exposure, excluding cleared payments, in the last {window} days:\n'+'\n'.join(f'• {c} {n:,.2f}' for c,n in summary['metrics']['exposure_by_currency'].items())+'\nAmounts in different currencies are not added together.'
    elif query in ['hi','hello'] or any(word in query for word in ['summary','summari','trend','overview','today','fraud']):reply=summary['summary']
    else:reply='I can retrieve saved transaction explanations, summarize observed patterns, report flagged exposure, or list review priorities. Ask for a transaction ID or choose one of the suggested questions. I will not infer facts that are absent from these records.'
    return {'reply':reply,'source':'local_model','scope':f'Saved synthetic workspace records; last {window} days unless a transaction is specified.','citations':citations,'generated_at':datetime.now(timezone.utc).isoformat()}

@router.websocket('/ws/transactions')
async def stream(ws:WebSocket):
    await ws.accept();clients.add(ws)
    try:
        await ws.send_json({'type':'connected','data':{'mode':'saved_synthetic_records'}})
        while True:
            await asyncio.wait_for(ws.receive_text(),timeout=120)
    except (WebSocketDisconnect,asyncio.TimeoutError):pass
    finally:clients.discard(ws)
