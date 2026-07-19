# FinSage — AI-Powered Financial Intelligence Platform
### Full Project Design Document

---

## 0. Framing

FinSage is not an expense tracker. It's a **privacy-first, ML-driven personal finance narrative engine** — it takes raw, unstructured bank statements and turns them into a semantic, personalized story about someone's financial life. The three things that make it a legitimate portfolio-grade AI project rather than a CRUD app:

1. Real ML models doing real inference (embeddings, clustering, forecasting, anomaly detection) — not a single LLM call wrapping a prompt.
2. Genuine privacy engineering (client-side PII stripping before any network call) — a hard, unusual constraint that shapes the whole architecture.
3. A product layer (Wrapped-style UX, financial personality, "universe" visualization) that shows product thinking, not just modeling.

---

## 1. System Architecture

### 1.1 High-level data flow

```
┌─────────────────────────────────────────────────────────────────┐
│                          BROWSER (Client)                        │
│                                                                    │
│  Upload PDF/XLSX/CSV                                              │
│        │                                                          │
│        ▼                                                          │
│  Web Worker: Parse (pdf.js / SheetJS / PapaParse)                │
│        │                                                          │
│        ▼                                                          │
│  Web Worker: PII Detection & Masking                             │
│   (regex rules + lightweight NER model, e.g. compromise.js /     │
│    a distilled transformer via ONNX Runtime Web / transformers.js)│
│        │                                                          │
│        ▼                                                          │
│  Local feature extraction (merchant string → normalized token)   │
│        │                                                          │
│        ▼                                                          │
│  Anonymized transaction payload:                                 │
│   { txn_id (local uuid), amount, date, merchant_type,            │
│     raw_desc_hash, category_hint }                                │
└─────────────────────────────┬─────────────────────────────────────┘
                               │ HTTPS (TLS) — anonymized only
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                        BACKEND (FastAPI)                          │
│                                                                    │
│  API Gateway / Auth (JWT, session tied to pseudonymous user_id)  │
│        │                                                          │
│        ▼                                                          │
│  Ingestion Service → writes to PostgreSQL (anonymized schema)    │
│        │                                                          │
│        ▼                                                          │
│  ML Orchestration Layer                                           │
│   ├─ Classification Service   (Sentence-Transformers + FAISS)    │
│   ├─ Behavioral Analysis      (feature engineering + clustering) │
│   ├─ Subscription Detector    (periodicity/frequency analysis)   │
│   ├─ Forecasting Service      (Prophet / LSTM)                   │
│   ├─ Anomaly Detection        (Isolation Forest / Autoencoder)   │
│   └─ RAG Assistant            (ChromaDB + LangChain + LLM API)   │
│        │                                                          │
│        ▼                                                          │
│  Insights Store (PostgreSQL + pgvector or ChromaDB for embeddings)│
│        │                                                          │
│        ▼                                                          │
│  Response API → JSON insights, no raw PII ever touches this layer │
└─────────────────────────────┬─────────────────────────────────────┘
                               │
                               ▼
                    Frontend renders Wrapped / Universe / Timeline UI
```

### 1.2 Key architectural principle: **the backend is PII-blind by construction**

The backend's database schema should physically have no columns capable of holding a name, account number, or raw transaction description. This isn't a policy — it's enforced by the schema itself. If someone dumps the production DB, there's nothing sensitive in it. That's a strong story to tell in interviews: "privacy by construction, not by convention."

### 1.3 Local anonymization approach

Two layers, in order:

1. **Deterministic regex/rule layer** (fast, catches structured PII): account numbers, IFSC codes, card numbers, phone numbers, emails, PAN-like patterns.
2. **Lightweight NER layer** (catches names, addresses in free text): run a small NER model client-side via `transformers.js` (ONNX-quantized DistilBERT NER, a few MB) or a rules-based library like `compromise.js` for a lighter MVP. Microsoft Presidio is Python-based and server-side — great for a *demo* of the concept, but for true client-side privacy you want a WASM/ONNX model in the browser. Worth mentioning both: Presidio for a "privacy engine you understand deeply," transformers.js for "privacy engine that actually runs client-side."

Realistic MVP scope: rules-based masking (covers 90% of the structured PII in Indian bank statements — account numbers, IFSC, card numbers) + a merchant-name normalizer that strips the account holder's own name (which typically appears in headers, not per-transaction). Client-side NER is a great "advanced feature," not a Week 1 requirement.

---

## 2. Database Schema (PostgreSQL)

Everything keyed off a pseudonymous `user_id` — never a real identity.

```sql
-- Users (pseudonymous; auth email can live in a SEPARATE, isolated auth service/table
-- that nothing else joins against, to keep the analytics DB PII-free)
CREATE TABLE users (
    user_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at      TIMESTAMPTZ DEFAULT now(),
    plan_tier       TEXT DEFAULT 'free'
);

-- Statements (metadata only — no file content retained after processing)
CREATE TABLE statements (
    statement_id    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(user_id),
    upload_month    DATE,
    source_type     TEXT,          -- 'pdf' | 'xlsx' | 'csv'
    txn_count       INT,
    created_at      TIMESTAMPTZ DEFAULT now()
);

-- Transactions (anonymized only)
CREATE TABLE transactions (
    txn_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(user_id),
    statement_id    UUID REFERENCES statements(statement_id),
    txn_date        DATE NOT NULL,
    amount           NUMERIC(12,2) NOT NULL,
    direction        TEXT CHECK (direction IN ('debit','credit')),
    category         TEXT,          -- predicted category
    merchant_type    TEXT,          -- normalized token, e.g. 'food_delivery'
    confidence       REAL,          -- classifier confidence
    desc_hash        TEXT,          -- SHA256 of original description, for dedup/recurrence
                                     -- detection WITHOUT storing raw text
    embedding_id      UUID          -- FK to vector store record, if using pgvector
);

-- Recurring / subscription detections
CREATE TABLE subscriptions (
    sub_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID REFERENCES users(user_id),
    merchant_type    TEXT,
    amount           NUMERIC(12,2),
    frequency_days   INT,
    first_seen        DATE,
    last_seen         DATE,
    active            BOOLEAN DEFAULT true
);

-- Behavioral profile snapshots (one per month, or rolling)
CREATE TABLE behavior_profiles (
    profile_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID REFERENCES users(user_id),
    period_start      DATE,
    period_end        DATE,
    features          JSONB,        -- {food_pct, weekend_ratio, avg_txn_size, ...}
    cluster_label     TEXT,         -- e.g. 'experience_explorer'
    personality_name  TEXT
);

-- Anomalies
CREATE TABLE anomalies (
    anomaly_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID REFERENCES users(user_id),
    txn_id            UUID REFERENCES transactions(txn_id),
    score              REAL,
    reason              TEXT,
    detected_at         TIMESTAMPTZ DEFAULT now()
);

-- Forecasts
CREATE TABLE forecasts (
    forecast_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id            UUID REFERENCES users(user_id),
    target_month        DATE,
    predicted_amount     NUMERIC(12,2),
    confidence_interval   NUMRANGE,
    model_used            TEXT,
    created_at             TIMESTAMPTZ DEFAULT now()
);
```

If you want to keep vectors in Postgres directly, add the `pgvector` extension and a `vector(384)` column (384 = typical MiniLM embedding dim) on `transactions` or a dedicated `transaction_embeddings` table. Otherwise, ChromaDB as a separate store is simpler to stand up for an MVP.

---

## 3. ML Pipeline Design

### 3.1 Semantic Transaction Classification

```
Merchant string (post-anonymization, e.g. "AMAZON PAY INDIA")
        │
        ▼
Text normalization (lowercase, strip trailing codes/numbers)
        │
        ▼
Sentence-Transformer encode  (all-MiniLM-L6-v2 — 384-dim, fast, CPU-friendly)
        │
        ▼
Cosine similarity search against a labeled reference set of
merchant embeddings (FAISS index, ~500-2000 known merchant strings
mapped to categories)
        │
        ▼
Top-k match → category + confidence score
        │
        ▼
If confidence < threshold (e.g. 0.75): fall back to a small
fine-tuned classifier (logistic regression / lightGBM on the
embedding) trained on a labeled transaction dataset
```

Why this two-stage design is defensible in an interview: pure similarity search handles the long tail of merchant name variants cheaply (no retraining needed to add a new merchant — just add its embedding to the index). The fallback classifier handles ambiguous cases the reference set doesn't cover well. This is a realistic, production-shaped pattern (retrieval + classifier), not a toy.

### 3.2 Financial Behavior Analysis (Clustering)

```
Per-user monthly transaction set
        │
        ▼
Feature engineering (see Section 6)
        │
        ▼
Standardize features (StandardScaler)
        │
        ▼
Dimensionality check: with ~10-15 features, PCA is optional but
useful for visualization (2D projection for the "universe" view)
        │
        ▼
Clustering: K-Means (k chosen via silhouette score / elbow method)
   — Gaussian Mixture Models as a soft-clustering alternative if you
     want probabilistic "you're 70% Explorer, 30% Saver" outputs
        │
        ▼
Cluster → hand-authored persona name + description mapping
   ("The Experience Explorer", "The Steady Planner", "The Weekend
    Spender", "The Subscription Collector", etc.)
```

Practical note: with a single user's data you don't have enough transactions to cluster meaningfully *within* their own history alone. Two valid approaches: (a) cluster across a synthetic/aggregated population dataset to build stable persona centroids, then classify each new user against those fixed centroids (this is really nearest-centroid classification, and it's the more honest architecture); or (b) cluster a single user's *months* against each other to detect within-user behavior shifts. Do both — (a) gives the "personality" feature, (b) powers lifestyle-inflation detection.

### 3.3 Subscription Detection

```
Group transactions by (merchant_type, amount ± small tolerance)
        │
        ▼
Compute inter-transaction day gaps
        │
        ▼
Check gap regularity (std deviation of gaps low, mean gap ≈ 28-31
days for monthly, ≈ 6-8 for weekly, ≈ 365 for annual)
        │
        ▼
Flag as recurring if ≥3 occurrences with consistent gap and amount
        │
        ▼
Output: merchant, amount, frequency, annualized cost
```

This is closer to signal processing than deep ML, and that's fine — pick the right tool for the job. If you want to justify "time-series pattern detection" more literally, you can frame amount-over-time per merchant as a short time series and run autocorrelation to detect periodicity — more rigorous, and a nice line for a resume bullet.

### 3.4 Expense Forecasting

Prophet is the pragmatic choice: handles small datasets (a handful of months) well, gives confidence intervals out of the box, handles seasonality/trend decomposition, and doesn't need much tuning — appropriate given a typical user will have 6-24 months of statements, not years. LSTM is worth mentioning as a "future work" item (needs much more data to beat Prophet at this scale) rather than the MVP model — using LSTM on 6 data points would be indefensible if asked about it directly, and an interviewer likely will ask.

```
Monthly aggregated spend per category (time series)
        │
        ▼
Prophet model per category (trend + weekly/monthly seasonality)
        │
        ▼
Forecast next month + confidence interval
        │
        ▼
Aggregate category forecasts → total forecast
```

### 3.5 Anomaly Detection

```
Per-category transaction amounts (rolling window, e.g. last 90 days)
        │
        ▼
Isolation Forest (unsupervised, handles skewed amount distributions
well, no labels needed) — fit per user per category
        │
        ▼
New transaction → anomaly score
        │
        ▼
If score exceeds threshold: generate a human-readable explanation
by comparing to category mean/median ("23x your average shopping
transaction")
```

Isolation Forest over Autoencoder/One-class SVM for the MVP: it's simpler to explain, doesn't need a training loop, and works fine on small per-user datasets. Autoencoders are worth a mention in "future work" for a population-level anomaly model.

### 3.6 Lifestyle Inflation Detection

```
Category-wise monthly totals over the full statement history
        │
        ▼
Linear regression / simple trend slope per category
        │
        ▼
Flag categories with significant positive slope beyond a
threshold, normalized against income (if income can be inferred
from credit transactions) to distinguish "you got a raise and
spend proportionally more" from "lifestyle creep"
        │
        ▼
Natural language generation of the finding
```

### 3.7 RAG Financial Search Assistant

```
User question ("How much did I spend on food during exams?")
        │
        ▼
Query embedding (same Sentence-Transformer model)
        │
        ▼
Retrieve relevant transaction embeddings + metadata from
ChromaDB/FAISS (filtered by category/date if the query implies it —
use a lightweight query-parsing step to extract date ranges)
        │
        ▼
Construct context (aggregated, anonymized transaction summaries —
never raw PII, since none exists in the backend anyway)
        │
        ▼
LLM (via API) reasons over the retrieved context and answers
        │
        ▼
Response, cited against the specific transactions used
```

For "why was February expensive" style questions, a pure vector-similarity retrieval isn't enough — you need a structured pre-aggregation step (e.g., compute Feb vs. average month stats, feed *that* summary to the LLM) rather than relying on the LLM to do arithmetic over retrieved snippets. This hybrid retrieval+aggregation pattern is worth explicitly designing and explicitly mentioning as a design decision — it's the difference between "RAG toy" and "RAG that actually gets financial questions right."

---

## 4. Dataset Ideas

Real bank statements aren't available for training (privacy + you probably don't have thousands of them), so:

1. **Synthetic transaction generator**: write a script that generates realistic Indian bank-statement-style transaction strings across categories, with realistic merchant name variants, amount distributions per category, and temporal patterns (rent on the 1st, subscriptions on fixed dates, food spending skewed to weekends). This becomes your training/eval set for classification and your population dataset for clustering.
2. **Public Kaggle datasets** for cross-validation of general patterns: "Credit Card Transactions," "Personal Finance," "Bank Marketing" datasets — useful for stress-testing models on non-Indian-merchant data too, to show generalization.
3. **Your own (anonymized) statements**: if comfortable, use your own real statement as a genuine end-to-end validation case — a strong personal narrative for a demo ("I ran my own six months of statements through it and here's what it found").
4. **Merchant reference list**: hand-curate or scrape a public list of common merchant name strings per category (Swiggy, Zomato, Uber, Ola, Amazon, Flipkart, Myntra, Netflix, Spotify, Airtel, Jio, etc.) — this becomes the FAISS reference index for classification.

---

## 5. Model Selection Reasoning (summary table)

| Task | Model | Why |
|---|---|---|
| Classification | MiniLM embeddings + FAISS + fallback classifier | CPU-cheap, no retraining to add merchants, good long-tail handling |
| Persona clustering | K-Means / GMM on engineered features | Interpretable, works with small n, easy to visualize |
| Subscription detection | Rule-based periodicity + autocorrelation | Deterministic, explainable, doesn't need training data |
| Forecasting | Prophet | Works with short series, gives uncertainty intervals, minimal tuning |
| Anomaly detection | Isolation Forest | Unsupervised, robust to skew, no labels needed, fast on small data |
| RAG assistant | Sentence-Transformer retrieval + LLM + pre-aggregation | LLMs are bad at arithmetic over raw context; pre-aggregate first |

The throughline for any interview: every model choice is justified by the *data regime* (small, per-user, unlabeled) rather than picking the fanciest model available. That's a stronger signal than using LSTMs/autoencoders everywhere.

---

## 6. Feature Engineering Approach

Per-user, per-period (weekly/monthly) features to compute:

**Spending composition**
- category_pct (per category, % of total spend)
- essential_vs_discretionary_ratio (rent/utilities/groceries vs. entertainment/shopping/dining out)
- merchant_diversity (unique merchants / total transactions — a "explorer vs. habitual" signal)

**Timing behavior**
- weekend_spending_ratio
- time_of_month_distribution (early/mid/late month spending skew — useful for detecting cash-flow stress near month-end)
- day_of_week_entropy

**Magnitude behavior**
- avg_transaction_size, median_transaction_size
- transaction_size_volatility (std/mean — "coefficient of variation")
- large_transaction_frequency (transactions > 2x category median)

**Recurring behavior**
- recurring_payment_count
- recurring_spend_pct (subscriptions / total spend)

**Trend behavior**
- month_over_month_growth per category
- income_expense_ratio (if credits can be classified as income)
- savings_rate_estimate

These features feed both the clustering model (persona) and directly power dashboard cards ("your essential-to-discretionary ratio is 68:32, healthier than last month's 60:40").

---

## 7. API Design (FastAPI)

```
POST   /auth/session                 → issue pseudonymous session/JWT
POST   /statements/upload            → accepts ANONYMIZED transaction batch
GET    /statements/{id}/status       → processing status

GET    /transactions                 → list (filterable by date/category)
GET    /transactions/{id}

GET    /insights/monthly-wrapped?month=2026-02
GET    /insights/personality
GET    /insights/subscriptions
GET    /insights/forecast?month=2026-05
GET    /insights/anomalies
GET    /insights/lifestyle-inflation

POST   /assistant/ask                → { question: string } → RAG answer

GET    /universe                     → planet-sized category breakdown
GET    /timeline?month=2026-01       → life-event timeline data
```

Design notes:
- `/statements/upload` only ever accepts the anonymized payload shape — validate this strictly server-side (reject any field that looks like it could carry PII, as a defense-in-depth check even though the client shouldn't send it).
- All GET insight endpoints are cheap reads from precomputed tables (`behavior_profiles`, `forecasts`, etc.) — heavy ML runs async on upload via a background worker (Celery/RQ or FastAPI `BackgroundTasks` for MVP scale), not synchronously in the request path.
- `/assistant/ask` is the one endpoint doing real-time inference (embedding + LLM call) — worth rate-limiting.

---

## 8. Frontend Page Structure (Next.js)

```
/                      → Landing page (privacy-first pitch, demo video)
/upload                → Drag-and-drop statement upload, client-side
                          processing progress (Web Worker status)
/dashboard              → "Your Money Story" — main hub
/dashboard/wrapped       → Monthly Wrapped experience (swipeable cards,
                            Framer Motion transitions)
/dashboard/universe      → Three.js planet visualization
/dashboard/timeline      → Life-event timeline view
/dashboard/personality    → Financial personality deep-dive
/dashboard/subscriptions  → Subscription list + "yearly cost" callout
/dashboard/forecast        → Expense forecast chart + confidence band
/dashboard/anomalies        → Anomaly feed
/assistant                    → Chat interface (RAG Q&A)
/settings/privacy              → Explain exactly what is/isn't sent to
                                  the server — a real trust-building page,
                                  not boilerplate
```

---

## 9. UI/UX Ideas

- **Monthly Wrapped**: full-screen swipeable card sequence (like Spotify Wrapped/Instagram Stories), each card auto-advances, one big stat per card, bold color-blocked backgrounds per category, shareable as an image export.
- **Financial Universe**: Three.js scene, categories as orbiting planets sized by spend, color-coded, clicking a planet zooms in and shows its "moons" (subquerying merchants within that category). Subtle ambient animation (slow rotation) to keep it feeling alive rather than static.
- **Timeline**: vertical scrolling life-timeline, transactions grouped into "moments" (e.g., "Exam week — food delivery spiked") rather than a flat list, small icon + one-line narrative per moment.
- **Personality reveal**: an onboarding-style reveal animation the first time a persona is computed (progress bar → reveal card), similar to a personality-quiz result screen.
- **Color language**: warm, editorial palette rather than default fintech blue/green — this is one of the areas the frontend-design skill's guidance on avoiding "templated defaults" matters a lot; pick a distinctive type pairing and an unusual accent color rather than the generic SaaS blue.
- **Micro-copy tone**: conversational, a little playful, never judgmental about spending ("You explored a lot this month 🌍" rather than "Overspending detected").

---

## 10. MVP Roadmap

**Phase 1 — Foundation (weeks 1-2)**
- CSV/XLSX upload + parsing (start here, PDF parsing is harder — add it in Phase 2)
- Client-side regex PII masking (Web Worker)
- Basic FastAPI backend + Postgres schema
- Rule-based / keyword category classification (get *something* working end-to-end before adding embeddings)

**Phase 2 — Real ML (weeks 3-4)**
- Swap keyword classification for Sentence-Transformer + FAISS classification
- Feature engineering pipeline
- K-Means persona clustering (using a synthetic population dataset)
- Subscription detection

**Phase 3 — Forecasting & Anomalies (weeks 5-6)**
- Prophet-based forecasting
- Isolation Forest anomaly detection
- Lifestyle inflation detection

**Phase 4 — Product polish (weeks 7-8)**
- Monthly Wrapped UI
- Financial Universe (Three.js)
- Timeline view
- PDF statement parsing support

**Phase 5 — AI Assistant (weeks 9-10)**
- ChromaDB + RAG pipeline
- Pre-aggregation layer for numeric-reasoning questions
- Chat UI

**Phase 6 — Hardening (weeks 11-12)**
- Client-side NER upgrade (transformers.js) for unstructured PII
- Load testing, error states, empty states
- Deployment (Docker, Vercel + Railway/AWS)
- Write-up / demo video / README with architecture diagrams

This is realistically a full-semester project for one person; if time is tighter, Phases 1-3 plus a slimmed Phase 4 (skip Three.js, do the Wrapped cards only) is a very respectable scoped-down MVP that still has genuine ML depth.

---

## 11. Advanced Features (post-MVP / stretch goals)

- Differential privacy noise added to aggregate statistics before any cross-user benchmarking feature ("you spend less on food than 60% of similar users") — lets you say "differential privacy" honestly rather than as a buzzword.
- Federated-learning-style model updates (client contributes gradient updates from local data, never raw data) as a genuinely advanced privacy story — heavy scope, but a great "future work" slide.
- Bank-statement OCR for scanned/image PDFs (Tesseract or a vision-language model) for statements that aren't text-extractable.
- Multi-account aggregation (multiple bank statements merged into one financial picture) with account-level anonymized identifiers.
- Goal-based planning ("save ₹50,000 by December") with the forecasting model projecting feasibility.
- Voice-based assistant mode.
- Exportable "Financial Story" as a shareable image/video (like Spotify Wrapped's share cards) — strong virality/demo feature.

---

## 12. Resume Bullet Points

- Designed and built a privacy-first financial intelligence platform performing all PII detection and anonymization client-side in the browser before any data reached the backend, ensuring the server-side database structurally could not store sensitive financial identifiers.
- Developed a semantic transaction classification pipeline using Sentence-Transformer embeddings and FAISS similarity search to categorize unstructured bank transactions across 12+ spending categories with a fallback classifier for low-confidence cases.
- Engineered 15+ behavioral features (spending composition, timing, volatility, recurrence) from raw transaction data and applied K-Means/GMM clustering to generate interpretable "financial personality" profiles.
- Built a subscription-detection system using periodicity and frequency analysis to automatically surface recurring payments and their annualized cost.
- Implemented time-series expense forecasting with Prophet, producing next-month spend predictions with confidence intervals.
- Built an unsupervised anomaly detection system (Isolation Forest) to flag unusual transactions and generate human-readable explanations comparing them against a user's category-level spending baseline.
- Designed a hybrid RAG pipeline (vector retrieval + structured pre-aggregation + LLM reasoning) to answer natural-language financial questions accurately, avoiding LLM arithmetic errors over raw retrieved context.
- Built a full-stack application (Next.js/React frontend, FastAPI backend, PostgreSQL) with an interactive Three.js data visualization ("Financial Universe") and a Spotify-Wrapped-style monthly summary experience.

---

## Honest scoping note

The single biggest risk to this project is trying to build all twelve ML components at production quality simultaneously. The strongest version of this project for a portfolio is: **fewer models, done rigorously, with a genuinely well-engineered privacy layer and a polished UI** — that combination (privacy engineering + 2-3 well-justified ML components + excellent UX) reads as more senior than eight mediocre models bolted together. If you want, I can help you scope down to a two-week "core loop" spec next, or start scaffolding the actual repo (folder structure, starter FastAPI app, the client-side masking Web Worker) — happy to go either direction.
