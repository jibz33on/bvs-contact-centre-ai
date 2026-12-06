"""Expose the chatbot through FastAPI with shared service dependencies."""

import logging
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.cases.postgres import PostgresApplicationRepository
from app.chat.nova_reply import NovaResponder
from app.chat.nova_understanding import NovaUnderstander
from app.chat.rate_limit import SlidingWindowRateLimiter
from app.chat.schemas import ChatRequest, ChatResponse
from app.chat.service import ChatService
from app.chat.session_store import InMemorySessionStore
from app.config import get_settings
from app.integrations.acknowledgement import acknowledgement_sender
from app.integrations.bedrock import chat_bedrock_models
from app.routes.tickets import get_tickets
from app.staff.requests import PostgresRequestLog

router = APIRouter(tags=["chat"])
logger = logging.getLogger(__name__)


@lru_cache
def get_chat_nova() -> NovaUnderstander | None:
    settings = get_settings()
    if not settings.chat_nova_enabled:
        return None
    try:
        models = chat_bedrock_models(
            settings.aws_region,
            settings.chat_understanding_model,
            settings.chat_understanding_timeout_seconds,
        )
        return NovaUnderstander(models, settings.chat_understanding_history_messages)
    except Exception:  # noqa: BLE001 - client setup must not prevent chat replies
        logger.warning("chat understanding fallback reason=unavailable")
        return None


@lru_cache
def get_chat_responder() -> NovaResponder | None:
    settings = get_settings()
    if not settings.chat_reply_enabled:
        return None
    try:
        models = chat_bedrock_models(
            settings.aws_region,
            settings.chat_reply_model,
            settings.chat_reply_timeout_seconds,
            settings.chat_reply_fallback_model,
        )
        return NovaResponder(models, settings.chat_reply_history_messages)
    except Exception:  # noqa: BLE001 - client setup must not prevent chat replies
        logger.warning("chat reply fallback reason=unavailable")
        return None


@lru_cache
def get_chat_service() -> ChatService:
    settings = get_settings()
    store = InMemorySessionStore(
        ttl_seconds=settings.chat_session_ttl_seconds,
        max_sessions=settings.chat_max_sessions,
    )
    return ChatService(
        store,
        history_turns=settings.chat_history_turns,
        repository=PostgresApplicationRepository(),
        nova=get_chat_nova(),
        responder=get_chat_responder(),
        tickets=get_tickets(),
        requests=PostgresRequestLog(),
        acknowledgement=acknowledgement_sender(
            settings,
            lambda message, sent: get_tickets().record_ack(
                message.ticket_number, sent, message.email
            ),
            lambda message: get_tickets().claim_ack(message.ticket_number),
        ),
    )


@lru_cache
def get_rate_limiter() -> SlidingWindowRateLimiter:
    settings = get_settings()
    return SlidingWindowRateLimiter(
        limit=settings.chat_rate_limit_per_minute, window_seconds=60
    )


def enforce_rate_limit(
    request: Request,
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
) -> None:
    # uvicorn runs with --proxy-headers, so behind Caddy this is the visitor's IP, not Caddy's.
    client = request.client.host if request.client else "unknown"
    retry_after = limiter.check(client)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "rate_limited",
                "message": "Too many messages. Please wait a moment.",
            },
            headers={"Retry-After": str(max(1, round(retry_after)))},
        )


@router.post("/chat", dependencies=[Depends(enforce_rate_limit)])
def chat(
    body: ChatRequest, service: Annotated[ChatService, Depends(get_chat_service)]
) -> ChatResponse:
    """One customer message in, the assistant's reply out. Sync on purpose: later stages call
    Bedrock through boto3 (blocking), and FastAPI runs sync endpoints on a thread pool."""
    return service.handle(body)
