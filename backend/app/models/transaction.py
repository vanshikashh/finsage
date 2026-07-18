"""
ORM models. Mirrors the anonymized-by-construction schema in schema.sql,
trimmed to what Phase 1 actually needs: statements and their transactions.
No column here can hold a name, account number, or raw transaction ID —
the frontend is responsible for stripping those before this data ever
arrives (see frontend/index.html, maskPII()).
"""

import uuid
from datetime import datetime

from sqlalchemy import Column, String, Float, Date, DateTime, ForeignKey, Integer
from sqlalchemy.orm import relationship

from app.db import Base


def gen_id():
    return str(uuid.uuid4())


class Statement(Base):
    __tablename__ = "statements"

    statement_id = Column(String, primary_key=True, default=gen_id)
    upload_month = Column(String)          # e.g. "2026-02"
    source_type = Column(String)           # 'csv' | 'xlsx' | 'pdf'
    txn_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    transactions = relationship("Transaction", back_populates="statement")


class Transaction(Base):
    __tablename__ = "transactions"

    txn_id = Column(String, primary_key=True, default=gen_id)
    statement_id = Column(String, ForeignKey("statements.statement_id"))
    txn_date = Column(Date, nullable=False)
    amount = Column(Float, nullable=False)
    direction = Column(String)             # 'debit' | 'credit'
    merchant_raw = Column(String)          # anonymized merchant string, e.g. "swiggy order"
    merchant_token = Column(String)        # normalized, e.g. "swiggy"
    category = Column(String)
    confidence = Column(Float)

    statement = relationship("Statement", back_populates="transactions")
