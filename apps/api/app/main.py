from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import bills, runs, simulator, whatsapp

app = FastAPI(title="Freight Audit Agent API")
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


@app.get("/health")
def health():
    return {"status": "ok"}
