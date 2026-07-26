"""
retrain_lambda.py
Entry point for the scheduled AWS Lambda that retrains the model on fresh
threat intel data and writes a new versioned model artifact to S3.

This is the piece that turns "we deployed a model" into "we built a system
that detects and responds to concept drift" -- your Phase 5/6 research
contribution. Wire the CloudWatch drift alarm (see infra/template.yaml) to
invoke this function directly for on-demand retraining, in addition to its
weekly schedule.

Deploy note: this needs its own Lambda layer with pandas/scikit-learn/joblib
(too large for a plain zip deployment) -- see infra/README.md "Building the
retraining Lambda layer".
"""

import os
import time
import boto3
import joblib
import tempfile

from train import load_dataset, main as train_main
from features import FEATURE_NAMES

s3 = boto3.client("s3")
MODEL_BUCKET = os.environ.get("MODEL_BUCKET")


def fetch_latest_threat_intel(tmp_dir: str) -> str:
    """
    Pull the latest PhishTank / OpenPhish CSV feeds and merge with a fixed
    legitimate-URL sample (e.g. cached Tranco list) into data/urls.csv.

    Left as a clear extension point: this sandbox has no internet access to
    build/test the real HTTP calls, so this function currently raises
    NotImplementedError. On your AWS deployment (which does have internet
    access), implement this with `requests.get(...)` against:
      - https://data.phishtank.com/data/online-valid.csv  (requires free API key)
      - https://openphish.com/feed.txt
    and write the combined result to `{tmp_dir}/urls.csv` in the same
    (url,label) schema generate_dataset.py uses, so train.py needs no changes.
    """
    raise NotImplementedError(
        "Implement live threat-intel fetching here once deployed with "
        "internet access. See docstring for the exact feeds and schema."
    )


def handler(event, context):
    tmp_dir = tempfile.mkdtemp()
    try:
        data_path = fetch_latest_threat_intel(tmp_dir)
    except NotImplementedError as e:
        return {"status": "skipped", "reason": str(e)}

    metrics, best_name = train_main(data_path)
    version_tag = f"model-{int(time.time())}.pkl"

    local_path = os.path.join(os.path.dirname(__file__), "artifacts", "model.pkl")
    s3.upload_file(local_path, MODEL_BUCKET, version_tag)
    s3.upload_file(local_path, MODEL_BUCKET, "model_latest.pkl")  # what the API loads

    return {
        "status": "retrained",
        "best_model": best_name,
        "version": version_tag,
        "metrics": {k: v["f1"] for k, v in metrics.items()},
    }
