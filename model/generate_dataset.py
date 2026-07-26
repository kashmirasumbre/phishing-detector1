"""
generate_dataset.py

Generates a synthetic (but structurally realistic) phishing/legitimate URL dataset
so the full pipeline (train -> evaluate -> explain -> adversarial test) can run
end to end without a live internet connection.

IMPORTANT FOR YOUR SUBMISSION:
Replace this with real data before your final results:
  - Phishing URLs: https://www.phishtank.com/developer_info.php (free CSV feed)
                    https://openphish.com/feed.txt
  - Legitimate URLs: https://tranco-list.eu/ (top 1M ranked domains)
See README.md section "Using real data" for the exact swap-in steps -- the CSV
schema (url,label) is identical, so train.py needs zero code changes.
"""

import csv
import random
import string

random.seed(42)

LEGIT_DOMAINS = [
    "google.com", "wikipedia.org", "github.com", "amazon.com", "nytimes.com",
    "microsoft.com", "apple.com", "linkedin.com", "reddit.com", "bbc.com",
    "spotify.com", "netflix.com", "stackoverflow.com", "dropbox.com", "adobe.com",
    "cnn.com", "yahoo.com", "twitter.com", "instagram.com", "paypal.com",
    "chase.com", "wellsfargo.com", "irs.gov", "un.org", "who.int",
]

LEGIT_PATHS = [
    "", "/about", "/products", "/blog/2024/report", "/user/settings",
    "/search?q=weather", "/docs/api/v2", "/news/technology", "/careers",
    "/help/faq", "/en/download", "/account/profile",
]

SUSPICIOUS_WORDS = ["login", "verify", "secure", "account", "update", "confirm",
                     "banking", "signin", "billing", "suspend", "webscr", "password"]

BRAND_TARGETS = ["paypal", "amazon", "apple", "microsoft", "chase", "netflix",
                  "wellsfargo", "google", "instagram", "facebook", "irs"]

WEIRD_TLDS = ["tk", "ml", "ga", "cf", "gq", "top", "xyz", "info", "click", "biz"]


def random_string(n, charset=string.ascii_lowercase + string.digits):
    return "".join(random.choice(charset) for _ in range(n))


def make_legit_url():
    domain = random.choice(LEGIT_DOMAINS)
    path = random.choice(LEGIT_PATHS)
    scheme = "https"
    prefix = random.choice(["www.", "", "www.", ""])  # real sites mix both, ~50/50
    return f"{scheme}://{prefix}{domain}{path}"


def make_phishing_url():
    style = random.choice(["homoglyph", "subdomain_stuff", "ip_based", "shortener", "long_random"])
    brand = random.choice(BRAND_TARGETS)
    word = random.choice(SUSPICIOUS_WORDS)
    tld = random.choice(WEIRD_TLDS)

    if style == "homoglyph":
        # simple leetspeak-style substitution to mimic homoglyph attacks
        fake_brand = brand.replace("a", "4").replace("o", "0").replace("i", "1", 1)
        host = f"{fake_brand}-{word}.{random_string(6)}.{tld}"
    elif style == "subdomain_stuff":
        host = f"{brand}.{word}.{random_string(5)}-secure.{tld}"
    elif style == "ip_based":
        host = f"{random.randint(1,223)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}"
    elif style == "shortener":
        host = random.choice(["bit.ly", "tinyurl.com", "cutt.ly", "is.gd"])
    else:  # long_random
        host = f"{random_string(random.randint(15, 30))}.{tld}"

    path = "/" + random.choice(["webscr", "login.php", "verify", "account/update", "signin", ""])
    scheme = random.choice(["http", "https"])  # phishing sites increasingly use https too
    query = "?cmd=login" if random.random() < 0.3 else ""
    return f"{scheme}://{host}{path}{query}"


def generate(n_per_class=6000, out_path="data/urls.csv"):
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    rows = []
    for _ in range(n_per_class):
        rows.append((make_legit_url(), 0))
    for _ in range(n_per_class):
        rows.append((make_phishing_url(), 1))
    random.shuffle(rows)

    with open(out_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label"])
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows ({n_per_class} legit / {n_per_class} phishing) to {out_path}")


if __name__ == "__main__":
    generate()
