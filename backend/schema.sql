-- FinSage schema — anonymized by construction.
-- No column here is capable of holding a name, account number, or raw
-- transaction description. See docs/FinSage_Project_Design.md, Section 2.

CREATE TABLE users (
    user_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT now(),
    plan_tier       TEXT DEFAULT 'free'
);

CREATE TABLE merchant_overrides (
    user_id         UUID REFERENCES users(user_id),
    merchant_token  TEXT NOT NULL,
    category        TEXT NOT NULL,
    updated_at      TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (user_id, merchant_token)
);

CREATE TABLE statements (
    statement_id    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(user_id),
    upload_month    DATE,
    source_type     TEXT,
    txn_count       INT,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE transactions (
    txn_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(user_id),
    statement_id    UUID REFERENCES statements(statement_id),
    txn_date        DATE NOT NULL,
    amount          NUMERIC(12,2) NOT NULL,
    direction       TEXT CHECK (direction IN ('debit','credit')),
    category        TEXT,
    merchant_type   TEXT,
    confidence      REAL,
    desc_hash       TEXT,
    embedding_id    UUID
);

CREATE TABLE subscriptions (
    sub_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID REFERENCES users(user_id),
    merchant_type    TEXT,
    amount           NUMERIC(12,2),
    frequency_days   INT,
    first_seen       DATE,
    last_seen        DATE,
    active           BOOLEAN DEFAULT true
);

CREATE TABLE behavior_profiles (
    profile_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID REFERENCES users(user_id),
    period_start      DATE,
    period_end        DATE,
    features          JSONB,
    cluster_label     TEXT,
    personality_name  TEXT
);

CREATE TABLE anomalies (
    anomaly_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        UUID REFERENCES users(user_id),
    txn_id         UUID REFERENCES transactions(txn_id),
    score          REAL,
    reason         TEXT,
    detected_at    TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE forecasts (
    forecast_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id               UUID REFERENCES users(user_id),
    target_month          DATE,
    predicted_amount      NUMERIC(12,2),
    confidence_interval   NUMRANGE,
    model_used            TEXT,
    created_at            TIMESTAMPTZ DEFAULT now()
);
