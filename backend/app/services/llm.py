"""
Takes the question + the ALREADY-CORRECT facts from aggregation.py and
produces a natural-language answer. The LLM (when configured) never sees
raw transactions and is never asked to add anything up — its only job is
turning numbers that are already right into a sentence that reads
naturally, optionally citing which figures it used.

Requires ANTHROPIC_API_KEY to actually call the API. Without one, this
falls back to a deterministic template — every query type still gets a
correct, useful answer, just less conversational. That fallback isn't a
placeholder: it's the honest thing to do when there's no key configured,
rather than the assistant silently failing or the endpoint refusing to
work at all.
"""

import os

ANTHROPIC_MODEL = os.environ.get("FINSAGE_ANTHROPIC_MODEL", "claude-sonnet-5")


def _template_answer(question: str, facts: dict) -> str:
    """Deterministic natural-language generation from facts — no LLM
    call, so it's instant, free, and can never hallucinate a number,
    at the cost of reading a bit more like a report than a conversation."""
    if not facts.get("has_data"):
        return "There's no spending data yet — upload a statement first and I can answer questions about it."

    qtype = facts.get("query_type")

    if qtype == "subscriptions":
        subs = facts.get("subscriptions", [])
        if not subs:
            return "No recurring payments detected yet — this needs at least two occurrences of the same merchant/amount to show up, so it'll fill in as you upload more statements."
        lines = [f"Found {len(subs)} recurring payment(s), roughly ₹{facts.get('estimated_annual_cost', 0):,.0f}/year total:"]
        for s in subs[:6]:
            lines.append(f"  • {s['merchant']} — ₹{s['amount']:,.0f} × {s['occurrences']} seen")
        return "\n".join(lines)

    if qtype == "anomalies":
        anoms = facts.get("anomalies", [])
        if not anoms:
            return "Nothing flagged as unusual — everything's within normal range for its category."
        lines = [f"Found {len(anoms)} unusual transaction(s):"]
        for a in anoms[:6]:
            lines.append(f"  • {a['merchant']} — ₹{a['amount']:,.0f} in {a['category']} ({a['multiplier']}× the usual ₹{a['category_median']:,.0f})")
        return "\n".join(lines)

    if qtype == "forecast":
        if not facts.get("available"):
            return facts.get("reason", "Not enough history yet for a forecast.")
        return f"Based on the last {len(facts['based_on_months'])} month(s), expect around ₹{facts['predicted_next_month']:,.0f} next month (trend: {facts['trend']})."

    period = facts["period"]
    total = facts["total_spent"]
    cat_filter = facts.get("category_filter")

    if "compare" in facts:
        c = facts["compare"]
        if c["average_other_month_total"] is None:
            return f"{c['month']} totalled ₹{c['month_total']:,.0f}, but there's no other month yet to compare it against."
        direction = "more" if c["difference"] > 0 else "less"
        lines = [f"{c['month']} totalled ₹{c['month_total']:,.0f} — ₹{abs(c['difference']):,.0f} {direction} than a typical month (₹{c['average_other_month_total']:,.0f})."]
        if c["biggest_category_increases"]:
            lines.append("Biggest contributors:")
            for d in c["biggest_category_increases"][:3]:
                lines.append(f"  • {d['category']}: ₹{d['this_month']:,.0f} vs ₹{d['typical_month']:,.0f} usual (+₹{d['delta']:,.0f})")
        return "\n".join(lines)

    if facts["transaction_count"] == 0:
        scope = f"on {cat_filter} " if cat_filter else ""
        return f"No spending {scope}found for {period}."

    scope = f" on {cat_filter}" if cat_filter else ""
    lines = [f"You spent ₹{total:,.0f}{scope} over {period}, across {facts['transaction_count']} transaction(s)."]
    if not cat_filter and facts["by_category"]:
        lines.append("By category: " + ", ".join(f"{c['category']} ₹{c['amount']:,.0f}" for c in facts["by_category"][:5]))
    elif facts["top_merchants"]:
        lines.append("Top merchants: " + ", ".join(f"{m['merchant']} (₹{m['amount']:,.0f})" for m in facts["top_merchants"][:3]))
    return "\n".join(lines)


def generate_answer(question: str, facts: dict) -> tuple[str, bool]:
    """Returns (answer_text, used_llm). Tries the Anthropic API if a key
    is configured; falls back to the template on any failure (missing
    key, network error, rate limit) so the assistant never just breaks."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return _template_answer(question, facts), False

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
        system_prompt = (
            "You are a financial assistant answering a question about the user's own spending. "
            "You are given ALREADY-CORRECT computed facts as JSON — never recompute, re-sum, or "
            "second-guess any number in it; only explain what's there in plain, concise language. "
            "If the facts show no data for what was asked, say so plainly rather than guessing. "
            "Use ₹ for amounts. Keep the answer to 2-4 sentences unless the facts contain a list "
            "worth enumerating (e.g. category breakdown, comparison contributors)."
        )
        response = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=400,
            system=system_prompt,
            messages=[{
                "role": "user",
                "content": f"Question: {question}\n\nComputed facts (JSON):\n{facts}",
            }],
        )
        text = "".join(block.text for block in response.content if getattr(block, "type", None) == "text").strip()
        return (text or _template_answer(question, facts)), bool(text)
    except Exception:
        # Any failure (bad key, network, rate limit, SDK not installed)
        # falls back to the always-correct template rather than a 500.
        return _template_answer(question, facts), False
