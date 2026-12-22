"""FraudShield connected demo: API, models, saved investigations and static Next.js UI."""
import asyncio,contextlib,os,logging
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from app.db.database import engine,Base,Session
from app.api.routes import router
from app.ml.fraud_model import get_fraud_model,VERSION
from app.services.seed import seed
from app.services.scheduler import scheduler_loop
logging.basicConfig(level=logging.INFO)
@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(get_fraud_model)
    async with engine.begin() as c:await c.run_sync(Base.metadata.create_all)
    async with Session() as db:await seed(db)
    worker=asyncio.create_task(scheduler_loop())
    yield
    worker.cancel()
    with contextlib.suppress(asyncio.CancelledError):await worker
    await engine.dispose()
app=FastAPI(title='FraudShield AI',version='3.0.0',description='Connected synthetic fraud investigation workspace.',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=[os.getenv('FRONTEND_ORIGIN','https://fraudshield.invalid').rstrip('/'),'http://127.0.0.1:3001','http://localhost:3001','http://127.0.0.1:8020','http://localhost:8020'],allow_methods=['GET','POST','PATCH','PUT'],allow_headers=['Content-Type'])
app.add_middleware(GZipMiddleware,minimum_size=1000)
app.include_router(router)
@app.get('/health')
async def health():return {'service':'FraudShield AI','status':'ok','version':'3.0.0','data_mode':'synthetic_demo','model_version':VERSION,'explanation_engine':'local XGBoost contributions + evidence','external_ai_configured':bool(os.getenv('GOOGLE_API_KEY') or os.getenv('GEMINI_API_KEY'))}
frontend=Path(__file__).resolve().parents[2]/'frontend'/'out'
if frontend.is_dir():app.mount('/',StaticFiles(directory=frontend,html=True),name='workspace')
