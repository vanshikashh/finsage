# FinSage

An AI-powered financial intelligence platform. See `docs/FinSage_Project_Design.md`
for the full design and `docs/PHASES.md` for the build order we're following.

## Structure

```
finsage/
├── frontend/            retro-OS styled static frontend (white/blue/black/green)
│   ├── index.html         upload a statement
│   ├── dashboard.html      category breakdown + food merchant drill-down
│   ├── wrapped.html        monthly wrapped — swipeable story cards
│   ├── insights.html       AI discoveries: personality, subscriptions,
│   │                       forecast, anomalies, RAG assistant chat
│   ├── summary.html        month-wise summary + 6-month trend
│   ├── styles.css          shared design tokens + components
│   └── shared.js           clock + ticker helpers
│   (older explorations kept as .bak files in this folder for reference)
├── backend/             FastAPI service (PII-blind by construction)
│   ├── app/main.py
│   ├── schema.sql
│   └── requirements.txt
├── ml/                    one folder per model component
│   ├── classification/
│   ├── clustering/
│   ├── subscriptions/
│   ├── forecasting/
│   ├── anomaly/
│   └── rag/
└── docs/
    ├── FinSage_Project_Design.md
    └── PHASES.md
```

## Getting started

Frontend: open `frontend/index.html` directly in a browser — no build step yet.

Backend:
```
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Where we are

Check `docs/PHASES.md` — work through it top to bottom, one box at a time.
