import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.pipeline.events import bus

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("/{run_id}/events")
async def run_events(run_id: str):
    async def gen():
        async for e in bus.subscribe(run_id):
            yield f"data: {json.dumps(e, default=str)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})
