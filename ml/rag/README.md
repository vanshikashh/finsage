<<<<<<< HEAD
# RAG assistant — IMPLEMENTED

Live at `POST /assistant/ask`. Implementation lives in `backend/app/services/`:

- `query_parser.py` — deterministic NL -> structured intent (date range, category, query type)
- `aggregation.py` — real SQL/Python arithmetic over the user's transactions from that intent
- `llm.py` — turns the already-correct facts into a readable answer

The hybrid design from Section 3.7: the LLM never sees raw transactions
and never does arithmetic. It only explains numbers that were already
computed correctly, which is what makes "why was February expensive"
answerable accurately instead of the LLM guessing at a sum.

One deliberate scope-narrowing from the original spec: this is
structured pre-aggregation + LLM reasoning, without a separate vector
retrieval step. Every query type the parser recognizes (total spend,
category/merchant breakdowns, month comparisons, subscriptions,
anomalies, forecast) is answerable by filtering and aggregating the
transaction table directly — there's no case yet where semantic
similarity search over transaction embeddings would find something
structured filtering can't. If a query type comes up that genuinely
needs semantic retrieval (e.g. "the weird one-off purchase I made
around when I was stressed about rent"), that's the actual trigger to
add a vector store — not before there's a real query that needs it.

Works without any API key configured (deterministic template fallback
in `llm.py`) — set `ANTHROPIC_API_KEY` in the backend's environment for
LLM-generated prose instead of the template.
=======
# RAG assistant

Embedding retrieval + structured pre-aggregation + LLM reasoning for
natural-language financial questions. See Section 3.7.

Phase: 5
>>>>>>> d48cc5a63c447820e469ac70b1a9fb6e7c1f8895
