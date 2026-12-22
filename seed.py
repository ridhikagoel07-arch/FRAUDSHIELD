"""Deterministic synthetic examples across all review tiers."""
import random
from datetime import datetime,timezone,timedelta
from sqlalchemy import select,func
from app.models.models import Transaction,CaseEvent,ReportSchedule
from app.ml.fraud_model import get_fraud_model,IST
CITIES={'Delhi':(28.61,77.21),'Mumbai':(19.08,72.88),'Bengaluru':(12.97,77.59),'Pune':(18.52,73.86),'Jaipur':(26.91,75.79),'Chennai':(13.08,80.27),'Hyderabad':(17.39,78.49)}
async def seed(db):
    if not await db.get(ReportSchedule,1):db.add(ReportSchedule(id=1))
    if await db.scalar(select(func.count()).select_from(Transaction)):return
    rng=random.Random(148);model=get_fraud_model();now=datetime.now(timezone.utc)
    names=['Aarav Mehta','Isha Rao','Neha Kapoor','Rohan Shah','Diya Sethi','Kabir Jain']
    for i in range(96):
        pattern=i%8;home=rng.choice(list(CITIES));baseline=rng.randint(1500,8000)
        when=now-timedelta(hours=i*1.65,minutes=3)
        city=home;new=False;vpn=False;velocity=rng.randint(1,2);ratio=rng.uniform(.2,1.5)
        if pattern==0:
            city=rng.choice([c for c in CITIES if c!=home]);new=True;vpn=i%16==0;velocity=12;ratio=rng.uniform(8,18)
            when=when.astimezone(IST).replace(hour=2,minute=15).astimezone(timezone.utc)
        elif pattern==1:
            ratio=2;new=True;velocity=5
            when=when.astimezone(IST).replace(hour=12,minute=20).astimezone(timezone.utc)
        elif pattern==2:
            ratio=2;new=True;velocity=4
            when=when.astimezone(IST).replace(hour=13,minute=10).astimezone(timezone.utc)
        if when>now:when-=timedelta(days=1)
        values=dict(tx_id=f'TX-{310000+i}',customer_id=f'CUS-{1000+i%28}',customer_name=names[i%len(names)],merchant=rng.choice(['Metro Retail','Orbit Electronics','Northstar Travel','Everyday Market']),merchant_category=rng.choice(['retail','electronics','travel','groceries']),amount=round(baseline*ratio,2),currency='INR',baseline_amount=baseline,location_city=city,home_city=home,location_country='IN',location_lat=CITIES[city][0],location_lon=CITIES[city][1],device_type='Mobile',new_device=new,is_vpn=vpn,velocity_1h=velocity,timestamp=when)
        a=model.analyze(values);status='unreviewed';assigned='Unassigned'
        if pattern==0 and i%3==0:status='escalated';assigned='Neha Kapoor'
        elif pattern==1 and i%3==0:status='verification';assigned='Isha Rao'
        elif pattern==0 and i%3==1:status='investigating';assigned='Aarav Mehta'
        if i==8:status='confirmed';assigned='Isha Rao'
        if i==16:status='cleared';assigned='Isha Rao'
        tx=Transaction(**values,risk_score=a['score'],risk_level=a['risk_level'],fraud_probability=a['model_output'],recommended_action=a['recommended_action']['code'],analysis=a,case_status=status,assigned_to=assigned)
        db.add(tx)
        if status!='unreviewed':
            await db.flush();db.add(CaseEvent(tx_id=tx.tx_id,status=status,analyst=assigned,note='Seeded synthetic investigation outcome.',timestamp=min(now,when+timedelta(minutes=15))))
    await db.commit()
