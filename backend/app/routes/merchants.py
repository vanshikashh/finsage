"""
Merchant category overrides.

The keyword dataset in data/merchant_categories.json covers a lot of
brands, but it will never know every merchant a real statement contains —
so the user gets the final say, and that correction should generalize to
obviously-the-same-merchant variants (different branches of a chain, etc)
without having to be repeated per branch, per statement.

"Obviously the same merchant" is decided by merchant_similarity() in
classification.py: it requires the leading content word to match exactly
(the actual brand-name signal), and scores the rest for ranking. That
alone isn't the safety mechanism, though — TWO real incidents happened
here before this design:

  1. An early version guessed a 'brand phrase' from the first two words
     of a narration and applied it immediately. Bank narrations often
     lead with the payment mechanism ('UPI PAYMENT MAKEMYTRIP'), so it
     grabbed 'upi payment' and silently recategorized every UPI
     transaction in the account.
  2. After fixing that, a UPI transaction-type code ('P2M') surviving
     digit-stripping as 'p m', sitting next to our own PII-masking
     placeholder ('account masked'), got suggested and applied the same
     way — 76 unrelated transactions moved.

So now: nothing is EVER applied beyond the exact merchant clicked without
the caller having first seen the real, current list of what else would
be affected (preview-move) and explicitly confirming that exact list
(apply_to) — not a phrase or a re-run of the similarity search at apply
time, which could theoretically drift from what was previewed.
"""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models.transaction import MerchantOverride, Transaction
from app.models.user import User
from app.services.classification import VALID_CATEGORIES, classify, merchant_similarity, normalize_merchant

router = APIRouter()

SIMILARITY_THRESHOLD = 0.15  # lenient — the leading-word gate is the real filter; confirmation is the real safety net


class CategoryUpdate(BaseModel):
    merchant_token: str                  # the exact merchant the user clicked "move" on
    category: str
    apply_to: Optional[List[str]] = None  # exact merchant list from a preview-move call; None = exact-only
    confirm: bool = False                 # required if apply_to contains more than just merchant_token

    @field_validator("category")
    @classmethod
    def category_must_be_valid(cls, v):
        if v not in VALID_CATEGORIES:
            raise ValueError(f"category must be one of {VALID_CATEGORIES}")
        return v


def _user_merchant_counts(db: Session, user_id: str) -> dict:
    """{ merchant_token: transaction_count } across all of this user's transactions."""
    rows = db.query(Transaction.merchant_token).filter(Transaction.user_id == user_id).all()
    counts: dict = {}
    for (token,) in rows:
        counts[token] = counts.get(token, 0) + 1
    return counts


@router.get("/categories")
def list_categories():
    """The fixed set of categories the UI can offer — kept in one place
    (classification.py) so this can never drift out of sync with what
    the classifier actually produces."""
    return {"categories": VALID_CATEGORIES}


@router.get("/preview-move")
def preview_move(
    merchant_token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Everything a 'move to X' click would affect, WITH similarity
    scores, before anything changes. The frontend always calls this
    first; the exact list it returns is what gets sent back as apply_to
    if the user confirms — never re-derived at apply time."""
    token = normalize_merchant(merchant_token)
    counts = _user_merchant_counts(db, current_user.user_id)

    matches = []
    for candidate, count in counts.items():
        score = 1.0 if candidate == token else merchant_similarity(token, candidate)
        if score > 0 or candidate == token:
            matches.append({"merchant": candidate, "transaction_count": count, "similarity": round(score, 2)})

    matches.sort(key=lambda m: (-m["similarity"], m["merchant"]))
    similar = [m for m in matches if m["merchant"] != token and m["similarity"] >= SIMILARITY_THRESHOLD]

    return {
        "merchant_token": token,
        "exact_match": next((m for m in matches if m["merchant"] == token), {"merchant": token, "transaction_count": 0, "similarity": 1.0}),
        "similar_merchants": similar,
        "needs_confirmation": len(similar) > 0,
    }


@router.put("/category")
def set_merchant_category(
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    token = normalize_merchant(payload.merchant_token)
    if not token:
        raise HTTPException(status_code=400, detail="Invalid merchant identifier.")

    apply_to = set(normalize_merchant(m) for m in payload.apply_to) if payload.apply_to else {token}
    apply_to.add(token)  # the clicked merchant is always included

    if len(apply_to) > 1 and not payload.confirm:
        raise HTTPException(
            status_code=409,
            detail="Applying to more than the exact merchant requires confirm=true, with apply_to taken from /merchants/preview-move.",
        )

    for merchant_token in apply_to:
        override = db.get(MerchantOverride, (current_user.user_id, merchant_token))
        if override:
            override.category = payload.category
            override.updated_at = datetime.utcnow()
        else:
            db.add(MerchantOverride(user_id=current_user.user_id, merchant_token=merchant_token, category=payload.category))

    updated = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.user_id, Transaction.merchant_token.in_(apply_to))
        .update({"category": payload.category, "confidence": 1.0}, synchronize_session=False)
    )

    db.commit()

    return {
        "category": payload.category,
        "merchants_updated": sorted(apply_to),
        "transactions_updated": updated,
    }


@router.get("/overrides")
def list_overrides(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    overrides = db.query(MerchantOverride).filter(MerchantOverride.user_id == current_user.user_id).all()
    return {
        "overrides": [
            {"merchant": o.merchant_token, "category": o.category}
            for o in overrides
        ]
    }


@router.delete("/override")
def delete_override(
    merchant_token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Undo: removes the override for this exact merchant AND re-runs the
    keyword classifier on every transaction from it, so a bad correction
    can actually be recovered from, not just stopped from recurring."""
    token = normalize_merchant(merchant_token)
    override = db.get(MerchantOverride, (current_user.user_id, token))
    if not override:
        raise HTTPException(status_code=404, detail="No override found for that merchant.")

    db.delete(override)

    affected_txns = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.user_id, Transaction.merchant_token == token)
        .all()
    )
    for txn in affected_txns:
        category, confidence = classify(txn.merchant_raw or txn.merchant_token)
        txn.category = category
        txn.confidence = confidence

    db.commit()

    return {"merchant": token, "removed": True, "transactions_reclassified": len(affected_txns)}
