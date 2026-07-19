"""
FinSage backend entrypoint.

This backend is intentionally PII-blind: no route, model, or table here
should ever be able to hold a raw name, account number, or transaction ID.
Anonymization happens client-side before any request reaches this API.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import engine, Base
from app.models.transaction import Statement, Transaction, MerchantOverride  # noqa: F401 — registers models
from app.models.user import User  # noqa: F401 — registers model
from app.routes import statements, insights, merchants, auth, assistant

app = FastAPI(
    title="FinSage API",
    description="Anonymized transaction intelligence — classification, "
                "behavioral clustering, forecasting, anomaly detection, RAG.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok", "service": "finsage-backend"}


app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(statements.router, prefix="/statements", tags=["statements"])
app.include_router(insights.router, prefix="/insights", tags=["insights"])
app.include_router(merchants.router, prefix="/merchants", tags=["merchants"])
app.include_router(assistant.router, prefix="/assistant", tags=["assistant"])
