# FinSage — Behavioral Intelligence Architecture
### From transaction categorization to learned financial behavior

---

## 0. Reframing the problem

The shift you're describing is real and it's the right one: a category label ("Food: ₹5,000") is a *fact*. A behavioral insight ("your spending rhythm became less predictable this month") is an *inference* — it requires a model that has learned what "predictable" looks like for this person, and noticed a deviation. That's the difference between a lookup table and a representation.

Concretely, this means the center of gravity of the system moves from:

```
merchant string → category label → sum by category
```

to:

```
transaction sequence → learned embedding (per transaction, per user, per window)
                     → behavioral feature space
                     → models operating on that space (cluster, forecast, detect drift)
                     → explanation layer (translates model output to language)
```

Categories don't disappear — they become one *input signal* the embedding model consumes, not the *output* the user sees. This document designs that pipeline end to end: what's learned, how it's learned, what data it needs, and where the honest limits are.

**One thing to flag up front, as your ML-researcher-in-the-room:** several of the features on your list (stress spending, life events, financial personality) don't have ground-truth labels in the real world — nobody has a dataset of transactions labeled "this user was stressed." This doesn't mean they're not buildable; it means they have to be built as *unsupervised structure* (clusters, embeddings, anomalies) that gets a human-readable *interpretation* layered on top, rather than as supervised classifiers predicting a label that doesn't exist. I've flagged this distinction throughout, because it's the difference between a defensible research architecture and something that collapses under the first "how did you validate that?" question in an interview.

---

## 1. Data & Privacy Pipeline

```
PDF / XLSX / CSV / UPI export
        │
        ▼
Client-side parsing (browser) — pdf.js / SheetJS / PapaParse
        │
        ▼
PII detection + masking (regex layer + lightweight client-side NER)
        │
        ▼
Merchant string normalization (strip transaction codes, standardize casing,
        collapse "SWIGGY*ORDER4521" → "swiggy")
        │
        ▼
Anonymized transaction record leaves the browser:
{ txn_id (local uuid), amount, timestamp, merchant_token, mcc_hint, direction }
        │
        ▼
Backend: transaction embedding model → feature extraction → behavior models
```

Nothing here changes from the earlier privacy design — it's still the right architecture, and it matters more now, not less, because the models downstream are more powerful and touch more of the sequence.

---

## 2. The core primitive: Transaction & User Embeddings

This is the piece that makes everything else possible, and it's the piece most finance apps skip. Two embedding levels:

### 2.1 Transaction-level embeddings

Each transaction becomes a vector, not a category label. Inputs to the encoder:

- Merchant token (learned embedding, like a word — merchants that co-occur in similar contexts end up nearby, the way word2vec puts "king" near "queen")
- Amount (log-transformed, bucketed or passed continuously)
- Timing features (hour, day-of-week, day-of-month, cyclical encoding via sin/cos)
- MCC (merchant category code, if available) or a coarse category *as a feature*, not the output
- Recency/gap since previous transaction

**Architecture:** a small Transformer encoder (or even a TabTransformer, which is purpose-built for mixed categorical/continuous tabular features) that takes a transaction's raw fields and produces a dense vector. This is the same shape of problem as learning item embeddings in recommendation systems — you're not far from a "merchant2vec."

**Training objective (self-supervised, no labels needed):**
- Masked transaction modeling — mask a transaction in a sequence, predict its embedding from context (BERT-style), or
- Next-transaction prediction — given a user's transaction history, predict the next transaction's merchant/amount/timing (autoregressive, similar to sequential recommendation models like SASRec/BERT4Rec adapted to spending sequences)

Either objective forces the model to learn *what typically follows what* for a given spending style — which is exactly the substrate behavioral insights need.

### 2.2 User-level embeddings — "Financial DNA"

A sequence encoder (Transformer or GRU/LSTM) consumes a user's ordered transaction embeddings over a rolling window (e.g. last 90 days) and outputs a single fixed-dimensional vector: the **spending fingerprint** for that window.

**Training objective:** contrastive learning. Two windows from the *same* user should be pulled together in embedding space; windows from *different* users should be pushed apart (this is the same idea as SimCLR/contrastive representation learning, applied to behavior sequences instead of images). This directly gives you:
- **Financial DNA** = a point in this learned space, unique to a user's behavior pattern, not hand-engineered.
- **User similarity search** = nearest-neighbor lookup in this space (this is literally why you'd want a vector index like FAISS in production, not just for the RAG assistant).
- **Financial personality clusters** = run HDBSCAN or GMM over the population of these vectors; clusters that emerge are *discovered*, not authored — you don't write "The Experience Explorer," the model finds a cluster and you name it after inspecting what's actually in it.

This is the single highest-leverage piece of the whole system to get right, because nearly every "wow" feature on your list — drift, personality, similarity, trajectory — is a downstream read of this embedding space, not a separate model.

---

## 3. Behavioral signal catalogue — model per feature

| Feature | What's actually learned | Method | Honesty check |
|---|---|---|---|
| **Spending personality** | Cluster assignment in the Financial DNA space | HDBSCAN / GMM over user embeddings, cluster inspected + named post hoc | Legitimate unsupervised discovery — the cluster is real, the name is a human label on top of it |
| **Behavior drift** | Distance between this window's embedding and the user's own prior windows | Cosine/Euclidean distance over rolling embedding trajectory; flag when distance exceeds the user's own historical variance | Strong — this is comparing a user to themselves, no population needed |
| **Lifestyle transition / life event** | A changepoint in the embedding trajectory | Bayesian Online Changepoint Detection or PELT on the embedding trajectory (or on a compact feature series derived from it) | Detects *that* something changed and roughly *when* — cannot know *what* (job change vs. breakup vs. moving cities) without the user telling you. Present as "a shift was detected around [date]," not a diagnosis. |
| **Impulse buying tendency** | A learned feature: burstiness of small unplanned-looking purchases clustered in short time windows, weighted by merchant novelty | Statistical: inter-transaction time distribution + novelty score (is this a new merchant for this user?) fed into a simple learned classifier (logistic regression / gradient boosted trees) on engineered features, or directly read off the embedding via a linear probe | This is a defensible proxy, not ground truth — there's no "impulse" label in a bank statement. Frame the metric honestly as "spontaneity score," not a diagnosis of psychology. |
| **Subscription dependency** | Ratio of recurring-committed spend to total spend, trended over time | Periodicity detection (as before) + ratio tracked over time | Solid, deterministic, no over-claiming needed |
| **Weekend behaviour** | A feature dimension already implicit in the transaction timing encoding | Read directly off engineered features / attention weights in the sequence model | Straightforward |
| **Stress spending** | *Not directly inferable without a stress label* | Best approximation: correlate spikes in late-night, high-frequency, low-planned-purchase-share behavior with the user's own behavior drift score. Present as "spending pattern associated with reduced routine" rather than claiming to detect stress. | This is the one to be most careful about overclaiming — be explicit in the product copy that this is a behavioral pattern match, not an emotional diagnosis |
| **Travel behaviour** | A learned sub-cluster of transaction sequences with location/MCC signatures distinct from routine spend | Sequence segmentation — detect contiguous stretches where the transaction embedding sequence deviates from the user's "home" cluster | Reasonably strong if you have MCC/location signal; weaker with UPI-only data |
| **Routine changes / temporal routines** | Entropy of the user's spending-time distribution over a rolling window | Shannon entropy over (hour × day-of-week) transaction histogram, trended | Simple, real, explainable |
| **Financial discipline / decision consistency** | Variance of the user's own embedding trajectory over time (low variance = consistent) | Rolling variance of embedding vectors | Directly derived from the same trajectory used for drift |
| **Spending diversity** | Entropy of the merchant/category distribution | Shannon entropy over merchant token frequency | Simple, real |
| **Merchant loyalty** | Repeat-visit concentration + graph centrality | Build a user↔merchant bipartite graph, or merchant↔merchant co-occurrence graph; loyalty = share of spend concentrated in top-k repeat merchants; can be enriched with graph embeddings (node2vec) for "merchants like this one" | Real graph structure, genuinely learned |
| **Cash flow stability** | Forecast uncertainty / volatility of predicted vs. actual monthly spend | Temporal Fusion Transformer (or Prophet as a lighter-weight fallback) producing both a point forecast and a quantile range; stability = inverse of interval width relative to mean | Directly tied to a real forecasting model, not a vibe |
| **Future behaviour prediction** | Next-window embedding forecast | Feed the embedding trajectory into a sequence forecasting head (small Transformer decoder or LSTM) trained to predict the next window's embedding, not just next month's total ₹ | This is the more "research-flavored" version of forecasting — predicting a *behavior state*, not just a number |
| **Financial health scoring** | A composite, interpretable score | A shallow model (logistic regression or a small gradient-boosted tree) over the *engineered* behavioral features above (stability, discipline, diversity, drift magnitude), trained with weak/proxy supervision if any signal exists (e.g. overdraft flags, missed subscription payments), otherwise built as a transparent weighted composite with documented weights | Be upfront that without a real outcome label, this is a well-reasoned composite metric, not a validated predictive score — still useful, just don't claim predictive accuracy you haven't measured |

---

## 4. Merchant Relationship Graph (the GNN piece)

This is genuinely one of the more novel and defensible "wow" features on your list, and it's underused in consumer fintech.

**Graph construction:** nodes are merchants (or merchant categories where volume is too sparse for individual merchants); edges connect merchants that co-occur in the same user's transaction history within a time window, weighted by frequency and recency.

**What it enables:**
- **Merchant loyalty**, computed properly — not just "you shop here a lot" but "you shop here more than the graph would predict given what else you buy."
- **Preference drift** — track how a user's position in the merchant graph (via graph embedding, e.g. node2vec or a lightweight GraphSAGE) moves over time.
- **"Merchants like this" discovery** — genuinely useful for the recommendation angle ("users with a similar merchant graph position also frequent X") without needing GPT to invent it.

**Scale honesty:** a GNN needs a reasonably large, connected graph to learn anything beyond what co-occurrence statistics already tell you. For a single-user demo this will look like classical graph statistics (degree, clustering coefficient) more than a trained GNN — which is fine to say explicitly. The GNN framing becomes real once you're pretraining on a population-scale synthetic or public dataset (see Section 6) and then reading off a user's position in that pretrained graph. Don't claim a trained GNN if what's running is degree-weighted co-occurrence — say "graph-based merchant relationships, with a GNN embedding layer as the natural extension once there's population-scale data to train it on."

---

## 5. Explainability layer (where the LLM actually belongs)

This is the important boundary your brief is drawing, and it's the right one: **the LLM's job is translation, not inference.**

```
Structured model output                         LLM's only job
─────────────────────────                       ──────────────
drift_score: 0.34 (↑ from 0.12)          →       "Your spending rhythm became
top_contributing_features:                        less predictable this month —
  [novelty_score: +0.18,                          largely driven by trying 37%
   time_entropy: +0.09]                           more new merchants than usual."
new_merchant_ratio: 0.37 (↑ from 0.27)
```

Concretely: every model that produces a score also produces an attribution (SHAP values for the tree-based models, attention weights for the Transformer-based ones). The LLM prompt is constructed from *only* those structured numbers and their attributions — never raw transaction text, never asked to "look at the data and tell me what's interesting." This is the same discipline as the RAG assistant's pre-aggregation requirement from before, just applied system-wide: **the LLM sees numbers with labels, and writes sentences. It never sees a transaction list and infers a pattern itself.** That's what keeps this from becoming the GPT-wrapper you explicitly don't want, and it's also just better engineering — the insight is reproducible and auditable independent of the LLM.

---

## 6. Data & pretraining strategy (the hard part, said honestly)

Deep representation learning needs volume. A single user's 6-24 months of statements is nowhere near enough to train a Transformer encoder from scratch. The realistic path:

1. **Pretrain the transaction/user embedding models on population-scale data** — a combination of:
   - Public transaction category datasets (Kaggle's various "bank transaction classification" sets)
   - Synthetic transaction generators (you write a generator that simulates thousands of synthetic users with realistic merchant sequences, amount distributions, and injected behavioral "personas" and "drift events" — this also gives you *ground truth* for validating drift/changepoint detection, which real data never will)
   - Open banking / Plaid-style public sandbox datasets where available
2. **Fine-tune or personalize lightly per real user** — freeze most of the pretrained encoder, fit a small adapter or just compute the embedding directly (no per-user training needed if the encoder generalizes) — this is standard transfer learning, and it's the honest way to say "trained on real financial data" without needing millions of real users of your own.
3. **Use the synthetic data's injected ground truth to validate the unsupervised methods** — since you control the synthetic generator, you can inject a known changepoint (simulate a "user moved cities" event) and check whether your changepoint detector actually finds it. This is how you get a real evaluation metric for methods that have no natural label in production — genuinely important for defensibility.

This reframes the earlier "dataset ideas" section in a more rigorous way: the synthetic generator isn't a shortcut, it's your *only* source of ground truth for the unsupervised/self-supervised components, and should be treated as a first-class piece of engineering, not a stub.

---

## 7. System Architecture (updated)

```
┌───────────────────────────────────────────────────────────────┐
│                        BROWSER (Client)                        │
│  Parse → PII mask → merchant normalize → anonymized txns       │
└──────────────────────────────┬──────────────────────────────────┘
                                ▼
┌───────────────────────────────────────────────────────────────┐
│                     INGESTION (FastAPI)                        │
│  Validate anonymized payload → write to transactions store     │
└──────────────────────────────┬──────────────────────────────────┘
                                ▼
┌───────────────────────────────────────────────────────────────┐
│                  REPRESENTATION LAYER                          │
│  Transaction encoder (pretrained, frozen or lightly fine-tuned)│
│  → per-transaction embeddings                                  │
│  Sequence encoder → per-window user embedding ("Financial DNA")│
│  Stored in a vector index (FAISS / pgvector) keyed by           │
│  (user_id, window_start, window_end)                            │
└──────────────────────────────┬──────────────────────────────────┘
                                ▼
┌───────────────────────────────────────────────────────────────┐
│                 BEHAVIORAL MODEL LAYER                         │
│  ├─ Clustering (HDBSCAN/GMM) → personality                     │
│  ├─ Trajectory distance → drift, discipline, consistency       │
│  ├─ Changepoint detection → life-event / lifestyle transition  │
│  ├─ Merchant graph + embeddings → loyalty, preference drift    │
│  ├─ TFT/Prophet → cash flow forecast + stability                │
│  ├─ Isolation Forest on residuals → anomaly detection           │
│  └─ Engineered-feature classifiers → impulse score, novelty     │
└──────────────────────────────┬──────────────────────────────────┘
                                ▼
┌───────────────────────────────────────────────────────────────┐
│                  EXPLAINABILITY LAYER                           │
│  SHAP / attention attribution → structured, numeric explanation │
│  LLM translates structured explanation → natural language       │
│  (never sees raw transactions, never infers the pattern itself) │
└──────────────────────────────┬──────────────────────────────────┘
                                ▼
                    Wrapped / Dashboard / Assistant UI
```

**Continual learning loop:** each new statement upload triggers (a) a new window embedding, (b) a trajectory distance check against the user's own history, and (c) if drift exceeds threshold, a flag for the clustering/personality assignment to be recomputed rather than assumed static. The population-level models (transaction encoder, merchant graph) retrain on a slower cadence (e.g. monthly, batch) as new synthetic/aggregate data accumulates — this is the standard "fast path personalizes per user, slow path retrains the shared model" pattern used in real recommendation systems, and it's worth naming explicitly as such in interviews.

---

## 8. Database additions

On top of the earlier anonymized schema, add:

```sql
-- One row per user per rolling window
CREATE TABLE behavior_embeddings (
    embedding_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID REFERENCES users(user_id),
    window_start     DATE,
    window_end       DATE,
    vector           VECTOR(128),      -- pgvector; dim is a design choice
    cluster_label    TEXT,
    drift_score      REAL,
    created_at       TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE changepoints (
    changepoint_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID REFERENCES users(user_id),
    detected_at      DATE,
    confidence       REAL,
    magnitude        REAL,
    method           TEXT              -- 'pelt' | 'bocpd'
);

CREATE TABLE merchant_graph_edges (
    edge_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    merchant_a       TEXT,
    merchant_b       TEXT,
    weight           REAL,
    updated_at       TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE behavior_scores (
    score_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID REFERENCES users(user_id),
    period           DATE,
    novelty_score    REAL,             -- new-merchant ratio
    spontaneity_score REAL,            -- proxy "impulse" metric — name it honestly
    consistency_score REAL,
    diversity_score  REAL,
    stability_score  REAL,             -- from forecast interval width
    health_score     REAL,             -- composite, documented weights
    explanation_json JSONB             -- structured attributions feeding the LLM layer
);
```

---

## 9. Monthly Wrapped, reframed

The insights you listed as targets are exactly what this architecture is built to produce — worth restating them mapped to their source model, since that mapping *is* the pitch:

| Insight | Source |
|---|---|
| "Your spending rhythm became less predictable this month" | Drift score (trajectory distance) up vs. prior windows |
| "You explored 37% more new merchants" | Novelty score (new-merchant ratio), directly measured |
| "Your purchases became more convenience-oriented" | Shift in transaction-embedding cluster composition (e.g. more mass in a "quick/convenience" sub-cluster within the merchant graph) |
| "You relied less on subscriptions" | Subscription-dependency ratio, trended |
| "You shifted from planned to spontaneous spending" | Spontaneity score trend + planned/unplanned classifier output |
| "You've become financially more consistent than last month" | Consistency score (inverse trajectory variance), trended |

Every one of these is a *sentence generated from a number*, which is exactly the constraint your brief sets. None of them require the LLM to look at a transaction list and guess.

---

## 10. Honest scoping for a real build

This is a legitimately ambitious, research-shaped system, and it's worth being direct about sequencing so it doesn't collapse under its own scope:

**Tier 1 — buildable now, defensible immediately:**
Transaction embeddings (TabTransformer or even a simpler learned merchant-embedding layer), engineered behavioral features (novelty, diversity, entropy, subscription ratio — all computable without deep pretraining), drift via embedding trajectory distance, Isolation Forest anomalies, Prophet forecasting. This alone is already well beyond a categorization app.

**Tier 2 — needs the synthetic population dataset to be real, not just a toy:**
Contrastive user-embedding training (needs many users to contrast against), HDBSCAN personality clustering (needs a population to cluster), merchant graph with actual GNN embeddings (needs graph scale).

**Tier 3 — genuinely research-grade, good as a "future work" / thesis-adjacent extension:**
Temporal Fusion Transformer for behavior-state forecasting (not just ₹ forecasting), changepoint detection validated against injected synthetic ground truth, continual learning loop with scheduled population-model retraining.

Building Tier 1 well, Tier 2 on synthetic data with honest labeling of what's synthetic vs. real, and describing Tier 3 as designed-but-not-fully-realized is a *stronger* portfolio story than claiming all three are equally "done" — an interviewer who asks "how many real users trained your contrastive embedding model" deserves, and will respect, an honest answer more than a deflection.

---

## 11. Resume bullet points (updated for this framing)

- Designed a behavioral representation-learning pipeline that encodes raw financial transactions into learned embeddings via a Transformer-based sequence encoder, trained with a self-supervised contrastive objective to produce a per-user "financial fingerprint" without hand-authored categories or rules.
- Built an unsupervised behavior-drift detection system comparing a user's rolling embedding trajectory against their own history, using changepoint detection (PELT/BOCPD) validated against ground-truth events injected into a synthetic transaction generator.
- Constructed a merchant relationship graph from transaction co-occurrence and applied graph embedding techniques (node2vec) to model merchant loyalty and preference drift independent of manual category taxonomies.
- Designed an explainability-first architecture where all natural-language output is generated by an LLM strictly from structured, attributed model outputs (SHAP/attention weights) — never from raw transaction data — ensuring every user-facing insight is reproducible and auditable independent of the language model.
- Built a synthetic financial-behavior data generator with injected ground-truth life events and drift patterns, used to pretrain population-scale representation models and to validate unsupervised detection methods that have no natural label in production data.

---

## A direct note on tension with what's already built

The dashboard/wrapped/insights pages already built for FinSage lead with categories (Food, Shopping, Housing) as the primary user-facing frame. That's not wrong — categories are still a legitimate, useful *display* layer, and most real users will still want to see "how much did I spend on food" answered plainly. What this document changes is what sits *underneath* and what gets promoted as the flagship insight: categories become one input feature among many to the embedding model, and the wrapped/insights surfaces should lead with the behavioral discoveries (drift, novelty, spontaneity, personality) with category breakdowns available as supporting detail, not the headline. If you want, I can revise the wrapped and insights pages next so the flagship cards are drift/novelty/personality-first, with the category ledger demoted to the dashboard's "detail" view rather than removed — that keeps the UI we built while making it honest about which layer is actually doing the "wow."
