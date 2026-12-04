"""
retrain_lambda.py
Entry point for the AWS Lambda that retrains the model on fresh threat
intel data and writes a new versioned model artifact to S3. Triggered on
a weekly schedule (baseline) and on-demand when the drift-detection
CloudWatch alarm fires (see infra/template.yaml).

This uses real HTTP fetches -- OpenPhish and URLhaus both require no signup
(PhishTank closed public registration in 2020, see model/load_real_data.py
docstring for that history). Legitimate URLs come from a bundled static
snapshot (model/data/legit_domains_snapshot.csv) rather than a live Tranco
download, since Tranco's list is a large file and a curated few-hundred-
domain snapshot is enough signal for incremental retraining; refresh that
snapshot manually every so often for better coverage.

Deployed as a container image (see model/Dockerfile.lambda), the same
proven pattern used for the detection API -- avoids the numpy/scikit-learn
wheel-resolution issues the zip-based Lambda build hit earlier.
"""

import csv
import io
import os
import random
import tempfile
import time

import boto3
import requests

from train import main as train_main
from augment_credential_phishing import make_credential_phishing_url
from augment_shortener_phishing import make_shortener_phishing_url

s3 = boto3.client("s3")
MODEL_BUCKET = os.environ.get("MODEL_BUCKET")

OPENPHISH_URL = "https://openphish.com/feed.txt"
URLHAUS_URL = "https://urlhaus.abuse.ch/downloads/csv_recent/"
LEGIT_SNAPSHOT_PATH = os.path.join(os.path.dirname(__file__), "data", "legit_domains_snapshot.csv")

REALISTIC_PATHS = [
    "", "/", "/about", "/products", "/blog", "/search", "/login",
    "/account", "/docs", "/help", "/news", "/careers", "/contact",
]


def fetch_openphish():
    resp = requests.get(OPENPHISH_URL, timeout=15)
    resp.raise_for_status()
    return [line.strip() for line in resp.text.splitlines() if line.strip()]


def fetch_urlhaus():
    resp = requests.get(URLHAUS_URL, timeout=15)
    resp.raise_for_status()
    urls = []
    reader = csv.reader(io.StringIO(resp.text))
    for row in reader:
        if not row or row[0].startswith("#"):
            continue
        if len(row) >= 3:
            urls.append(row[2].strip().strip('"'))
    return urls


def load_legit_snapshot():
    domains = []
    with open(LEGIT_SNAPSHOT_PATH, newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) >= 2:
                domains.append(row[1].strip())
    urls = []
    for d in domains:
        scheme = random.choice(["https", "https", "http"])
        prefix = random.choice(["www.", "", "www.", ""])
        path = random.choice(REALISTIC_PATHS)
        urls.append(f"{scheme}://{prefix}{d}{path}")
    return urls


def fetch_latest_threat_intel(tmp_dir: str) -> str:
    """
    Pulls live OpenPhish + URLhaus feeds, combines with the bundled legit
    snapshot, and adds the same credential-phishing + shortener synthetic
    augmentation used in local development (see model/augment_*.py) so a
    retrained model doesn't regress on those categories even if a given
    week's live feed happens to be thin on them. Writes the combined,
    balanced CSV to {tmp_dir}/urls.csv in the (url,label) schema train.py
    already expects.
    """
    phishing_urls = []
    try:
        phishing_urls += fetch_openphish()
    except Exception as e:
        print(f"WARN: OpenPhish fetch failed: {e}")
    try:
        phishing_urls += fetch_urlhaus()
    except Exception as e:
        print(f"WARN: URLhaus fetch failed: {e}")

    if not phishing_urls:
        raise RuntimeError("Both threat intel feeds failed -- aborting retrain, "
                            "keeping the currently deployed model.")

    # Same augmentation as local dev: real feeds are dominated by malware/IP
    # URLs and badly underrepresent credential-phishing and shortener styles
    # (see model/augment_credential_phishing.py and augment_shorteners.py
    # docstrings for the measured numbers that motivated this).
    synthetic_credential = [make_credential_phishing_url() for _ in range(1500)]
    synthetic_shortener_phish = [make_shortener_phishing_url() for _ in range(750)]
    phishing_urls = list(set(phishing_urls + synthetic_credential + synthetic_shortener_phish))
    legit_urls = load_legit_snapshot()

    random.shuffle(phishing_urls)
    random.shuffle(legit_urls)
    n = min(len(phishing_urls), len(legit_urls))

    rows = [(u, 1) for u in phishing_urls[:n]] + [(u, 0) for u in legit_urls[:n]]
    random.shuffle(rows)

    data_path = os.path.join(tmp_dir, "urls.csv")
    with open(data_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label"])
        writer.writerows(rows)

    print(f"Built retraining dataset: {n} phishing / {n} legit -> {data_path}")
    return data_path


def handler(event, context):
    tmp_dir = tempfile.mkdtemp()
    artifacts_dir = "/tmp/artifacts"  # must match TRAIN_ARTIFACTS_DIR in infra/template.yaml exactly

    try:
        data_path = fetch_latest_threat_intel(tmp_dir)
    except RuntimeError as e:
        return {"status": "skipped", "reason": str(e)}

    metrics, best_name = train_main(data_path)
    version_tag = f"model-{int(time.time())}.pkl"

    model_path = os.path.join(artifacts_dir, "model.pkl")
    feature_names_path = os.path.join(artifacts_dir, "feature_names.pkl")

    s3.upload_file(model_path, MODEL_BUCKET, version_tag)
    s3.upload_file(model_path, MODEL_BUCKET, "model_latest.pkl")
    s3.upload_file(feature_names_path, MODEL_BUCKET, "feature_names_latest.pkl")

    print(f"Retrain complete: best_model={best_name}, uploaded as {version_tag} and model_latest.pkl")
    print("NOTE: warm Lambda containers keep the model already loaded in memory -- "
          "the live API picks up this new model on its next COLD start, not "
          "instantly. See api/main.py's S3 model-loading logic and its docstring "
          "for this trade-off.")

    return {
        "status": "retrained",
        "best_model": best_name,
        "version": version_tag,
        "metrics": {k: v["f1"] for k, v in metrics.items()},
    }

