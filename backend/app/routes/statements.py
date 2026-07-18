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

from app.db import get_db
from app.models.transaction import Statement, Transaction
from app.services.classification import classify, normalize_merchant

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
def upload_statement(payload: UploadRequest, db: Session = Depends(get_db)):
    if not payload.transactions:
        return {"error": "No transactions provided"}

    first_date = payload.transactions[0].date[:7]  # "YYYY-MM"

    statement = Statement(
        upload_month=first_date,
        source_type=payload.source_type,
        txn_count=len(payload.transactions),
        created_at=datetime.utcnow(),
    )
    db.add(statement)
    db.flush()  # get statement_id before inserting children

    stored = 0
    for t in payload.transactions:
        category, confidence = classify(t.merchant)
        txn = Transaction(
            statement_id=statement.statement_id,
            txn_date=date.fromisoformat(t.date),
            amount=t.amount,
            direction=t.direction,
            merchant_raw=t.merchant,
            merchant_token=normalize_merchant(t.merchant),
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
def list_statements(db: Session = Depends(get_db)):
    statements = db.query(Statement).order_by(Statement.created_at.desc()).all()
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
