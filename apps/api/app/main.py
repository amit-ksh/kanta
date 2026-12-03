from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import ingest
from app.config import settings
from app.routers import (
    bills,
    exports,
    messages,
    meta,
    public,
    runs,
    simulator,
    transporters,
    twilio,
    whatsapp,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await ingest.recover()
    yield
    await ingest.shutdown()


def create_app() -> FastAPI:
    app = FastAPI(title="Freight Audit Agent API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )
    app.include_router(whatsapp.router)
    app.include_router(twilio.router)
    app.include_router(simulator.router)
    app.include_router(bills.router)
    app.include_router(exports.router)
    app.include_router(bills.files)
    app.include_router(runs.router)
    app.include_router(transporters.router)
    app.include_router(messages.router)
    app.include_router(public.router)
    app.include_router(meta.router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()
