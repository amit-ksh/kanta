from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import settings
from app.sie.client import DECIDE_MODEL

router = APIRouter(prefix="/api/meta", tags=["meta"])


class ModelOut(BaseModel):
    capability: str
    model: str
    role: Literal["primary", "fallback"] = "primary"
    used: bool = True


@router.get("/models", response_model=list[ModelOut])
def list_models():
    """Inventory of the configured live audit path, independent of the current dataset."""
    models = [
        ModelOut(capability="ocr", model=settings.sie_ocr_model),
        ModelOut(capability="document", model=settings.sie_doc_model),
        ModelOut(capability="transcribe", model=settings.sie_stt_model),
        ModelOut(capability="classify", model=settings.sie_classify_model),
        ModelOut(capability="extract", model=settings.sie_extract_llm_model),
        ModelOut(capability="embed", model=settings.sie_embed_model),
        ModelOut(capability="rerank", model=settings.sie_rerank_model, used=settings.match_rerank),
        ModelOut(
            capability="guard",
            model=settings.sie_chat_model if settings.sie_guard_model == "llm" else settings.sie_guard_model,
        ),
        ModelOut(capability="pii", model=settings.sie_pii_model),
        ModelOut(capability="translate", model=settings.sie_translate_model, used=False),
    ]
    llm_specs = {"reply": settings.llm_reply_model}
    if settings.decide_engine == "llm":
        llm_specs["decide"] = settings.llm_decide_model
    elif settings.decide_engine == "gliner-decide":
        models.append(ModelOut(capability="decide", model=DECIDE_MODEL))

    for capability, spec in llm_specs.items():
        models.append(ModelOut(capability=capability, model=spec.partition(":")[2]))
    if fallback := settings.llm_fallback_model:
        model = fallback.partition(":")[2]
        for capability in llm_specs:
            models.append(ModelOut(capability=capability, model=model, role="fallback"))
        if fallback != f"sie:{settings.sie_extract_llm_model}":
            models.append(ModelOut(capability="extract", model=model, role="fallback"))
    # Table extraction falls back to regex. GLiNER2 is used for other structured records.
    models.append(ModelOut(capability="extract", model=settings.sie_extract_model, role="fallback"))
    return models
