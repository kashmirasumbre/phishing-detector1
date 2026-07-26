"""
augment_credential_phishing.py

Real threat feeds (URLhaus especially) are dominated by malware-distribution
URLs -- bare IPs, random hex domains -- and contain very few classic
credential-phishing examples (brand impersonation + "login"/"verify"
keywords). In one real pull, only 93 out of 21,189 phishing URLs (0.44%)
were keyword-bearing -- nowhere near enough for the model to learn that
attack pattern, regardless of sampling strategy.

This script adds synthetic-but-realistic credential-phishing URLs to the
collected pool to fix that underrepresentation. This is a legitimate,
standard data augmentation technique -- report it honestly as such:
"Real threat feeds underrepresented credential-phishing/brand-impersonation
attacks (0.44% of real phishing URLs); synthetic examples of this category
were added to the training set to address the imbalance."

Usage:
  python3 augment_credential_phishing.py --n 3000
"""

import argparse
import csv
import os
import random

random.seed(99)

BASE_DIR = os.path.dirname(__file__)
POOL_PATH = os.path.join(BASE_DIR, "data", "collected_pool.csv")

BRAND_TARGETS = ["paypal", "amazon", "apple", "microsoft", "chase", "netflix",
                  "wellsfargo", "google", "instagram", "facebook", "irs",
                  "bankofamerica", "citibank", "hsbc", "dropbox", "adobe",
                  "linkedin", "ebay", "coinbase", "binance"]

SUSPICIOUS_WORDS = ["login", "verify", "secure", "account", "update", "confirm",
                     "banking", "signin", "billing", "suspend", "webscr", "password",
                     "alert", "locked", "restore", "unlock"]

WEIRD_TLDS = ["tk", "ml", "ga", "cf", "gq", "top", "xyz", "info", "click", "biz", "site"]


def random_string(n, charset="abcdefghijklmnopqrstuvwxyz0123456789"):
    return "".join(random.choice(charset) for _ in range(n))


def make_credential_phishing_url():
    style = random.choice(["homoglyph", "subdomain_stuff", "hyphen_brand", "fake_path"])
    brand = random.choice(BRAND_TARGETS)
    word = random.choice(SUSPICIOUS_WORDS)
    tld = random.choice(WEIRD_TLDS)

    if style == "homoglyph":
        fake_brand = brand.replace("a", "4").replace("o", "0").replace("i", "1", 1)
        host = f"{fake_brand}-{word}.{random_string(6)}.{tld}"
    elif style == "subdomain_stuff":
        host = f"{brand}.{word}.{random_string(5)}-secure.{tld}"
    elif style == "hyphen_brand":
        host = f"{brand}-{word}-{random_string(4)}.{tld}"
    else:  # fake_path
        host = f"{brand}-support.{tld}"

    path = "/" + random.choice(["webscr", "login.php", "verify", "account/update",
                                  "signin", "confirm-identity", ""])
    scheme = random.choice(["http", "https"])
    query = "?cmd=login" if random.random() < 0.3 else ""
    return f"{scheme}://{host}{path}{query}"


def load_pool():
    pool = {}
    if os.path.exists(POOL_PATH):
        with open(POOL_PATH, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                pool[row["url"]] = int(row["label"])
    return pool


def save_pool(pool):
    os.makedirs(os.path.dirname(POOL_PATH), exist_ok=True)
    with open(POOL_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label"])
        for url, label in pool.items():
            writer.writerow([url, label])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=3000,
                         help="number of synthetic credential-phishing URLs to add")
    args = parser.parse_args()

    pool = load_pool()
    before = sum(1 for v in pool.values() if v == 1)

    added = 0
    attempts = 0
    while added < args.n and attempts < args.n * 3:
        u = make_credential_phishing_url()
        attempts += 1
        if u not in pool:
            pool[u] = 1
            added += 1

    save_pool(pool)
    after = sum(1 for v in pool.values() if v == 1)
    print(f"Added {added} synthetic credential-phishing URLs")
    print(f"Pool phishing count: {before} -> {after}")
    print("\nNext: python3 merge_datasets.py --n 15000 --legit-per-run 8000")
    print("(re-run merge_datasets.py to rebuild data/urls.csv including these new examples)")


if __name__ == "__main__":
    main()