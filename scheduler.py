import asyncio,logging
from datetime import datetime,timezone,timedelta
from sqlalchemy import select
from app.db.database import Session
from app.models.models import ReportSchedule
from app.services.workspace import create_report,utc
IST=timezone(timedelta(hours=5,minutes=30))

def next_run(hour,frequency,after=None):
    now=after or datetime.now(timezone.utc)
    local=now.astimezone(IST);target=local.replace(hour=hour,minute=0,second=0,microsecond=0)
    if target<=local:target+=timedelta(days=7 if frequency=='weekly' else 1)
    return target.astimezone(timezone.utc)
async def tick():
    async with Session() as db:
        schedule=await db.get(ReportSchedule,1)
        now=datetime.now(timezone.utc)
        if schedule and schedule.enabled and schedule.next_run and utc(schedule.next_run)<=now:
            await create_report(db,days=schedule.days)
            schedule.last_run=now
            schedule.next_run=next_run(schedule.hour_ist,schedule.frequency,now)
            await db.commit()
async def scheduler_loop():
    while True:
        try:await tick()
        except Exception:logging.getLogger(__name__).exception('Scheduled report failed; next tick will retry.')
        await asyncio.sleep(30)
