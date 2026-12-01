from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import ingest
from app.routers import bills, messages, public, runs, simulator, transporters, whatsapp


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await ingest.recover()
    yield
    await ingest.shutdown()


app = FastAPI(title="Freight Audit Agent API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(whatsapp.router)
app.include_router(simulator.router)
app.include_router(bills.router)
app.include_router(bills.files)
app.include_router(runs.router)
app.include_router(transporters.router)
app.include_router(messages.router)
app.include_router(public.router)


@app.get("/health")
def health():
    return {"status": "ok"}
