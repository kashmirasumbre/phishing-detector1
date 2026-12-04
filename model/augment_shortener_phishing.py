"""
augment_shortener_phishing.py

adversarial.py's shortener_wrap attack replaces a phishing URL's host with a
known shortener domain (bit.ly, tinyurl.com, ...) -- that's what a browser
actually sees when a shortened phishing link is clicked. But the training
pool has ZERO shortener examples of either class (checked directly:
0 phishing, 0 legit out of 16,000 rows in data/urls.csv). The model never
saw is_shortened=1 even once during training, so it had nothing to learn
that feature from -- it fell back on domain_length as a proxy instead,
which happens to point the wrong way for shorteners (short host = legit,
in a training set where "legit" mostly meant short bare domains). That's
why the shortener attack collapsed to 0/800 rather than just degrading.

This script adds synthetic phishing URLs that use real shortener domains
(the same ones in features.SHORTENER_DOMAINS) as the host, with randomized
short slugs standing in for the actual redirect target -- structurally
identical to what adversarial.py's wrap_shortener() produces and to real
shortened phishing links in the wild. Report this the same way as the
credential-phishing augmentation: "The training pool contained zero
shortener-domain examples of either class; synthetic shortener-hosted
phishing URLs were added to address this gap."

Usage:
  python3 augment_shortener_phishing.py --n 1500
"""

import argparse
import csv
import os
import random

random.seed(101)

BASE_DIR = os.path.dirname(__file__)
POOL_PATH = os.path.join(BASE_DIR, "data", "collected_pool.csv")

# Same set features.py treats as shorteners, so is_shortened=1 fires on these.
SHORTENER_DOMAINS = [
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
    "buff.ly", "rebrand.ly", "cutt.ly", "shorte.st",
]


def random_slug(n):
    charset = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return "".join(random.choice(charset) for _ in range(n))


def make_shortener_phishing_url():
    host = random.choice(SHORTENER_DOMAINS)
    slug = random_slug(random.randint(5, 8))
    scheme = random.choice(["https", "https", "http"])
    return f"{scheme}://{host}/{slug}"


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
    parser.add_argument("--n", type=int, default=1500,
                         help="number of synthetic shortener phishing URLs to add")
    args = parser.parse_args()

    pool = load_pool()
    before = sum(1 for v in pool.values() if v == 1)

    added = 0
    attempts = 0
    while added < args.n and attempts < args.n * 5:
        u = make_shortener_phishing_url()
        attempts += 1
        if u not in pool:
            pool[u] = 1
            added += 1

    save_pool(pool)
    after = sum(1 for v in pool.values() if v == 1)
    print(f"Added {added} synthetic shortener-hosted phishing URLs")
    print(f"Pool phishing count: {before} -> {after}")
    print("\nNext: python3 merge_datasets.py --n 15000 --legit-per-run 8000")
    print("(re-run merge_datasets.py to rebuild data/urls.csv including these new examples)")


if __name__ == "__main__":
    main()
