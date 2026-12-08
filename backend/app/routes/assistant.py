import logging
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from app.llm import client, prompts, tools

router = APIRouter()
log = logging.getLogger("nids.assistant")


class AssistantRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    alert_id: str | None = Field(default=None, max_length=120)


@router.post("/assistant")
def assistant(req: AssistantRequest):  # plain `def`: runs in a worker thread, so the LLM call can block
    ctx = tools.build_context(req.alert_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="alert not found")
    if not client.configured():
        return {"reply": tools.plain_summary(ctx)}
    try:
        reply = client.generate(prompts.SYSTEM, prompts.user_prompt(tools.to_json(ctx), req.message))
    except Exception:
        log.exception("LLM call failed")
        raise HTTPException(status_code=502, detail="assistant unavailable")
    if not reply:
        raise HTTPException(status_code=502, detail="assistant returned no text")
    return {"reply": reply}
