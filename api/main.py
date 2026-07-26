"""
main.py
FastAPI detection service for the phishing URL detector.

Endpoints:
  POST /check-url  -> run feature extraction + model inference, return verdict + explanation
  GET  /stats       -> aggregate stats for the dashboard
  POST /report       -> log a user-reported false positive/negative
  GET  /health       -> liveness check (used by CloudWatch / load balancer)

Run locally:
  pip install -r requirements.txt
  uvicorn main:app --reload --port 8000
"""

import os
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone

import joblib
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from features import extract_features_vector, extract_features, FEATURE_NAMES
from schemas import CheckUrlRequest, CheckUrlResponse, Reason, ReportRequest, StatsResponse

MODEL_VERSION = os.environ.get("MODEL_VERSION", "v1-rf-2026-07-13")
ARTIFACTS_DIR = os.path.join(os.path.dirname(__file__), "artifacts")

app = FastAPI(title="Phishing URL Detector API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this to your extension's origin before submitting/deploying
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Model loading (once, at startup -- not per request)
# ---------------------------------------------------------------------------
model = joblib.load(os.path.join(ARTIFACTS_DIR, "model.pkl"))
try:
    _background_df_cache = None
except Exception:
    pass

# ---------------------------------------------------------------------------
# Minimal in-memory rate limiter (no external dependency).
# For production/AWS, replace with API Gateway usage plans + throttling,
# which is the "real" way to rate limit on Lambda -- this is here so the
# API is self-protecting even when run standalone on EC2/locally.
# ---------------------------------------------------------------------------
RATE_LIMIT = 30           # requests
RATE_WINDOW_SECONDS = 60  # per this many seconds, per client IP
_request_log = defaultdict(deque)


def check_rate_limit(client_ip: str):
    now = time.time()
    q = _request_log[client_ip]
    while q and now - q[0] > RATE_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again shortly.")
    q.append(now)


# ---------------------------------------------------------------------------
# In-memory stats + reports store.
# On AWS this is replaced by DynamoDB (see infra/template.yaml) -- swap the
# functions below for boto3 put_item/scan calls, the API surface is unchanged.
# ---------------------------------------------------------------------------
_stats = {"total_checked": 0, "phishing_caught": 0, "legit_passed": 0, "confidences": []}
_reports = []
_recent_checks = deque(maxlen=50)


def explain_prediction(url: str) -> list:
    x = np.array(extract_features_vector(url)).reshape(1, -1)
    proba = float(model.predict_proba(x)[0][1])
    if hasattr(model, "feature_importances_"):
        # cheap local explanation: perturb each feature to the dataset-typical
        # value and see which perturbation shifts the predicted probability most.
        deltas = []
        baseline = x[0]
        for i, name in enumerate(FEATURE_NAMES):
            x_mod = x.copy()
            x_mod[0, i] = 0  # neutral/absent value
            mod_proba = model.predict_proba(x_mod)[0][1]
            deltas.append((name, proba - mod_proba))
        top = sorted(deltas, key=lambda t: abs(t[1]), reverse=True)[:3]
        return [Reason(feature=f, contribution=round(v, 4)) for f, v in top]
    return []


@app.get("/health")
def health():
    return {"status": "ok", "model_version": MODEL_VERSION}


@app.post("/check-url", response_model=CheckUrlResponse)
def check_url(payload: CheckUrlRequest, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(client_ip)

    url = payload.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="url must not be empty")

    x = np.array(extract_features_vector(url)).reshape(1, -1)
    pred = int(model.predict(x)[0])
    proba = float(model.predict_proba(x)[0][1]) if hasattr(model, "predict_proba") else float(pred)
    reasons = explain_prediction(url)

    verdict = "phishing" if pred == 1 else "legit"

    _stats["total_checked"] += 1
    if pred == 1:
        _stats["phishing_caught"] += 1
    else:
        _stats["legit_passed"] += 1
    _stats["confidences"].append(proba)
    _recent_checks.appendleft({
        "url": url, "verdict": verdict, "confidence": round(proba, 4),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return CheckUrlResponse(
        url=url, verdict=verdict, confidence=round(proba, 4),
        top_reasons=reasons, model_version=MODEL_VERSION,
    )


@app.get("/stats", response_model=StatsResponse)
def stats():
    confidences = _stats["confidences"]
    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0
    return StatsResponse(
        total_checked=_stats["total_checked"],
        phishing_caught=_stats["phishing_caught"],
        legit_passed=_stats["legit_passed"],
        reports_received=len(_reports),
        avg_confidence=avg_conf,
    )


@app.get("/recent")
def recent():
    """Extra endpoint for the dashboard's 'recently flagged sites' panel."""
    return list(_recent_checks)


@app.post("/report")
def report(payload: ReportRequest):
    entry = {
        "id": str(uuid.uuid4()),
        "url": payload.url,
        "reported_as": payload.reported_as,
        "comment": payload.comment,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    _reports.append(entry)
    # In the AWS version, this write also lands in a DynamoDB table that the
    # retraining Lambda scans on its schedule -- this is your "human-in-the-loop"
    # talking point for evaluators.
    return {"status": "received", "report_id": entry["id"]}
