from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Transporter

router = APIRouter(prefix="/api/transporters", tags=["transporters"])


class TransporterOut(BaseModel):
    id: str
    code: str | None
    name: str
    phone: str | None
    preferred_lang: str


@router.get("", response_model=list[TransporterOut])
def list_transporters(session: Session = Depends(get_session)):
    rows = session.scalars(select(Transporter).order_by(Transporter.name, Transporter.id)).all()
    return [
        TransporterOut(id=t.id, code=t.code, name=t.name, phone=t.phone,
                       preferred_lang=t.preferred_lang)
        for t in rows
    ]
