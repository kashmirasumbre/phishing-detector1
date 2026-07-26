"""
merge_datasets.py

Solves two problems from running load_real_data.py once with a small feed:
  1. OpenPhish's live feed only has ~300 URLs at any moment -- too small to
     train on reliably. Re-download raw_data/openphish.txt on different days
     (the feed rotates constantly) and this script accumulates everything
     you've ever pulled into one growing, deduplicated pool.
  2. The original Tranco path list was too narrow (short, uniform paths),
     which let the model learn "long path -> phishing" as a shortcut instead
     of a real signal. This script draws legit paths from a wider, more
     varied set -- including some deliberately long ones -- so path length
     stops being a free discriminator between the two classes.

Usage (repeat over several days for a bigger dataset):
  1. Re-download https://openphish.com/feed.txt -> raw_data/openphish.txt
     (overwrite the old one each time -- this script keeps the history)
  2. python3 merge_datasets.py --n 15000

This maintains model/data/collected_pool.csv (the full accumulated history,
deduplicated by URL) and writes model/data/urls.csv (a balanced, shuffled
sample from that pool) for train.py to use -- no changes needed there.
"""

import argparse
import csv
import os
import random

random.seed(42)

BASE_DIR = os.path.dirname(__file__)
RAW_DIR = os.path.join(BASE_DIR, "raw_data")
DATA_DIR = os.path.join(BASE_DIR, "data")
POOL_PATH = os.path.join(DATA_DIR, "collected_pool.csv")

VARIED_PATHS = [
    "", "/", "/about", "/products", "/blog", "/search", "/login",
    "/account", "/docs", "/help", "/news", "/careers", "/contact",
    "/blog/2024/annual-report-and-financial-summary",
    "/en-us/support/articles/how-to-reset-your-password",
    "/wiki/List_of_articles_related_to_this_topic",
    "/section/technology/latest-updates-and-analysis",
    "/questions/tagged/python+pandas+dataframe",
    "/user/settings/notifications/email-preferences",
    "/docs/api/v2/reference/authentication/tokens",
    "/search?q=how+to+fix+common+issues+quickly",
    "/news/2024/03/15/breaking-story-headline-here",
    "/products/category/electronics/laptops-and-accessories",
]


def load_phishtank(path):
    urls = []
    with open(path, newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        if "url" not in (reader.fieldnames or []):
            return []
        for row in reader:
            u = row.get("url", "").strip()
            if u:
                urls.append(u)
    return urls


def load_openphish(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        return [line.strip() for line in f if line.strip()]


def load_tranco(path, n):
    domains = []
    with open(path, newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) >= 2:
                domains.append(row[1].strip())
            elif len(row) == 1:
                domains.append(row[0].strip())
    random.shuffle(domains)
    return domains[:n]


def domains_to_urls(domains):
    urls = []
    for d in domains:
        scheme = random.choice(["https", "https", "http"])
        prefix = random.choice(["www.", "", "www.", ""])
        path = random.choice(VARIED_PATHS)
        urls.append(f"{scheme}://{prefix}{d}{path}")
    return urls


def load_pool():
    pool = {}
    if os.path.exists(POOL_PATH):
        with open(POOL_PATH, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                pool[row["url"]] = int(row["label"])
    return pool


def save_pool(pool):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(POOL_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label"])
        for url, label in pool.items():
            writer.writerow([url, label])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=15000,
                         help="target number of URLs per class in the final balanced dataset")
    parser.add_argument("--phishtank", default=os.path.join(RAW_DIR, "phishtank.csv"))
    parser.add_argument("--openphish", default=os.path.join(RAW_DIR, "openphish.txt"))
    parser.add_argument("--tranco", default=os.path.join(RAW_DIR, "tranco.csv"))
    parser.add_argument("--out", default=os.path.join(DATA_DIR, "urls.csv"))
    parser.add_argument("--legit-per-run", type=int, default=2000,
                         help="how many fresh legit URLs to add to the pool this run")
    args = parser.parse_args()

    pool = load_pool()
    before_phish = sum(1 for v in pool.values() if v == 1)
    before_legit = sum(1 for v in pool.values() if v == 0)
    print(f"Existing pool: {before_phish} phishing, {before_legit} legit")

    new_phishing = []
    if os.path.exists(args.phishtank):
        new_phishing += load_phishtank(args.phishtank)
    if os.path.exists(args.openphish):
        new_phishing += load_openphish(args.openphish)

    if not new_phishing and not pool:
        raise SystemExit(
            "No phishing source found and no existing pool to fall back on. "
            f"Put openphish.txt or phishtank.csv in {RAW_DIR}/"
        )

    added_phish = 0
    for u in new_phishing:
        if u not in pool:
            pool[u] = 1
            added_phish += 1

    added_legit = 0
    if os.path.exists(args.tranco):
        legit_domains = load_tranco(args.tranco, args.legit_per_run)
        legit_urls = domains_to_urls(legit_domains)
        for u in legit_urls:
            if u not in pool:
                pool[u] = 0
                added_legit += 1
    elif not pool:
        raise SystemExit(f"Tranco file not found at {args.tranco} and no existing pool to fall back on.")

    save_pool(pool)

    total_phish = sum(1 for v in pool.values() if v == 1)
    total_legit = sum(1 for v in pool.values() if v == 0)
    print(f"Added {added_phish} new phishing, {added_legit} new legit this run")
    print(f"Pool now: {total_phish} phishing, {total_legit} legit "
          f"(collected across all runs so far, saved to {POOL_PATH})")

   # --- write a balanced, shuffled training file from the whole pool ---
    n = min(args.n, total_phish, total_legit)
    legit_urls = [u for u, l in pool.items() if l == 0]
    random.shuffle(legit_urls)

    # Stratify the phishing sample: URLhaus's malware-download URLs (mostly
    # bare IP addresses, e.g. http://1.2.3.4:port/bin.sh) can vastly outnumber
    # classic credential-phishing URLs (brand-impersonation domains, "login"/
    # "verify" keywords) in the raw pool. Pure random sampling would then train
    # on almost no credential-phishing examples even though the pool "looks"
    # phishing-heavy -- the model would learn "phishing = bare IP" and miss
    # brand-impersonation attacks entirely. Guarantee at least 30% of the
    # phishing sample is keyword-bearing so both styles stay represented.
    keyword_hits = ("login", "verify", "secure", "account", "signin",
                     "password", "banking", "confirm", "update")
    all_phish = [u for u, l in pool.items() if l == 1]
    keyword_phish = [u for u in all_phish if any(k in u.lower() for k in keyword_hits)]
    other_phish = [u for u in all_phish if u not in set(keyword_phish)]
    random.shuffle(keyword_phish)
    random.shuffle(other_phish)

    target_keyword = min(len(keyword_phish), max(int(n * 0.3), n - len(other_phish)))
    target_other = n - target_keyword
    if target_other > len(other_phish):
        target_other = len(other_phish)
        target_keyword = min(len(keyword_phish), n - target_other)

    phish_sample = keyword_phish[:target_keyword] + other_phish[:target_other]
    random.shuffle(phish_sample)
    print(f"Phishing sample composition: {len(keyword_phish[:target_keyword])} keyword-bearing "
          f"(credential-style) + {len(other_phish[:target_other])} other (mostly malware/IP-based) "
          f"= {len(phish_sample)} total")

    rows = [(u, 1) for u in phish_sample] + [(u, 0) for u in legit_urls[:len(phish_sample)]]
    random.shuffle(rows)

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label"])
        writer.writerows(rows)

    print(f"\nWrote balanced training file: {len(rows)} rows ({n} phishing / {n} legit) -> {args.out}")
    if n < args.n:
        print(f"Note: capped at {n} per class (pool doesn't have {args.n} of the smaller class yet). "
              f"Re-download openphish.txt on a different day and rerun this script to grow the pool further.")
    print("Next: python3 train.py --data data/urls.csv")


if __name__ == "__main__":
    main()