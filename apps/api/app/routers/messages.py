import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import SessionLocal
from app.models import Message
from app.pipeline.steps.act import ReleaseError, release_message
from app.routers.bills import BillMessage, message_out

router = APIRouter(prefix="/api/messages", tags=["messages"])


class ReleaseRequest(BaseModel):
    approver: str = Field(min_length=1, max_length=100, pattern=r"\S")


def load(message_id: str) -> BillMessage:
    with SessionLocal() as session:
        return message_out(session.get(Message, message_id))


@router.post("/{message_id}/release", response_model=BillMessage)
async def release(message_id: str, request: ReleaseRequest):
    try:
        await asyncio.to_thread(release_message, message_id, request.approver.strip())
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ReleaseError as exc:
        raise HTTPException(409, str(exc)) from exc
    return await asyncio.to_thread(load, message_id)
