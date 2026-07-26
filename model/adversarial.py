"""
adversarial.py
Generates adversarial variants of known phishing URLs (homoglyphs, typosquats,
extra subdomains, shorteners) and measures how much the trained model's
performance degrades on them versus clean phishing URLs. This is the
headline "research" result -- it turns a class demo into a measured claim.

Usage:
  python3 adversarial.py
"""

import json
import os
import random

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from features import extract_features_vector

random.seed(7)
ARTIFACTS_DIR = os.path.join(os.path.dirname(__file__), "artifacts")

HOMOGLYPH_MAP = {"a": "4", "e": "3", "i": "1", "o": "0", "s": "5", "l": "1"}


def homoglyph(url: str) -> str:
    chars = list(url)
    idxs = [i for i, c in enumerate(chars) if c.lower() in HOMOGLYPH_MAP]
    if not idxs:
        return url
    for i in random.sample(idxs, k=max(1, len(idxs) // 4)):
        c = chars[i].lower()
        chars[i] = HOMOGLYPH_MAP.get(c, chars[i])
    return "".join(chars)


def typosquat(url: str) -> str:
    # drop, duplicate, or swap one character in the hostname region
    if len(url) < 12:
        return url
    i = random.randint(8, min(len(url) - 4, 40))
    op = random.choice(["drop", "dup", "swap"])
    if op == "drop":
        return url[:i] + url[i + 1:]
    if op == "dup":
        return url[:i] + url[i] + url[i:]
    j = min(i + 1, len(url) - 1)
    lst = list(url)
    lst[i], lst[j] = lst[j], lst[i]
    return "".join(lst)


def extra_subdomains(url: str) -> str:
    filler = random.choice(["secure", "auth", "id", "mysite", "account"])
    return url.replace("://", f"://{filler}.", 1)


def wrap_shortener(url: str) -> str:
    # simulates the *effect* of a shortener: replaces the visible host with
    # a known shortener domain, which is what the model actually sees.
    return random.choice(["https://bit.ly/x7Ka2", "https://tinyurl.com/y8f2z"])


ATTACKS = {
    "homoglyph": homoglyph,
    "typosquat": typosquat,
    "extra_subdomains": extra_subdomains,
    "shortener_wrap": wrap_shortener,
}


def load_phishing_urls(data_path, n=800):
    df = pd.read_csv(data_path)
    phishing = df[df["label"] == 1]["url"].tolist()
    random.shuffle(phishing)
    return phishing[:n]


def run(data_path="data/urls.csv"):
    model = joblib.load(os.path.join(ARTIFACTS_DIR, "model.pkl"))
    clean_urls = load_phishing_urls(data_path)

    clean_X = np.array([extract_features_vector(u) for u in clean_urls])
    clean_y = np.ones(len(clean_urls))
    clean_preds = model.predict(clean_X)
    clean_acc = accuracy_score(clean_y, clean_preds)
    clean_f1 = f1_score(clean_y, clean_preds)

    results = {
        "clean": {"accuracy": clean_acc, "f1": clean_f1, "n": len(clean_urls)}
    }

    print(f"Clean phishing URLs      -> accuracy: {clean_acc:.4f}  f1: {clean_f1:.4f}  "
          f"(caught {int(clean_preds.sum())}/{len(clean_urls)})")

    for attack_name, attack_fn in ATTACKS.items():
        adv_urls = [attack_fn(u) for u in clean_urls]
        adv_X = np.array([extract_features_vector(u) for u in adv_urls])
        adv_preds = model.predict(adv_X)
        adv_acc = accuracy_score(clean_y, adv_preds)
        adv_f1 = f1_score(clean_y, adv_preds)
        drop = clean_acc - adv_acc
        results[attack_name] = {
            "accuracy": adv_acc, "f1": adv_f1,
            "accuracy_drop": drop, "n": len(adv_urls),
            "caught": int(adv_preds.sum()),
        }
        print(f"{attack_name:18s} -> accuracy: {adv_acc:.4f}  f1: {adv_f1:.4f}  "
              f"drop: {drop:+.4f}  (caught {int(adv_preds.sum())}/{len(adv_urls)})")

    with open(os.path.join(ARTIFACTS_DIR, "adversarial_results.json"), "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved -> artifacts/adversarial_results.json")
    print("\nThis table is your Phase 3 headline result: report accuracy/F1 drop per attack "
          "type as a table in your report, not just a single number.")
    return results


if __name__ == "__main__":
    run()
