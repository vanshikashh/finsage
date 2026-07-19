"""
Phase 1 classifier: deterministic keyword matching against normalized
merchant tokens, backed by a real, editable dataset (data/merchant_categories.json)
rather than hardcoded per-transaction logic. This is intentionally simple —
it's the placeholder the Phase 2 semantic classifier (ml/classification —
Sentence-Transformer + FAISS) replaces. But it's real: every category
shown in the UI is computed from this function against whatever the user
actually uploads.
"""

import json
import re
from pathlib import Path

_DATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "merchant_categories.json"


def _load_category_keywords() -> dict:
    try:
        raw = json.loads(_DATA_PATH.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        # Small built-in fallback so the app still runs even if the
        # dataset file goes missing — not meant to be comprehensive.
        return {
            "Food": ["swiggy", "zomato", "restaurant", "cafe"],
            "Travel": ["uber", "ola", "flight"],
            "Income": ["salary", "credited"],
        }
    return {k: v for k, v in raw.items() if not k.startswith("_")}


CATEGORY_KEYWORDS = _load_category_keywords()

# Merchants that are recognizable subscriptions regardless of category —
# used by the subscription-detection endpoint as a hint, real detection
# still runs off recurrence in the data (see routes/insights.py).
KNOWN_SUBSCRIPTION_MERCHANTS = {
    "netflix", "spotify", "hotstar", "prime video", "icloud", "youtube premium",
    "gaana", "sonyliv", "zee5", "jio", "airtel",
}

# The full set of categories a transaction can end up in — keyword-matched
# categories plus the "Other" fallback. Used to validate user-submitted
# category overrides (see routes/merchants.py) so a typo or unexpected
# value can't silently create a category the rest of the UI doesn't know
# about.
VALID_CATEGORIES = list(CATEGORY_KEYWORDS.keys()) + ["Other"]


def normalize_merchant(raw: str) -> str:
    """Strip transaction noise (codes, numbers, extra whitespace) and
    lowercase, so 'SWIGGY*ORDER 4521 MUM' -> 'swiggy order mum'.

    Apostrophes are DELETED rather than turned into spaces — this was a
    real, confirmed bug: "DOMINO'S PIZZA" normalized to "domino s pizza"
    (extra space), so the keyword "dominos" never matched it as a
    substring. It was only ever rescued by "pizza" being a separate
    keyword. Deleting the apostrophe instead gives "dominos pizza",
    which matches correctly — same fix covers "Chili's" -> "chilis",
    "McDonald's" -> "mcdonalds", etc."""
    if not raw:
        return ""
    s = raw.lower()
    s = s.replace("'", "")                    # delete apostrophes, don't split the word
    s = re.sub(r"[^a-z\s]", " ", s)            # drop remaining digits/punctuation
    s = re.sub(r"\s+", " ", s).strip()
    return s


_PAYMENT_RAIL_PREFIXES = [
    "upi payment", "upi", "neft transfer", "neft", "imps", "rtgs", "pos purchase", "pos",
    "ach debit", "ach", "ecs", "atm withdrawal", "atm", "chq", "dd", "card payment",
    "payment to", "payment via", "purchase at", "transfer to", "debit card", "credit card",
]

# Words that show up constantly in real transaction narrations but are
# never the merchant — either they're OUR OWN PII-masking placeholders
# (see maskPII() in frontend/index.html: "ACCOUNT_MASKED" etc. survive
# normalize_merchant as "account masked"), or they're UPI transaction-type
# codes that become meaningless single-letter debris once digits are
# stripped ("P2M" -> "p m"), or they're generic transfer verbs/bank noise.
# Filtered out ANYWHERE in the token, not just as a leading prefix —
# unlike a payment-rail prefix, these can appear mid-string.
_NOISE_WORDS = {
    "masked", "account", "ifsc", "email", "phone",           # our own masking placeholders
    "p", "m", "pm", "p2m", "p2a", "a2a", "b2c", "c2c",         # UPI transaction-type code debris
    "sent", "to", "via", "you", "ar", "for", "of", "the",       # generic narration filler
}


def _strip_noise_words(token: str) -> str:
    return " ".join(w for w in token.split() if w not in _NOISE_WORDS)


def _strip_payment_rail_prefix(token: str) -> str:
    """Real bank narrations very often lead with the payment MECHANISM, not
    the merchant — 'UPI PAYMENT MAKEMYTRIP', 'NEFT TRANSFER SWIGGY',
    'POS PURCHASE DOMINOS'. Without stripping this, suggest_match_phrase's
    'first two words' heuristic grabs 'upi payment' instead of the actual
    brand — and that phrase is shared by nearly every UPI transaction in
    the account, so an override meant for one merchant silently catches
    everything else paid the same way. This was a real, confirmed bug:
    moving one merchant from Other to Travel dragged in an unrelated
    pizza order because both narrations started with 'UPI PAYMENT'."""
    words = token.split()
    changed = True
    while changed and words:
        changed = False
        for prefix in _PAYMENT_RAIL_PREFIXES:
            prefix_words = prefix.split()
            if words[: len(prefix_words)] == prefix_words:
                words = words[len(prefix_words):]
                changed = True
                break
    return " ".join(words)


def _content_words(token: str) -> list[str]:
    """The words left after stripping payment-rail prefixes, our own
    PII-masking placeholders, and generic narration filler — i.e. the
    words that might actually distinguish one merchant from another."""
    stripped = _strip_payment_rail_prefix(token)
    stripped = _strip_noise_words(stripped or token)
    words = [w for w in stripped.split() if len(w) > 1]
    return words or token.split()


def merchant_similarity(token_a: str, token_b: str) -> float:
    """How likely token_a and token_b are the same merchant (e.g. two
    branches of the same chain), from 0.0 to 1.0.

    Requires the leading content word to match exactly — this is the
    real safety mechanism, not the numeric score. Validated against real
    failure cases: 'swiggy order bangalore' vs 'zomato order bangalore'
    scores 0.0 despite sharing two of three words, because a naive
    character- or word-overlap ratio alone was fooled by shared filler
    ('order', a city name) into scoring UNRELATED brands higher than
    some true same-brand pairs. Requiring brand-word agreement first
    fixes that. Everything beyond the gate (the Jaccard score of the
    remaining words) is used for ranking/display only — the actual
    safety net is that nothing above 0 is ever applied without the user
    seeing the full match list and confirming (see routes/merchants.py)."""
    words_a, words_b = _content_words(token_a), _content_words(token_b)
    if not words_a or not words_b or words_a[0] != words_b[0]:
        return 0.0
    set_a, set_b = set(words_a), set(words_b)
    return len(set_a & set_b) / len(set_a | set_b)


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
