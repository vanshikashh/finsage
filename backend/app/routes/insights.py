"""
GET /insights/*

Every number here is computed from whatever's actually in the database —
nothing hardcoded. If no statements have been uploaded yet, these return
empty/zeroed responses rather than sample data, on purpose, so the
frontend can tell the difference between "no data yet" and "here's data."
"""

from collections import defaultdict
from statistics import mean, pstdev

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models.transaction import Transaction
from app.models.user import User
from app.services.classification import is_known_subscription_merchant

router = APIRouter()


@router.get("/summary")
def summary(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    txns = db.query(Transaction).filter(
        Transaction.user_id == current_user.user_id, Transaction.direction == "debit"
    ).all()

    if not txns:
        return {"total_spent": 0, "transaction_count": 0, "categories": []}

    total = sum(t.amount for t in txns)
    by_cat = defaultdict(float)
    for t in txns:
        by_cat[t.category] += t.amount

    categories = sorted(
        [
            {
                "category": cat,
                "amount": round(amt, 2),
                "pct": round((amt / total) * 100, 1) if total else 0,
            }
            for cat, amt in by_cat.items()
        ],
        key=lambda c: c["amount"],
        reverse=True,
    )

    return {
        "total_spent": round(total, 2),
        "transaction_count": len(txns),
        "categories": categories,
        "top_category": categories[0]["category"] if categories else None,
    }


@router.get("/category/{category}")
def category_breakdown(
    category: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """Merchant-level drill-down within a single category — powers the
    food (or any category) breakdown in dashboard.html."""
    txns = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == current_user.user_id,
            Transaction.category == category,
            Transaction.direction == "debit",
        )
        .all()
    )

    by_merchant = defaultdict(lambda: {"amount": 0.0, "count": 0})
    for t in txns:
        key = t.merchant_token or t.merchant_raw
        by_merchant[key]["amount"] += t.amount
        by_merchant[key]["count"] += 1

    merchants = sorted(
        [
            {"merchant": m, "amount": round(v["amount"], 2), "count": v["count"]}
            for m, v in by_merchant.items()
        ],
        key=lambda m: m["amount"],
        reverse=True,
    )

    return {"category": category, "merchants": merchants}


@router.get("/subscriptions")
def subscriptions(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Real (if simple) recurrence detection: groups debit transactions by
    (merchant, amount) and flags groups seen 2+ times as recurring. This
    is the Phase-1 stand-in for the periodicity/frequency model planned
    in ml/subscriptions — works correctly once there's more than one
    month of data; with a single month it will under-detect, which is
    the honest behavior rather than faking a second occurrence."""
    txns = db.query(Transaction).filter(
        Transaction.user_id == current_user.user_id, Transaction.direction == "debit"
    ).all()

    groups = defaultdict(list)
    for t in txns:
        key = (t.merchant_token, round(t.amount, 2))
        groups[key].append(t.txn_date)

    results = []
    for (merchant, amount), dates in groups.items():
        if len(dates) >= 2:
            results.append({
                "merchant": merchant,
                "amount": amount,
                "occurrences": len(dates),
                "is_known_subscription_service": is_known_subscription_merchant(merchant),
            })

    results.sort(key=lambda r: r["amount"], reverse=True)
    annual_estimate = sum(r["amount"] for r in results) * 12

    return {"subscriptions": results, "estimated_annual_cost": round(annual_estimate, 2)}


@router.get("/category-trend")
def category_trend(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Month-by-month totals PER CATEGORY, built from actual txn_date
    values — powers the switchable trend chart on summary.html ('how did
    Food change over the months I've uploaded' vs Travel, etc). Returns
    every month that has ANY data and every category that appears at
    least once, with 0 filled in for a category in a month it didn't
    occur — real zeros, not missing data, so the chart doesn't have to
    guess whether a gap means "no spending" or "no data"."""
    txns = db.query(Transaction).filter(
        Transaction.user_id == current_user.user_id, Transaction.direction == "debit"
    ).all()

    if not txns:
        return {"months": [], "categories": {}}

    months = sorted({t.txn_date.strftime("%Y-%m") for t in txns})
    categories = sorted({t.category for t in txns})

    totals = {cat: {m: 0.0 for m in months} for cat in categories}
    for t in txns:
        key = t.txn_date.strftime("%Y-%m")
        totals[t.category][key] += t.amount

    return {
        "months": months,
        "categories": {
            cat: [round(totals[cat][m], 2) for m in months]
            for cat in categories
        },
    }


@router.get("/monthly")
def monthly_breakdown(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Real month-by-month totals — grouped from whatever statements have
    actually been uploaded. With one month of data, returns one row. No
    fabricated history."""
    txns = db.query(Transaction).filter(
        Transaction.user_id == current_user.user_id, Transaction.direction == "debit"
    ).all()

    if not txns:
        return {"months": []}

    by_month = defaultdict(list)
    for t in txns:
        key = t.txn_date.strftime("%Y-%m")
        by_month[key].append(t)

    months = []
    for month, month_txns in sorted(by_month.items()):
        total = sum(t.amount for t in month_txns)
        by_cat = defaultdict(float)
        for t in month_txns:
            by_cat[t.category] += t.amount
        top_cat = max(by_cat.items(), key=lambda kv: kv[1]) if by_cat else (None, 0)
        months.append({
            "month": month,
            "total_spent": round(total, 2),
            "transaction_count": len(month_txns),
            "top_category": top_cat[0],
            "top_category_pct": round((top_cat[1] / total) * 100, 1) if total else 0,
        })

    return {"months": months}


@router.get("/anomalies")
def anomalies(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Real statistical anomaly detection using a robust median + MAD
    (median absolute deviation) method. A plain mean/stdev threshold gets
    distorted by the very outlier it's trying to catch when sample sizes
    are small (the outlier inflates the mean and stdev it's compared
    against) — median/MAD doesn't have that problem. This is a documented
    Phase-1 baseline; the Isolation Forest model planned in ml/anomaly
    replaces this once there's enough data per user to train one."""
    from statistics import median

    txns = db.query(Transaction).filter(
        Transaction.user_id == current_user.user_id, Transaction.direction == "debit"
    ).all()
    if not txns:
        return {"anomalies": []}

    by_cat = defaultdict(list)
    for t in txns:
        by_cat[t.category].append(t)

    results = []
    for category, cat_txns in by_cat.items():
        if len(cat_txns) < 2:
            continue  # no baseline to compare a single transaction against

        amounts = [t.amount for t in cat_txns]
        med = median(amounts)
        if med == 0:
            continue

        deviations = [abs(a - med) for a in amounts]
        mad = median(deviations)

        for t in cat_txns:
            if mad > 0:
                modified_z = 0.6745 * (t.amount - med) / mad
                is_anomaly = modified_z > 3.5 and t.amount > med * 2
            else:
                is_anomaly = t.amount > med * 4 and t.amount > 500

            if is_anomaly:
                results.append({
                    "merchant": t.merchant_token,
                    "category": category,
                    "amount": round(t.amount, 2),
                    "category_median": round(med, 2),
                    "multiplier": round(t.amount / med, 1) if med else None,
                    "date": t.txn_date.isoformat(),
                })

    results.sort(key=lambda a: a["multiplier"] or 0, reverse=True)
    return {"anomalies": results, "method": "median_mad_robust"}


@router.get("/forecast")
def forecast(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Naive baseline forecast: average of the last up to 3 months of
    real totals. Documented as a baseline — the Prophet model planned in
    ml/forecasting replaces this once there's enough monthly history for
    seasonality to mean anything (Prophet needs more than 1-2 points)."""
    monthly = monthly_breakdown(db, current_user)["months"]
    if len(monthly) < 2:
        return {"available": False, "reason": "Need at least 2 months of data for a baseline forecast.", "months_available": len(monthly)}

    recent = monthly[-3:]
    totals = [m["total_spent"] for m in recent]
    predicted = sum(totals) / len(totals)
    trend = "up" if len(totals) >= 2 and totals[-1] > totals[0] else "down" if len(totals) >= 2 and totals[-1] < totals[0] else "flat"

    return {
        "available": True,
        "predicted_next_month": round(predicted, 2),
        "based_on_months": [m["month"] for m in recent],
        "trend": trend,
        "method": "average_of_last_3_months",
    }
