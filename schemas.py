from datetime import datetime,timezone
from typing import Literal
from pydantic import BaseModel,Field,ConfigDict,field_validator

CaseStatus=Literal['unreviewed','investigating','verification','escalated','confirmed','cleared']
ANALYSTS=['Unassigned','Aarav Mehta','Isha Rao','Neha Kapoor']
class TransactionCreate(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    customer_id:str=Field(default='CUS-DEMO',min_length=1,max_length=40,pattern=r'^[A-Za-z0-9_-]+$')
    customer_name:str=Field(default='Demo customer',max_length=100)
    merchant:str=Field(default='Demo merchant',min_length=1,max_length=100)
    merchant_category:str=Field(default='retail',max_length=40)
    amount:float=Field(gt=0,le=100_000_000,allow_inf_nan=False,strict=True)
    currency:Literal['INR','USD','EUR','GBP']='INR'
    baseline_amount:float=Field(default=5000,gt=0,le=100_000_000,allow_inf_nan=False,strict=True)
    location_city:str=Field(default='Delhi',min_length=1,max_length=80)
    home_city:str=Field(default='Delhi',min_length=1,max_length=80)
    location_country:str=Field(default='IN',min_length=2,max_length=8)
    device_type:str=Field(default='Mobile',max_length=30)
    new_device:bool=False
    is_vpn:bool=False
    velocity_1h:int=Field(default=1,ge=0,le=200,strict=True)
    timestamp:datetime|None=None
    @field_validator('timestamp')
    @classmethod
    def aware(cls,v):
        if v is None:return v
        if v.tzinfo is None:raise ValueError('Timestamp must include its timezone.')
        if v>datetime.now(timezone.utc):raise ValueError('Timestamp cannot be in the future.')
        return v
class CaseUpdate(BaseModel):
    status:CaseStatus
    analyst:Literal['Unassigned','Aarav Mehta','Isha Rao','Neha Kapoor']
    note:str=Field(default='',max_length=2000)
class ChatMessage(BaseModel):
    role:Literal['user','assistant']
    content:str=Field(max_length=5000)
class ChatRequest(BaseModel):
    message:str=Field(min_length=1,max_length=2000)
    history:list[ChatMessage]=Field(default_factory=list,max_length=12)
class ReportRequest(BaseModel):
    kind:Literal['executive','investigation']='executive'
    tx_id:str|None=Field(default=None,max_length=40,pattern=r'^TX-[A-Za-z0-9-]+$')
    days:int=Field(default=7,ge=1,le=365)
class Simulation(BaseModel):
    scenario:Literal['suspicious','routine']='suspicious'
class ScheduleUpdate(BaseModel):
    enabled:bool
    frequency:Literal['daily','weekly']='daily'
    hour_ist:int=Field(default=9,ge=0,le=23)
    days:int=Field(default=7,ge=1,le=90)
