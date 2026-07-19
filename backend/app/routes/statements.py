"""
POST /statements/upload

Accepts a batch of already-anonymized transactions (the frontend has
already stripped names/account numbers before this call — see
frontend/index.html maskPII()). Classifies each transaction and writes
it to the database. Returns a summary so the frontend can redirect
straight to the dashboard with something to show.
"""

from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models.transaction import MerchantOverride, Statement, Transaction
from app.models.user import User
from app.services.classification import classify, merchant_similarity, normalize_merchant

router = APIRouter()


class TransactionIn(BaseModel):
    date: str                      # ISO date string, e.g. "2026-02-12"
    amount: float
    direction: Optional[str] = "debit"
    merchant: str                  # already anonymized merchant string


class UploadRequest(BaseModel):
    source_type: str = "csv"
    transactions: List[TransactionIn]


@router.post("/upload")
def upload_statement(
    payload: UploadRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not payload.transactions:
        return {"error": "No transactions provided"}

    first_date = payload.transactions[0].date[:7]  # "YYYY-MM"

    statement = Statement(
        user_id=current_user.user_id,
        upload_month=first_date,
        source_type=payload.source_type,
        txn_count=len(payload.transactions),
        created_at=datetime.utcnow(),
    )
    db.add(statement)
    db.flush()  # get statement_id before inserting children

    # Load this user's overrides once per upload rather than once per
    # transaction. Each override is keyed on an EXACT merchant token the
    # user (or a previous similarity-confirmed move) already classified —
    # so a new transaction first gets an exact dict lookup (fast, precise,
    # zero ambiguity), and only falls back to similarity matching for a
    # merchant token we haven't seen exactly before (e.g. a new branch of
    # a chain the user already corrected once). Scoped to current_user so
    # one account's corrections never leak into another's.
    overrides = {
        o.merchant_token: o.category
        for o in db.query(MerchantOverride).filter(MerchantOverride.user_id == current_user.user_id).all()
    }

    def apply_override(token: str):
        if token in overrides:
            return overrides[token]
        best_category, best_score = None, 0.0
        for ref_token, category in overrides.items():
            score = merchant_similarity(token, ref_token)
            if score > best_score:
                best_category, best_score = category, score
        return best_category if best_score > 0 else None

    stored = 0
    for t in payload.transactions:
        token = normalize_merchant(t.merchant)
        override_category = apply_override(token)
        if override_category:
            category, confidence = override_category, 1.0
        else:
            category, confidence = classify(t.merchant)
        txn = Transaction(
            user_id=current_user.user_id,
            statement_id=statement.statement_id,
            txn_date=date.fromisoformat(t.date),
            amount=t.amount,
            direction=t.direction,
            merchant_raw=t.merchant,
            merchant_token=token,
            category=category,
            confidence=confidence,
        )
        db.add(txn)
        stored += 1

    db.commit()

    return {
        "statement_id": statement.statement_id,
        "transactions_stored": stored,
        "upload_month": first_date,
    }


@router.get("")
def list_statements(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    statements = (
        db.query(Statement)
        .filter(Statement.user_id == current_user.user_id)
        .order_by(Statement.created_at.desc())
        .all()
    )
    return [
        {
            "statement_id": s.statement_id,
            "upload_month": s.upload_month,
            "source_type": s.source_type,
            "txn_count": s.txn_count,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in statements
    ]
