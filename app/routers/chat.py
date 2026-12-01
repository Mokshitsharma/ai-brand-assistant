"""Chat endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.llm.client import LLMClient, get_llm_client
from app.schemas import ChatRequest, ChatResponse, ErrorResponse
from app.services import chat_service

router = APIRouter(tags=["chat"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    responses={
        404: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def chat(
    req: ChatRequest, db: Session = Depends(get_db), llm: LLMClient = Depends(get_llm_client)
) -> ChatResponse:
    """Send a message to one brand's assistant. Context never crosses brands."""
    result = chat_service.handle_chat(
        db, llm, str(req.brand_id), req.message, get_settings().max_recent_messages
    )
    return ChatResponse(response=result.reply, brand_id=result.brand_id, state=result.state)
