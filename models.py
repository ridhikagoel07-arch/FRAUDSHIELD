"""Persisted payments, investigation decisions and immutable report snapshots."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Float, Integer, Boolean, DateTime, JSON, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base

def now():return datetime.now(timezone.utc)
def uid():return str(uuid.uuid4())
class Transaction(Base):
    __tablename__='transactions_v3'
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    tx_id:Mapped[str]=mapped_column(String(40),unique=True,index=True)
    customer_id:Mapped[str]=mapped_column(String(40),index=True)
    customer_name:Mapped[str]=mapped_column(String(100),default='Demo customer')
    merchant:Mapped[str]=mapped_column(String(100))
    merchant_category:Mapped[str]=mapped_column(String(40),default='retail')
    amount:Mapped[float]=mapped_column(Float)
    currency:Mapped[str]=mapped_column(String(3),default='INR')
    baseline_amount:Mapped[float]=mapped_column(Float,default=5000)
    location_city:Mapped[str]=mapped_column(String(80))
    home_city:Mapped[str]=mapped_column(String(80),default='Delhi')
    location_country:Mapped[str]=mapped_column(String(8),default='IN')
    location_lat:Mapped[float|None]=mapped_column(Float,nullable=True)
    location_lon:Mapped[float|None]=mapped_column(Float,nullable=True)
    device_type:Mapped[str]=mapped_column(String(30),default='Mobile')
    new_device:Mapped[bool]=mapped_column(Boolean,default=False)
    is_vpn:Mapped[bool]=mapped_column(Boolean,default=False)
    velocity_1h:Mapped[int]=mapped_column(Integer,default=1)
    timestamp:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,index=True)
    risk_score:Mapped[int]=mapped_column(Integer,default=0)
    risk_level:Mapped[str]=mapped_column(String(12),default='low',index=True)
    fraud_probability:Mapped[float]=mapped_column(Float,default=0)
    recommended_action:Mapped[str]=mapped_column(String(40),default='monitor')
    case_status:Mapped[str]=mapped_column(String(24),default='unreviewed',index=True)
    assigned_to:Mapped[str]=mapped_column(String(60),default='Unassigned')
    analysis:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class CaseEvent(Base):
    __tablename__='case_events_v3'
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    tx_id:Mapped[str]=mapped_column(ForeignKey('transactions_v3.tx_id'),index=True)
    status:Mapped[str]=mapped_column(String(24))
    analyst:Mapped[str]=mapped_column(String(60))
    note:Mapped[str]=mapped_column(Text,default='')
    timestamp:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Report(Base):
    __tablename__='report_snapshots_v3'
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    kind:Mapped[str]=mapped_column(String(24))
    title:Mapped[str]=mapped_column(String(160))
    tx_id:Mapped[str|None]=mapped_column(String(40),nullable=True)
    snapshot:Mapped[dict]=mapped_column(JSON)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class ReportSchedule(Base):
    __tablename__='report_schedule_v3'
    id:Mapped[int]=mapped_column(Integer,primary_key=True,default=1)
    enabled:Mapped[bool]=mapped_column(Boolean,default=False)
    frequency:Mapped[str]=mapped_column(String(12),default='daily')
    hour_ist:Mapped[int]=mapped_column(Integer,default=9)
    days:Mapped[int]=mapped_column(Integer,default=7)
    next_run:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    last_run:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
