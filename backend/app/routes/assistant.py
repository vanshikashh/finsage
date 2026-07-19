"""
POST /assistant/ask

The hybrid RAG pipeline: parse the question into an intent (query_parser),
compute real facts from the user's own transactions for that intent
(aggregation), then turn those facts into a readable answer (llm — with a
deterministic fallback if no API key is configured). The response
includes the facts it was based on, not just the prose, so the frontend
can show its work rather than asking for blind trust.
"""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models.transaction import Transaction
from app.models.user import User
from app.services.aggregation import gather_facts
from app.services.llm import generate_answer
from app.services.query_parser import parse_question

router = APIRouter()


class AskRequest(BaseModel):
    question: str


@router.post("/ask")
def ask(payload: AskRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not payload.question or not payload.question.strip():
        return {"answer": "Ask me something about your spending — e.g. \"how much did I spend on food last month?\"", "facts": None, "used_llm": False}

    # "Today" for interpreting "this month" / "last month" is the most
    # recent transaction date in the user's OWN data, not the real
    # calendar date — statements are often uploaded well after the fact,
    # so "last month" should mean relative to their data, not today.
    latest = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.user_id, Transaction.direction == "debit")
        .order_by(Transaction.txn_date.desc())
        .first()
    )
    reference_date = latest.txn_date if latest else date.today()

    intent = parse_question(payload.question, reference_date)
    facts = gather_facts(db, current_user.user_id, intent)
    answer, used_llm = generate_answer(payload.question, facts)

    return {
        "answer": answer,
        "query_type": intent.query_type,
        "matched": intent.matched_terms,
        "facts": facts,
        "used_llm": used_llm,
    }
