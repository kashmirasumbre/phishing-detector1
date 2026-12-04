"""
train.py
Trains and compares Random Forest, Gradient Boosting (sklearn's
GradientBoostingClassifier), and an MLP neural net on the phishing URL
dataset. Saves the best model + a metrics report + a feature-importance
plot to model/artifacts/.

Usage:
  python3 train.py --data data/urls.csv
"""

import argparse
import json
import os

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import (
    precision_score, recall_score, f1_score, accuracy_score,
    roc_auc_score, confusion_matrix, classification_report,
)
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from features import extract_features_vector, FEATURE_NAMES

ARTIFACTS_DIR = os.environ.get(
    "TRAIN_ARTIFACTS_DIR",
    os.path.join(os.path.dirname(__file__), "artifacts"),
)


def load_dataset(path):
    df = pd.read_csv(path)
    X = np.array([extract_features_vector(u) for u in df["url"]])
    y = df["label"].values
    return X, y, df["url"].values


def evaluate(name, model, X_test, y_test):
    preds = model.predict(X_test)
    probs = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else preds
    metrics = {
        "accuracy": accuracy_score(y_test, preds),
        "precision": precision_score(y_test, preds),
        "recall": recall_score(y_test, preds),
        "f1": f1_score(y_test, preds),
        "roc_auc": roc_auc_score(y_test, probs),
        "confusion_matrix": confusion_matrix(y_test, preds).tolist(),
    }
    print(f"\n=== {name} ===")
    print(classification_report(y_test, preds, target_names=["legit", "phishing"]))
    print(f"ROC-AUC: {metrics['roc_auc']:.4f}")
    return metrics


def main(data_path):
    os.makedirs(ARTIFACTS_DIR, exist_ok=True)
    print(f"Loading dataset from {data_path} ...")
    X, y, urls = load_dataset(data_path)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    print(f"Train: {len(X_train)}  Test: {len(X_test)}")

    candidates = {}

    rf = RandomForestClassifier(n_estimators=300, max_depth=None, random_state=42, n_jobs=-1)
    rf.fit(X_train, y_train)
    candidates["random_forest"] = rf

    gb = GradientBoostingClassifier(n_estimators=200, max_depth=4, random_state=42)
    gb.fit(X_train, y_train)
    candidates["gradient_boosting"] = gb

    mlp = MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=500, random_state=42)
    mlp.fit(X_train, y_train)
    candidates["neural_net"] = mlp

    all_metrics = {}
    for name, model in candidates.items():
        all_metrics[name] = evaluate(name, model, X_test, y_test)

    best_name = max(all_metrics, key=lambda k: all_metrics[k]["f1"])
    best_model = candidates[best_name]
    print(f"\nBest model by F1: {best_name}")

    joblib.dump(best_model, os.path.join(ARTIFACTS_DIR, "model.pkl"))
    joblib.dump(FEATURE_NAMES, os.path.join(ARTIFACTS_DIR, "feature_names.pkl"))

    with open(os.path.join(ARTIFACTS_DIR, "metrics.json"), "w") as f:
        json.dump({"best_model": best_name, "comparison": all_metrics}, f, indent=2)

    # feature importance plot (RF/GB expose feature_importances_; MLP does not)
    if hasattr(best_model, "feature_importances_"):
        importances = best_model.feature_importances_
        order = np.argsort(importances)[::-1]
        plt.figure(figsize=(8, 5))
        plt.barh(
            [FEATURE_NAMES[i] for i in order][::-1],
            [importances[i] for i in order][::-1],
            color="#0F6E56",
        )
        plt.xlabel("Feature importance")
        plt.title(f"Feature importance - {best_name}")
        plt.tight_layout()
        plt.savefig(os.path.join(ARTIFACTS_DIR, "feature_importance.png"), dpi=150)
        print(f"Saved feature importance plot -> artifacts/feature_importance.png")

    # confusion matrix plot for the best model
    cm = np.array(all_metrics[best_name]["confusion_matrix"])
    plt.figure(figsize=(4.5, 4))
    plt.imshow(cm, cmap="Blues")
    plt.title(f"Confusion matrix - {best_name}")
    plt.xticks([0, 1], ["legit", "phishing"])
    plt.yticks([0, 1], ["legit", "phishing"])
    for i in range(2):
        for j in range(2):
            plt.text(j, i, str(cm[i, j]), ha="center", va="center",
                      color="white" if cm[i, j] > cm.max() / 2 else "black")
    plt.ylabel("True label")
    plt.xlabel("Predicted label")
    plt.tight_layout()
    plt.savefig(os.path.join(ARTIFACTS_DIR, "confusion_matrix.png"), dpi=150)

    print(f"\nSaved model -> artifacts/model.pkl")
    print(f"Saved metrics -> artifacts/metrics.json")
    return all_metrics, best_name


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/urls.csv")
    args = parser.parse_args()
    main(args.data)