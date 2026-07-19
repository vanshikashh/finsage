"""
Turns a natural-language question into a structured intent: what time
period, what category (if any), and what kind of question it is. This is
deliberately deterministic pattern matching, not an LLM call — same
Phase-1-baseline philosophy as classification.py. It's honest about what
it can and can't parse, and the assistant route falls back to a general
summary for anything it doesn't recognize rather than guessing wrong.

Why this step exists at all: an LLM asked "how much did I spend on food
in February" will happily read a pile of raw transactions and get the
arithmetic wrong, or (worse) confidently make up a plausible-sounding
number. Parsing the actual filters first and computing them with real
SQL/Python arithmetic (see aggregation.py) means the LLM's job is only
ever "explain this correct number in plain English" — it never does the
math itself.
"""

import re
from calendar import month_name
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

MONTH_NAMES = {m.lower(): i for i, m in enumerate(month_name) if m}
MONTH_ABBREV = {m.lower()[:3]: i for i, m in enumerate(month_name) if m}

CATEGORY_SYNONYMS = {
    "food": "Food", "eating": "Food", "dining": "Food", "restaurants": "Food",
    "travel": "Travel", "trips": "Travel", "cabs": "Travel", "flights": "Travel",
    "shopping": "Shopping",
    "housing": "Housing", "rent": "Housing",
    "utilities": "Utilities", "bills": "Utilities",
    "entertainment": "Entertainment",
    "groceries": "Groceries", "grocery": "Groceries",
    "fees": "Fees & Taxes", "taxes": "Fees & Taxes", "tax": "Fees & Taxes",
    "gst": "Fees & Taxes", "bank charges": "Fees & Taxes",
    "income": "Income", "salary": "Income",
}

QUERY_TYPE_PATTERNS = [
    ("compare", [r"\bwhy\b.*\bexpensive\b", r"\bwhy\b.*\bmore\b", r"\bcompare[d]?\b", r"\bincreas", r"\bvs\.?\b", r"\bversus\b"]),
    ("top_categories", [r"\btop\b.*\bcategor", r"\bbiggest\b.*\bcategor", r"\bwhere.*(spend|money).*go", r"\bbreakdown\b"]),
    ("top_merchants", [r"\btop\b.*(merchant|place|store|vendor)", r"\bwhere.*(spend|shop)\b.*most", r"\bmost.*at\b"]),
    ("subscriptions", [r"\bsubscription", r"\brecurring\b"]),
    ("anomalies", [r"\bunusual\b", r"\banomal", r"\bsuspicious\b", r"\bstrange\b", r"\bweird\b.*(charge|transaction|spend)"]),
    ("forecast", [r"\bforecast\b", r"\bpredict", r"\bnext month\b", r"\bexpect.*spend"]),
    ("total", [r"\bhow much\b", r"\btotal\b", r"\bspent\b", r"\bspend\b"]),
]


@dataclass
class QueryIntent:
    query_type: str                          # total | compare | top_categories | top_merchants | subscriptions | anomalies | forecast | general
    category: Optional[str] = None           # a VALID_CATEGORIES value, or None for "all categories"
    start_month: Optional[str] = None        # "YYYY-MM"
    end_month: Optional[str] = None          # "YYYY-MM" inclusive
    compare_month: Optional[str] = None      # for "compare" queries: the month being explained
    raw_question: str = ""
    matched_terms: list = field(default_factory=list)   # for transparency: what we actually keyed off


def _detect_category(q: str) -> Optional[str]:
    for term, category in CATEGORY_SYNONYMS.items():
        if re.search(r"\b" + re.escape(term) + r"\b", q):
            return category
    return None


def _detect_query_type(q: str) -> str:
    for qtype, patterns in QUERY_TYPE_PATTERNS:
        for pat in patterns:
            if re.search(pat, q):
                return qtype
    return "general"


def _month_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + delta
    return idx // 12, idx % 12 + 1


def _detect_date_range(q: str, reference: date) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Returns (start_month, end_month, compare_month). reference is the
    'today' to interpret relative terms against — the caller passes in
    the most recent transaction date in the user's own data, not the
    real wall-clock date, since statements are often historical."""
    ref_y, ref_m = reference.year, reference.month

    if re.search(r"\bthis month\b", q):
        key = _month_key(ref_y, ref_m)
        return key, key, None

    if re.search(r"\blast month\b", q):
        y, m = _shift_month(ref_y, ref_m, -1)
        key = _month_key(y, m)
        return key, key, None

    if re.search(r"\bthis year\b", q):
        return _month_key(ref_y, 1), _month_key(ref_y, 12), None

    m = re.search(r"\blast (\d+) months\b", q)
    if m:
        n = int(m.group(1))
        y, mo = _shift_month(ref_y, ref_m, -(n - 1))
        return _month_key(y, mo), _month_key(ref_y, ref_m), None

    # Named month, e.g. "in february" or "feb 2026" — optionally with a year
    for name, num in {**MONTH_NAMES, **MONTH_ABBREV}.items():
        if re.search(r"\b" + name + r"\b", q):
            year_match = re.search(r"\b(20\d{2})\b", q)
            year = int(year_match.group(1)) if year_match else ref_y
            key = _month_key(year, num)
            is_why = bool(re.search(r"\bwhy\b", q))
            return key, key, (key if is_why else None)

    return None, None, None


def parse_question(question: str, reference_date: date) -> QueryIntent:
    q = question.lower().strip()

    query_type = _detect_query_type(q)
    category = _detect_category(q)
    start_month, end_month, compare_month = _detect_date_range(q, reference_date)

    if query_type == "compare" and not compare_month and start_month:
        compare_month = start_month
    if query_type == "compare" and not compare_month:
        # "why was it expensive" with no month named — assume the most
        # recent month, since that's the only sensible default that
        # doesn't require guessing which month the user means.
        compare_month = _month_key(reference_date.year, reference_date.month)

    matched = []
    if category:
        matched.append(f"category={category}")
    if start_month:
        matched.append(f"period={start_month}..{end_month}")
    if compare_month:
        matched.append(f"compare_month={compare_month}")

    return QueryIntent(
        query_type=query_type,
        category=category,
        start_month=start_month,
        end_month=end_month,
        compare_month=compare_month,
        raw_question=question,
        matched_terms=matched,
    )
