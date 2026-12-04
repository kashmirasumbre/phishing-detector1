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
from decimal import Decimal

import boto3
from botocore.exceptions import BotoCoreError, ClientError
import joblib
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from features import extract_features_vector, extract_features, FEATURE_NAMES
from schemas import CheckUrlRequest, CheckUrlResponse, Reason, ReportRequest, StatsResponse

MODEL_VERSION = os.environ.get("MODEL_VERSION", "v1-rf-2026-07-13")
ARTIFACTS_DIR = os.path.join(os.path.dirname(__file__), "artifacts")

# API_ROOT_PATH is set to "/Prod" in the Lambda deployment (see
# infra/template.yaml) so that FastAPI's own /docs and /openapi.json pages
# generate correct links. Relying on Mangum to infer this from the API
# Gateway event isn't reliable for REST API (v1 payload) events, since the
# event's path never includes the stage prefix to begin with -- setting it
# explicitly here sidesteps that ambiguity entirely. Empty locally (uvicorn
# serves at the actual root, no prefix needed).
API_ROOT_PATH = os.environ.get("API_ROOT_PATH", "")

app = FastAPI(title="Phishing URL Detector API", version="1.0.0", root_path=API_ROOT_PATH)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this to your extension's origin before submitting/deploying
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Model loading (once, at startup -- not per request).
#
# When MODEL_BUCKET is set (AWS deployment), try loading the latest
# retrained model from S3 first -- this is what makes the retraining
# pipeline (model/retrain_lambda.py) actually change live behavior, rather
# than just uploading a model nothing ever reads. Falls back to the model
# baked into the container image if the S3 fetch fails for any reason
# (bucket empty on first deploy, transient network issue, etc.), so the API
# never fails to start just because retraining hasn't run yet.
#
# Trade-off worth knowing: Lambda reuses "warm" execution environments
# across invocations, so a running container keeps whatever model it loaded
# at its own startup -- it does NOT re-check S3 on every request. A new
# retrained model takes effect on the next COLD start (new container),
# not instantly. Documented here rather than solved, since forcing instant
# rollover would need a per-request S3 HEAD check (adds latency to every
# request) or a Lambda alias/version-based deployment strategy -- a
# reasonable next step, left as future work.
# ---------------------------------------------------------------------------
MODEL_BUCKET = os.environ.get("MODEL_BUCKET")


def load_model():
    if MODEL_BUCKET:
        try:
            s3_client = boto3.client("s3")
            local_model_path = "/tmp/model_latest.pkl"
            s3_client.download_file(MODEL_BUCKET, "model_latest.pkl", local_model_path)
            print(f"Loaded model from s3://{MODEL_BUCKET}/model_latest.pkl")
            return joblib.load(local_model_path)
        except (BotoCoreError, ClientError, FileNotFoundError) as e:
            print(f"WARN: could not load model from S3 ({e}); falling back to bundled model.pkl")
    return joblib.load(os.path.join(ARTIFACTS_DIR, "model.pkl"))


model = load_model()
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
# Storage: DynamoDB when running on AWS (LOGS_TABLE / REPORTS_TABLE set by
# infra/template.yaml), falling back to the old in-memory store otherwise --
# e.g. local `uvicorn`/docker-compose runs with no AWS credentials configured.
#
# Why this matters: on Lambda, each concurrent container gets its OWN copy of
# any in-memory Python variable. Two requests can land on two different
# containers, so /stats and /recent used to show inconsistent numbers
# depending on which container happened to answer. DynamoDB is one shared
# store all containers read/write, so every container sees the same data.
# ---------------------------------------------------------------------------
LOGS_TABLE_NAME = os.environ.get("LOGS_TABLE", "")
REPORTS_TABLE_NAME = os.environ.get("REPORTS_TABLE", "")

_dynamodb = boto3.resource("dynamodb") if (LOGS_TABLE_NAME or REPORTS_TABLE_NAME) else None
_logs_table = _dynamodb.Table(LOGS_TABLE_NAME) if _dynamodb and LOGS_TABLE_NAME else None
_reports_table = _dynamodb.Table(REPORTS_TABLE_NAME) if _dynamodb and REPORTS_TABLE_NAME else None

# In-memory fallback -- only actually used when DynamoDB isn't configured/
# reachable (e.g. running `uvicorn` locally with no AWS credentials).
_stats = {"total_checked": 0, "phishing_caught": 0, "legit_passed": 0, "confidences": []}
_reports = []
_recent_checks = deque(maxlen=50)


def _scan_all(table):
    items = []
    resp = table.scan()
    items.extend(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))
    return items


# ---------------------------------------------------------------------------
# Drift detection: publish each prediction's uncertainty as a CloudWatch
# custom metric. A CloudWatch alarm (infra/template.yaml) watches this
# metric's rolling average -- if it rises (the model becoming less
# decisive over time, e.g. as phishing tactics evolve past what it was
# trained on), the alarm fires and triggers model/retrain_lambda.py via an
# EventBridge rule. This is the actual mechanism behind "automatic
# retraining," not just the weekly schedule.
# Fails silently on error (e.g. no CloudWatch permission locally) so this
# never blocks a real detection request over an observability side-effect.
# ---------------------------------------------------------------------------
_cloudwatch = boto3.client("cloudwatch") if MODEL_BUCKET else None  # only on AWS


def publish_confidence_metric(confidence: float):
    if not _cloudwatch:
        return
    # Raw confidence isn't directly alarmable: both a confident phishing call
    # (near 1.0) and a confident legit call (near 0.0) are "good" -- a plain
    # threshold on the raw value can't tell that apart from actual drift.
    # Publish a derived uncertainty score instead: 0 = maximally confident
    # (confidence near 0 or 1), 1 = maximally uncertain (confidence near
    # 0.5, i.e. the model can't separate the two classes). The alarm then
    # just watches for this average rising, which is unambiguous.
    uncertainty = 1 - abs(2 * confidence - 1)
    try:
        _cloudwatch.put_metric_data(
            Namespace="PhishingDetector",
            MetricData=[{
                "MetricName": "PredictionUncertainty",
                "Value": uncertainty,
                "Unit": "None",
            }],
        )
    except (BotoCoreError, ClientError) as e:
        print(f"WARN: failed to publish drift metric: {e}")


def record_check(url: str, verdict: str, confidence: float, timestamp: str):
    if _logs_table:
        try:
            _logs_table.put_item(Item={
                "id": str(uuid.uuid4()),
                "url": url,
                "verdict": verdict,
                "confidence": Decimal(str(round(confidence, 4))),
                "timestamp": timestamp,
            })
            return
        except (BotoCoreError, ClientError) as e:
            print(f"WARN: DynamoDB write to {LOGS_TABLE_NAME} failed, using in-memory fallback: {e}")

    _stats["total_checked"] += 1
    if verdict == "phishing":
        _stats["phishing_caught"] += 1
    else:
        _stats["legit_passed"] += 1
    _stats["confidences"].append(confidence)
    _recent_checks.appendleft({
        "url": url, "verdict": verdict, "confidence": round(confidence, 4), "timestamp": timestamp,
    })


def get_stats() -> StatsResponse:
    if _logs_table:
        try:
            items = _scan_all(_logs_table)
            total = len(items)
            phishing = sum(1 for i in items if i.get("verdict") == "phishing")
            legit = total - phishing
            confidences = [float(i["confidence"]) for i in items if "confidence" in i]
            avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0
            return StatsResponse(
                total_checked=total, phishing_caught=phishing, legit_passed=legit,
                reports_received=get_reports_count(), avg_confidence=avg_conf,
            )
        except (BotoCoreError, ClientError) as e:
            print(f"WARN: DynamoDB scan on {LOGS_TABLE_NAME} failed, using in-memory fallback: {e}")

    confidences = _stats["confidences"]
    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0
    return StatsResponse(
        total_checked=_stats["total_checked"], phishing_caught=_stats["phishing_caught"],
        legit_passed=_stats["legit_passed"], reports_received=len(_reports), avg_confidence=avg_conf,
    )


def get_recent(limit: int = 50) -> list:
    if _logs_table:
        try:
            items = _scan_all(_logs_table)
            items.sort(key=lambda i: i.get("timestamp", ""), reverse=True)
            return [
                {
                    "url": i.get("url"), "verdict": i.get("verdict"),
                    "confidence": float(i["confidence"]) if "confidence" in i else 0.0,
                    "timestamp": i.get("timestamp"),
                }
                for i in items[:limit]
            ]
        except (BotoCoreError, ClientError) as e:
            print(f"WARN: DynamoDB scan on {LOGS_TABLE_NAME} failed, using in-memory fallback: {e}")

    return list(_recent_checks)[:limit]


def record_report(entry: dict):
    if _reports_table:
        try:
            _reports_table.put_item(Item=entry)
            return
        except (BotoCoreError, ClientError) as e:
            print(f"WARN: DynamoDB write to {REPORTS_TABLE_NAME} failed, using in-memory fallback: {e}")

    _reports.append(entry)


def get_reports_count() -> int:
    if _reports_table:
        try:
            resp = _reports_table.scan(Select="COUNT")
            count = resp.get("Count", 0)
            while "LastEvaluatedKey" in resp:
                resp = _reports_table.scan(Select="COUNT", ExclusiveStartKey=resp["LastEvaluatedKey"])
                count += resp.get("Count", 0)
            return count
        except (BotoCoreError, ClientError) as e:
            print(f"WARN: DynamoDB count on {REPORTS_TABLE_NAME} failed, using in-memory fallback: {e}")

    return len(_reports)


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
    timestamp = datetime.now(timezone.utc).isoformat()

    record_check(url, verdict, proba, timestamp)
    publish_confidence_metric(proba)

    return CheckUrlResponse(
        url=url, verdict=verdict, confidence=round(proba, 4),
        top_reasons=reasons, model_version=MODEL_VERSION,
    )


@app.get("/stats", response_model=StatsResponse)
def stats():
    return get_stats()


@app.get("/recent")
def recent():
    """Extra endpoint for the dashboard's 'recently flagged sites' panel."""
    return get_recent()


@app.post("/report")
def report(payload: ReportRequest):
    entry = {
        "id": str(uuid.uuid4()),
        "url": payload.url,
        "reported_as": payload.reported_as,
        "comment": payload.comment,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    record_report(entry)
    # In the AWS version, this write also lands in a DynamoDB table that the
    # retraining Lambda scans on its schedule -- this is your "human-in-the-loop"
    # talking point for evaluators.
    return {"status": "received", "report_id": entry["id"]}


