"""
explain.py
Explains individual model predictions using SHAP. Falls back to sklearn's
permutation_importance if shap isn't installed (this sandbox has no internet
access to install it -- on your machine, `pip install shap` and this script
will automatically use the real SHAP path, no code changes needed).

Usage:
  python3 explain.py
"""

import json
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

from features import extract_features_vector, extract_features, FEATURE_NAMES

ARTIFACTS_DIR = os.path.join(os.path.dirname(__file__), "artifacts")

try:
    import shap
    HAS_SHAP = True
except ImportError:
    HAS_SHAP = False


def explain_single(model, url: str, background_X=None):
    """Return the top contributing features for a single URL's prediction.
    Uses SHAP TreeExplainer when available; otherwise a simple leave-one-out
    perturbation proxy so the API always has *some* explanation to return.
    """
    x = np.array(extract_features_vector(url)).reshape(1, -1)
    pred = int(model.predict(x)[0])
    proba = float(model.predict_proba(x)[0][1]) if hasattr(model, "predict_proba") else None

    if HAS_SHAP and hasattr(model, "feature_importances_"):
        explainer = shap.TreeExplainer(model)
        raw = explainer.shap_values(x)

        if isinstance(raw, list):
            # older shap versions: list of arrays, one per class
            vals = raw[1][0]
        else:
            arr = np.asarray(raw)
            if arr.ndim == 3:
                # newer shap versions: shape (n_samples, n_features, n_classes)
                vals = arr[0, :, 1]
            else:
                # binary-output models: shape (n_samples, n_features)
                vals = arr[0]

        vals = np.asarray(vals).flatten()
        contributions = sorted(
            zip(FEATURE_NAMES, vals), key=lambda t: abs(t[1]), reverse=True
        )[:3]
        reasons = [{"feature": f, "contribution": round(float(v), 4)} for f, v in contributions]
    else:
        # Fallback: zero out each feature (replace with background median) and
        # see which change flips/shifts the predicted probability the most.
        baseline = background_X.mean(axis=0) if background_X is not None else x[0]
        base_proba = proba if proba is not None else pred
        deltas = []
        for i, name in enumerate(FEATURE_NAMES):
            x_mod = x.copy()
            x_mod[0, i] = baseline[i]
            mod_proba = model.predict_proba(x_mod)[0][1] if hasattr(model, "predict_proba") else model.predict(x_mod)[0]
            deltas.append((name, base_proba - mod_proba))
        contributions = sorted(deltas, key=lambda t: abs(t[1]), reverse=True)[:3]
        reasons = [{"feature": f, "contribution": round(float(v), 4)} for f, v in contributions]

    return {
        "url": url,
        "verdict": "phishing" if pred == 1 else "legit",
        "confidence": round(proba, 4) if proba is not None else None,
        "top_reasons": reasons,
        "raw_features": extract_features(url),
    }


def global_importance(model, X_test, y_test):
    """Global feature importance for the report's SHAP summary plot equivalent."""
    if hasattr(model, "feature_importances_"):
        importances = model.feature_importances_
        return dict(sorted(zip(FEATURE_NAMES, importances.tolist()), key=lambda t: -t[1]))
    result = permutation_importance(model, X_test, y_test, n_repeats=10, random_state=42)
    return dict(sorted(zip(FEATURE_NAMES, result.importances_mean.tolist()), key=lambda t: -t[1]))


def main():
    model = joblib.load(os.path.join(ARTIFACTS_DIR, "model.pkl"))
    df = pd.read_csv("data/urls.csv")
    X = np.array([extract_features_vector(u) for u in df["url"]])
    y = df["label"].values

    print(f"SHAP available: {HAS_SHAP}  (install with `pip install shap` for the real TreeExplainer path)\n")

    examples = [
        df[df.label == 1]["url"].iloc[0],   # a true phishing example
        df[df.label == 0]["url"].iloc[0],   # a true legit example
    ]
    explanations = []
    for url in examples:
        exp = explain_single(model, url, background_X=X)
        explanations.append(exp)
        print(f"URL: {url}")
        print(f"  Verdict: {exp['verdict']}  Confidence: {exp['confidence']}")
        print(f"  Top reasons: {exp['top_reasons']}\n")

    global_imp = global_importance(model, X, y)
    print("Global feature importance (top 5):")
    for name, val in list(global_imp.items())[:5]:
        print(f"  {name}: {val:.4f}")

    with open(os.path.join(ARTIFACTS_DIR, "explanations.json"), "w") as f:
        json.dump({"examples": explanations, "global_importance": global_imp}, f, indent=2)
    print(f"\nSaved -> artifacts/explanations.json")


if __name__ == "__main__":
    main()