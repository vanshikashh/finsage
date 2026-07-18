"""
Phase 1 classifier: deterministic keyword matching against normalized
merchant tokens. This is intentionally simple — it's the placeholder the
Phase 2 semantic classifier (ml/classification — Sentence-Transformer +
FAISS) replaces. But it's real: every category shown in the UI is computed
from this function against whatever the user actually uploads, not
hardcoded per-transaction.
"""

import re

CATEGORY_KEYWORDS = {
    "Food": [
        "swiggy", "zomato", "restaurant", "cafe", "dominos", "pizza",
        "mcdonald", "kfc", "starbucks", "dine", "eatery", "food",
        "biryani", "bakery", "haldiram",
    ],
    "Travel": [
        "uber", "ola", "irctc", "metro", "indigo", "flight", "airlines",
        "redbus", "railway", "airport", "cab", "taxi", "spicejet", "vistara",
    ],
    "Shopping": [
        "amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho",
        "shopping", "mall", "store", "reliance digital", "croma",
    ],
    "Housing": [
        "rent", "maintenance", "landlord", "housing society", "flat",
        "apartment",
    ],
    "Utilities": [
        "airtel", "jio", "vodafone", "electricity", "recharge",
        "broadband", "wifi", "gas bill", "water bill", "bescom", "mseb",
    ],
    "Entertainment": [
        "netflix", "spotify", "hotstar", "prime video", "bookmyshow",
        "gaana", "youtube premium", "sonyliv", "zee5",
    ],
    "Groceries": [
        "bigbasket", "grofers", "blinkit", "zepto", "dmart", "grocery",
        "supermarket", "instamart",
    ],
    "Income": [
        "salary", "credited", "interest credit", "refund",
    ],
}

# Merchants that are recognizable subscriptions regardless of category —
# used by the subscription-detection endpoint as a hint, real detection
# still runs off recurrence in the data (see routes/insights.py).
KNOWN_SUBSCRIPTION_MERCHANTS = {
    "netflix", "spotify", "hotstar", "prime video", "icloud", "youtube premium",
    "gaana", "sonyliv", "zee5", "jio", "airtel",
}


def normalize_merchant(raw: str) -> str:
    """Strip transaction noise (codes, numbers, extra whitespace) and
    lowercase, so 'SWIGGY*ORDER 4521 MUM' -> 'swiggy order mum'."""
    if not raw:
        return ""
    s = raw.lower()
    s = re.sub(r"[^a-z\s]", " ", s)          # drop digits/punctuation
    s = re.sub(r"\s+", " ", s).strip()
    return s


def classify(merchant_raw: str) -> tuple[str, float]:
    """Returns (category, confidence). Confidence is 1.0 for a keyword
    hit, 0.3 for the 'Other' fallback — mirrors the confidence field the
    Phase 2 embedding classifier will populate more meaningfully."""
    token = normalize_merchant(merchant_raw)
    for category, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in token:
                return category, 1.0
    return "Other", 0.3


def is_known_subscription_merchant(merchant_raw: str) -> bool:
    token = normalize_merchant(merchant_raw)
    return any(m in token for m in KNOWN_SUBSCRIPTION_MERCHANTS)
