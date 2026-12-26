"""Chat API with JSON and SSE streaming endpoints for the Genie AI assistant."""

import asyncio
import json
import secrets
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.agent.genie import run_genie_turn
from app.database import get_db
from app.models import ChatMessage, ChatSession, User, utcnow
from app.schemas import ChatRequest, ChatResponse
from app.security import get_current_user

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _get_or_create_session(db: Session, user: User, session_id: str | None, first_message: str) -> ChatSession:
    if session_id:
        sess = (
            db.execute(
                select(ChatSession)
                .where(ChatSession.id == session_id, ChatSession.user_id == user.id)
                .options(joinedload(ChatSession.messages))
            )
            .unique()
            .scalar_one_or_none()
        )
        if sess:
            return sess
    new_id = f"SES-{secrets.token_hex(6).upper()}"
    sess = ChatSession(
        id=new_id,
        user_id=user.id,
        title=first_message[:60] or "New Order Chat",
        state={},
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return sess


@router.get("/sessions")
def list_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sessions = (
        db.execute(
            select(ChatSession)
            .where(ChatSession.user_id == current_user.id)
            .order_by(ChatSession.updated_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": s.id,
            "title": s.title,
            "updated_at": s.updated_at,
        }
        for s in sessions
    ]


@router.get("/sessions/{session_id}")
def get_session(session_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sess = (
        db.execute(
            select(ChatSession)
            .where(ChatSession.id == session_id, ChatSession.user_id == current_user.id)
            .options(joinedload(ChatSession.messages))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return {
        "id": sess.id,
        "title": sess.title,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_trace": m.tool_trace,
                "recommendations": m.recommendations,
                "created_at": m.created_at,
            }
            for m in sess.messages
        ],
    }


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sess = _get_or_create_session(db, current_user, payload.session_id, payload.message)
    history = [{"role": m.role, "content": m.content} for m in sess.messages]

    result = run_genie_turn(
        db=db,
        user=current_user,
        message=payload.message,
        history=history,
        session_state=sess.state or {},
    )

    db.add(ChatMessage(session_id=sess.id, role="user", content=payload.message))
    db.add(
        ChatMessage(
            session_id=sess.id,
            role="assistant",
            content=result["reply"],
            tool_trace=result["tool_trace"],
            recommendations=result["recommendations"],
        )
    )
    sess.state = result["session_state"]
    sess.updated_at = utcnow()
    db.commit()

    return ChatResponse(
        session_id=sess.id,
        reply=result["reply"],
        agent_mode=result["agent_mode"],
        tool_trace=result["tool_trace"],
        recommendations=result["recommendations"],
        cart=result["cart"],
        preview=result["preview"],
        order=result["order"],
        needs_clarification=result["needs_clarification"],
        needs_confirmation=result["needs_confirmation"],
        needs_high_value_confirmation=result["needs_high_value_confirmation"],
    )


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """SSE endpoint streaming MCP tool-call trace, reply chunks, and final structured state."""
    sess = _get_or_create_session(db, current_user, payload.session_id, payload.message)
    history = [{"role": m.role, "content": m.content} for m in sess.messages]

    result = run_genie_turn(
        db=db,
        user=current_user,
        message=payload.message,
        history=history,
        session_state=sess.state or {},
    )

    db.add(ChatMessage(session_id=sess.id, role="user", content=payload.message))
    db.add(
        ChatMessage(
            session_id=sess.id,
            role="assistant",
            content=result["reply"],
            tool_trace=result["tool_trace"],
            recommendations=result["recommendations"],
        )
    )
    sess.state = result["session_state"]
    sess.updated_at = utcnow()
    db.commit()

    async def event_gen() -> AsyncGenerator[str, None]:
        def sse(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"

        for trace in result["tool_trace"]:
            yield sse("tool", trace)
            await asyncio.sleep(0.02)

        # Stream reply in smooth token chunks
        words = result["reply"].split(" ")
        chunk_size = 4
        for idx in range(0, len(words), chunk_size):
            piece = " ".join(words[idx:idx + chunk_size])
            if idx + chunk_size < len(words):
                piece += " "
            yield sse("token", {"text": piece})
            await asyncio.sleep(0.015)

        yield sse(
            "done",
            {
                "session_id": sess.id,
                "reply": result["reply"],
                "agent_mode": result["agent_mode"],
                "tool_trace": result["tool_trace"],
                "recommendations": result["recommendations"],
                "cart": result["cart"],
                "preview": result["preview"],
                "order": result["order"],
                "needs_clarification": result["needs_clarification"],
                "needs_confirmation": result["needs_confirmation"],
                "needs_high_value_confirmation": result["needs_high_value_confirmation"],
            },
        )

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
