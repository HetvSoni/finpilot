from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, get_owned
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.models import AIConversation, AIMessage, User
from app.models.base import utcnow
from app.schemas.common import Message
from app.schemas.finance import ChatRequest
from app.services.assistant.engine import DEFAULT_SUGGESTIONS, answer_question

router = APIRouter(prefix="/api/ai-assistant", tags=["AI financial assistant"])
chat_limit = rate_limit("assistant", lambda: get_settings().assistant_rate_limit_per_minute)


def _msg_out(msg: AIMessage) -> dict:
    payload = json.loads(msg.payload) if msg.payload else {}
    return {"id": msg.id, "role": msg.role, "content": msg.content, "intent": msg.intent,
            "created_at": msg.created_at.isoformat(), **payload}


@router.get("/suggestions")
def suggestions(_: User = Depends(get_current_user)):
    return {
        "suggestions": [
            "How much did I spend this month?",
            "What is my total income?",
            "Where am I spending the most?",
            "How much money do I have across my accounts?",
            "How much debt do I currently have?",
            "Am I following my monthly budget?",
            "How can I save more money?",
            "What payments are coming up?",
            "How much do I need to save every month to reach my goal?",
            "Which expense category increased the most?",
            "Explain credit utilization",
            "What is the difference between good and bad debt?",
            "How does the debt snowball method work?",
            "When will I be debt-free?",
        ],
        "starter": DEFAULT_SUGGESTIONS,
    }


@router.post("/chat", dependencies=[Depends(chat_limit)])
def chat(body: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Ask a question. The answer is computed from your own records by the
    rule-based financial engine (no external AI service)."""
    if body.conversation_id:
        conv = get_owned(db, AIConversation, body.conversation_id, user, "Conversation")
    else:
        title = body.message if len(body.message) <= 60 else body.message[:57] + "..."
        conv = AIConversation(user_id=user.id, title=title)
        db.add(conv)
        db.flush()
    reply = answer_question(db, user, body.message)
    user_msg = AIMessage(conversation_id=conv.id, user_id=user.id, role="user", content=body.message)
    payload = {k: reply[k] for k in ("kind", "cards", "sources", "suggestions", "disclaimer")}
    bot_msg = AIMessage(conversation_id=conv.id, user_id=user.id, role="assistant", content=reply["content"],
                        intent=reply["intent"], payload=json.dumps(payload))
    db.add_all([user_msg, bot_msg])
    conv.updated_at = utcnow()
    db.commit()
    return {"conversation_id": conv.id, "user_message": _msg_out(user_msg), "reply": _msg_out(bot_msg)}


@router.get("/conversations")
def conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(AIMessage.conversation_id, func.count(AIMessage.id))
                             .where(AIMessage.user_id == user.id).group_by(AIMessage.conversation_id)).all())
    rows = db.scalars(select(AIConversation).where(AIConversation.user_id == user.id).order_by(AIConversation.updated_at.desc()))
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat(), "message_count": counts.get(c.id, 0)} for c in rows]


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = get_owned(db, AIConversation, conversation_id, user, "Conversation")
    return {"id": conv.id, "title": conv.title, "messages": [_msg_out(m) for m in conv.messages]}


@router.delete("/conversations/{conversation_id}", response_model=Message)
def delete_conversation(conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = get_owned(db, AIConversation, conversation_id, user, "Conversation")
    db.delete(conv)
    db.commit()
    return Message(message="Conversation deleted.")
