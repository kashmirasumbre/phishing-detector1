"""
load_real_data.py
Builds data/urls.csv (the same url,label schema generate_dataset.py produces)
from real PhishTank and Tranco downloads, so train.py / adversarial.py /
explain.py need zero code changes.

STEP 1 - Download the two source files first:

  Phishing URLs (pick ONE):
    a) PhishTank (needs a free account): https://www.phishtank.com/developer_info.php
       -> download the "Online Valid Phishing URLs" CSV, save as:
          model/raw_data/phishtank.csv
    b) OpenPhish (no signup needed): https://openphish.com/feed.txt
       -> save the raw text as:
          model/raw_data/openphish.txt

  Legitimate URLs:
    Tranco top sites list: https://tranco-list.eu/
    -> click "Download CSV" for the latest list, save as:
       model/raw_data/tranco.csv
    (it's a plain "rank,domain" CSV with no header row)

STEP 2 - Run this script:
    python3 load_real_data.py --n 10000

It will print how many phishing/legit rows it found and write the balanced,
shuffled result to data/urls.csv.
"""

import argparse
import csv
import os
import random

random.seed(42)

RAW_DIR = os.path.join(os.path.dirname(__file__), "raw_data")

REALISTIC_PATHS = [
    "", "/", "/about", "/products", "/blog", "/search", "/login",
    "/account", "/docs", "/help", "/news", "/careers", "/contact",
]


def load_phishtank(path):
    urls = []
    with open(path, newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        if "url" not in (reader.fieldnames or []):
            raise ValueError(
                f"Expected a 'url' column in {path}, found columns: {reader.fieldnames}. "
                "Make sure this is PhishTank's online-valid.csv export."
            )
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
    """Turn bare Tranco domains into full URLs with realistic, VARIED
    scheme/www/path combinations -- this is deliberately randomized so the
    model can't overfit to a single superficial pattern (the bug we hit with
    the synthetic generator earlier)."""
    urls = []
    for d in domains:
        scheme = random.choice(["https", "https", "http"])  # mostly https, like real traffic
        prefix = random.choice(["www.", "", "www.", ""])
        path = random.choice(REALISTIC_PATHS)
        urls.append(f"{scheme}://{prefix}{d}{path}")
    return urls


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=10000,
                         help="target number of URLs per class (default 10000)")
    parser.add_argument("--phishtank", default=os.path.join(RAW_DIR, "phishtank.csv"))
    parser.add_argument("--openphish", default=os.path.join(RAW_DIR, "openphish.txt"))
    parser.add_argument("--tranco", default=os.path.join(RAW_DIR, "tranco.csv"))
    parser.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "data", "urls.csv"))
    args = parser.parse_args()

    phishing_urls = []
    if os.path.exists(args.phishtank):
        phishing_urls += load_phishtank(args.phishtank)
        print(f"Loaded {len(phishing_urls)} URLs from PhishTank")
    if os.path.exists(args.openphish):
        op = load_openphish(args.openphish)
        phishing_urls += op
        print(f"Loaded {len(op)} URLs from OpenPhish")

    if not phishing_urls:
        raise SystemExit(
            "No phishing source found. Put phishtank.csv or openphish.txt in "
            f"{RAW_DIR}/ -- see the docstring at the top of this file for download links."
        )

    if not os.path.exists(args.tranco):
        raise SystemExit(
            f"Tranco file not found at {args.tranco}. Download it from "
            "https://tranco-list.eu/ and save it there -- see this file's docstring."
        )

    random.shuffle(phishing_urls)
    n = min(args.n, len(phishing_urls))
    phishing_urls = phishing_urls[:n]

    legit_domains = load_tranco(args.tranco, n)
    legit_urls = domains_to_urls(legit_domains)

    print(f"Using {len(phishing_urls)} phishing / {len(legit_urls)} legit URLs "
          f"(balanced to the smaller of the two sources)")

    n_final = min(len(phishing_urls), len(legit_urls))
    phishing_urls = phishing_urls[:n_final]
    legit_urls = legit_urls[:n_final]

    rows = [(u, 1) for u in phishing_urls] + [(u, 0) for u in legit_urls]
    random.shuffle(rows)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label"])
        writer.writerows(rows)

    print(f"\nWrote {len(rows)} rows ({n_final} legit / {n_final} phishing) to {args.out}")
    print("Next: python3 train.py --data data/urls.csv")


if __name__ == "__main__":
    main()