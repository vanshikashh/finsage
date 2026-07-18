# FinSage — Build Phases

We work through this top to bottom. Each phase has a clear "done" bar —
don't move to the next phase until the current one's bar is met. Tick
boxes as we go; this file is the source of truth for where we are.

---

## Phase 1 — Foundation
**Goal:** a working end-to-end loop, even if the "AI" in it is a keyword lookup.

- [ ] CSV/XLSX upload + parsing (skip PDF for now — hardest format, do it later)
- [ ] Client-side regex PII masking (Web Worker: account numbers, IFSC, card numbers, phone, email)
- [ ] FastAPI backend skeleton wired to Postgres (`schema.sql` already scaffolded)
- [ ] Rule-based/keyword category classification (just a dict lookup — real ML comes in Phase 2)
- [ ] Frontend can upload a file and see raw categorized transactions listed

**Done when:** you can upload a CSV, watch it get masked in the browser, and see categorized transactions rendered in the ledger UI.

---

## Phase 2 — Real ML
**Goal:** replace the placeholder classifier with the real pipeline; add personality.

- [ ] Sentence-Transformer + FAISS classification (`ml/classification`)
- [ ] Feature engineering pipeline (Section 6 features)
- [ ] K-Means/GMM persona clustering against a synthetic population dataset (`ml/clustering`)
- [ ] Subscription detection (`ml/subscriptions`)
- [ ] Personality card on the frontend shows a real computed persona, not a placeholder

**Done when:** the personality card and category percentages are driven by real model output, not hardcoded values.

---

## Phase 3 — Forecasting & Anomalies
**Goal:** the platform starts saying things about the future and about outliers.

- [ ] Prophet-based forecasting (`ml/forecasting`)
- [ ] Isolation Forest anomaly detection (`ml/anomaly`)
- [ ] Lifestyle inflation detection (trend slope on category totals)
- [ ] Forecast + anomaly cards on frontend wired to real endpoints

**Done when:** `/insights/forecast` and `/insights/anomalies` return real model output for at least one full test dataset.

---

## Phase 4 — Product polish
**Goal:** this stops looking like a scaffold and starts looking like a product.

- [ ] Monthly Wrapped swipeable view
- [ ] Financial Universe visualization (Three.js) — optional, cut if time-constrained
- [ ] Timeline view
- [ ] PDF statement parsing support
- [ ] Empty states, loading states, error states — the unglamorous 20% that makes it feel real

**Done when:** someone unfamiliar with the project can upload a statement and navigate the whole experience without you narrating it.

---

## Phase 5 — AI Assistant
**Goal:** natural-language Q&A over a user's own transaction history.

- [ ] ChromaDB + embedding retrieval (`ml/rag`)
- [ ] Structured pre-aggregation layer (so the LLM isn't doing arithmetic over raw snippets)
- [ ] Chat UI on the frontend
- [ ] Answers cite which transactions/months they're based on

**Done when:** "why was February expensive?" gets a specific, correct, cited answer.

---

## Phase 6 — Hardening & ship
**Goal:** deployable, defensible, demo-ready.

- [ ] Client-side NER upgrade for unstructured PII (transformers.js) — stretch
- [ ] Basic load testing / error handling pass
- [ ] Docker Compose for local dev (frontend + backend + Postgres)
- [ ] Deploy (Vercel for frontend, Railway/AWS for backend)
- [ ] README with architecture diagram + demo video/GIF
- [ ] Resume bullets finalized against what was *actually shipped*, not what was planned

**Done when:** a stranger can clone the repo, follow the README, and run it.

---

## Ground rule

If a phase is tempting to skip ahead on — don't. The honest scoping note in
the design doc stands: a smaller number of components built rigorously
beats all six built shallowly. When in doubt, finish the current phase's
bar before opening the next one.
