"""
Turns a parsed QueryIntent into real, computed facts — actual SQL/Python
arithmetic over the user's transactions, never numbers an LLM invented.
This is the "structured pre-aggregation" half of the hybrid RAG design:
retrieval alone (handing an LLM a pile of matching transactions) is bad
at answering "why was February expensive" correctly, because summing and
comparing is exactly the kind of arithmetic LLMs get subtly wrong at
scale. Compute the real numbers here; the LLM's only job (see llm.py) is
turning already-correct numbers into a readable sentence.
"""

from collections import defaultdict
from statistics import mean

from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.services.query_parser import QueryIntent


def _base_query(db: Session, user_id: str):
    return db.query(Transaction).filter(Transaction.user_id == user_id, Transaction.direction == "debit")


def _in_range(txn_date, start_month, end_month) -> bool:
    if not start_month:
        return True
    key = f"{txn_date.year:04d}-{txn_date.month:02d}"
    return start_month <= key <= end_month


def gather_facts(db: Session, user_id: str, intent: QueryIntent) -> dict:
    all_txns = _base_query(db, user_id).all()

    if not all_txns:
        return {"has_data": False}

    # These query types already have real, tested computations in
    # insights.py — reuse them directly instead of re-deriving the same
    # logic here (which is exactly how insights.py's own forecast()
    # already reuses monthly_breakdown()). The user object these
    # functions expect is only ever used for its .user_id, so a tiny
    # stand-in is enough without importing the real User model here.
    if intent.query_type in ("subscriptions", "anomalies", "forecast"):
        from app.routes import insights as insights_routes

        class _UserStub:
            def __init__(self, uid):
                self.user_id = uid

        user_stub = _UserStub(user_id)
        if intent.query_type == "subscriptions":
            return {"has_data": True, "query_type": "subscriptions", **insights_routes.subscriptions(db, user_stub)}
        if intent.query_type == "anomalies":
            return {"has_data": True, "query_type": "anomalies", **insights_routes.anomalies(db, user_stub)}
        if intent.query_type == "forecast":
            return {"has_data": True, "query_type": "forecast", **insights_routes.forecast(db, user_stub)}

    txns = [t for t in all_txns if _in_range(t.txn_date, intent.start_month, intent.end_month)]
    if intent.category:
        txns = [t for t in txns if t.category == intent.category]

    facts = {
        "has_data": True,
        "period": f"{intent.start_month} to {intent.end_month}" if intent.start_month else "all time",
        "category_filter": intent.category,
        "transaction_count": len(txns),
        "total_spent": round(sum(t.amount for t in txns), 2),
    }

    by_cat = defaultdict(float)
    for t in txns:
        by_cat[t.category] += t.amount
    facts["by_category"] = sorted(
        [{"category": c, "amount": round(a, 2)} for c, a in by_cat.items()],
        key=lambda x: x["amount"], reverse=True,
    )

    by_merchant = defaultdict(float)
    for t in txns:
        by_merchant[t.merchant_token] += t.amount
    facts["top_merchants"] = sorted(
        [{"merchant": m, "amount": round(a, 2)} for m, a in by_merchant.items()],
        key=lambda x: x["amount"], reverse=True,
    )[:8]

    if intent.query_type == "compare" and intent.compare_month:
        month_txns = [t for t in all_txns if f"{t.txn_date.year:04d}-{t.txn_date.month:02d}" == intent.compare_month]
        other_months = defaultdict(list)
        for t in all_txns:
            key = f"{t.txn_date.year:04d}-{t.txn_date.month:02d}"
            if key != intent.compare_month:
                other_months[key].append(t)

        month_total = sum(t.amount for t in month_txns)
        other_totals = [sum(t.amount for t in mt) for mt in other_months.values()]
        avg_other = mean(other_totals) if other_totals else None

        month_by_cat = defaultdict(float)
        for t in month_txns:
            month_by_cat[t.category] += t.amount
        avg_by_cat = defaultdict(float)
        for mt in other_months.values():
            for t in mt:
                avg_by_cat[t.category] += t.amount / max(len(other_months), 1)

        deltas = []
        for cat in set(month_by_cat) | set(avg_by_cat):
            delta = month_by_cat.get(cat, 0) - avg_by_cat.get(cat, 0)
            if abs(delta) > 1:
                deltas.append({"category": cat, "this_month": round(month_by_cat.get(cat, 0), 2),
                                "typical_month": round(avg_by_cat.get(cat, 0), 2), "delta": round(delta, 2)})
        deltas.sort(key=lambda d: d["delta"], reverse=True)

        facts["compare"] = {
            "month": intent.compare_month,
            "month_total": round(month_total, 2),
            "average_other_month_total": round(avg_other, 2) if avg_other is not None else None,
            "difference": round(month_total - avg_other, 2) if avg_other is not None else None,
            "months_available_for_comparison": len(other_months),
            "biggest_category_increases": deltas[:5],
        }

    return facts
