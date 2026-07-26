"""
features.py
Shared feature extraction for phishing URL detection.
Used by both model/train.py (offline training) and api/main.py (live inference),
so the features seen at training time always match the features computed at request time.
"""

import re
import math
from urllib.parse import urlparse

SUSPICIOUS_KEYWORDS = [
    "login", "verify", "secure", "account", "update", "confirm",
    "banking", "signin", "password", "billing", "webscr", "suspend"
]

SHORTENER_DOMAINS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
    "buff.ly", "rebrand.ly", "cutt.ly", "shorte.st"
}

FEATURE_NAMES = [
    "url_length",
    "num_dots",
    "num_hyphens",
    "num_underscores",
    "num_slashes",
    "num_digits",
    "num_subdomains",
    "has_at_symbol",
    "has_ip_address",
    "is_https",
    "num_suspicious_keywords",
    "is_shortened",
    "domain_length",
    "path_length",
    "has_port",
    "digit_letter_ratio",
    "entropy",
]


def _shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    probs = [s.count(c) / len(s) for c in set(s)]
    return -sum(p * math.log2(p) for p in probs)


def _has_ip_address(hostname: str) -> bool:
    if not hostname:
        return False
    ipv4_pattern = r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"
    return bool(re.match(ipv4_pattern, hostname))


def extract_features(url: str) -> dict:
    """Extract a fixed-order feature dict from a raw URL string.

    This is intentionally dependency-free (no WHOIS/network calls) so it can run
    both offline during training on a static dataset and online in the API without
    adding latency or an external network dependency to every request.
    """
    url = url.strip()
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url_for_parse = "http://" + url
    else:
        url_for_parse = url

    try:
        parsed = urlparse(url_for_parse)
        hostname = parsed.hostname or ""
        path = parsed.path or ""
        try:
            port = parsed.port
        except ValueError:
            port = None  # malformed port (e.g. stray extra colon) in real-world feed data
    except ValueError:
        # urllib can raise on other malformed URLs too (e.g. bad IPv6 brackets);
        # real threat-intel feeds contain plenty of garbage, so fall back to
        # treating the whole string as an opaque, hostname-less path rather
        # than crashing the whole training run over one bad row.
        hostname = ""
        path = url
        port = None

    num_subdomains = max(hostname.count(".") - 1, 0) if hostname else 0
    has_port = int(port is not None)

    features = {
        "url_length": len(url),
        "num_dots": url.count("."),
        "num_hyphens": url.count("-"),
        "num_underscores": url.count("_"),
        "num_slashes": url.count("/"),
        "num_digits": sum(c.isdigit() for c in url),
        "num_subdomains": num_subdomains,
        "has_at_symbol": int("@" in url),
        "has_ip_address": int(_has_ip_address(hostname)),
        "is_https": int(url.lower().startswith("https://")),
        "num_suspicious_keywords": sum(1 for k in SUSPICIOUS_KEYWORDS if k in url.lower()),
        "is_shortened": int(hostname in SHORTENER_DOMAINS),
        "domain_length": len(hostname),
        "path_length": len(path),
        "has_port": has_port,
        "digit_letter_ratio": (sum(c.isdigit() for c in url) / max(sum(c.isalpha() for c in url), 1)),
        "entropy": _shannon_entropy(url),
    }
    return features


def extract_features_vector(url: str) -> list:
    """Return features as an ordered list matching FEATURE_NAMES, for model input."""
    f = extract_features(url)
    return [f[name] for name in FEATURE_NAMES]


if __name__ == "__main__":
    samples = [
        "https://www.google.com",
        "http://paypa1-secure-login.verify-account.tk/webscr?cmd=login",
        "http://192.168.1.1/login.php",
        "https://bit.ly/3xYzAbc",
    ]
    for s in samples:
        print(s)
        print(extract_features(s))
        print()