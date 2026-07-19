"""
User accounts. Deliberately minimal — email + password hash. Nothing here
touches the "PII-blind by construction" promise made for financial data:
that guarantee is about transactions (names, account numbers, raw
descriptions never reach the backend), not about having no concept of an
account at all. A login system inherently needs an identifier for the
person logging in; what it must never do is let that identifier leak into
the anonymized transaction data, which is why Statement/Transaction/
MerchantOverride only ever store a user_id foreign key, never anything
about the user themselves.
"""

import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime

from app.db import Base


def gen_id():
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    user_id = Column(String, primary_key=True, default=gen_id)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
