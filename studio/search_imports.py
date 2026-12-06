import csv
import io
import re
import unicodedata
from collections import Counter
from urllib.parse import urlsplit


MAX_CSV_BYTES = 1_000_000
MAX_ROWS = 5_000
HEADERS = {"top queries": "queries", "query": "queries", "top pages": "pages", "page": "pages"}


def words(value):
    return tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


def url_key(value):
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username:
        return None
    return parts.netloc.lower(), parts.path.rstrip("/") or "/"


def count(value, column, line):
    cleaned = (value or "").strip()
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:[, \u00a0\u202f][0-9]{3})+", cleaned):
        raise ValueError(f"Row {line}: {column} must be a nonnegative whole number.")
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) > 12:
        raise ValueError(f"Row {line}: {column} exceeds the supported limit.")
    return int(digits)


def parse_export(content):
    if len(content.encode("utf-8")) > MAX_CSV_BYTES:
        raise ValueError("Upload a CSV of at most 1 MB.")
    reader = csv.reader(io.StringIO(content.lstrip("\ufeff"), newline=""), strict=True)
    try:
        columns = [header.strip().casefold() for header in next(reader, [])]
        dimensions = [header for header in columns if header in HEADERS]
        if len(dimensions) != 1 or not {"clicks", "impressions"}.issubset(columns) or len(columns) != len(set(columns)):
            raise ValueError("Use Queries.csv or Pages.csv with the English Search Console headers and Clicks and Impressions columns.")
        dimension = dimensions[0]
        kind = HEADERS[dimension]
        rows = []
        seen = set()
        for index, fields in enumerate(reader, 2):
            if index > MAX_ROWS + 1:
                raise ValueError("Upload at most 5,000 rows per CSV.")
            if not fields or not any(field.strip() for field in fields):
                continue
            if len(fields) != len(columns):
                raise ValueError(f"Row {index}: column count does not match the header.")
            row = dict(zip(columns, fields))
            label = row[dimension].strip()
            key = url_key(label) if kind == "pages" else words(label)
            if not key or len(label) > 2_048 or any(ord(char) < 32 for char in label):
                raise ValueError(f"Row {index}: invalid search query or page URL.")
            identity = label if kind == "pages" else label.casefold()
            if identity in seen:
                raise ValueError(f"Row {index}: duplicate query or page. Export one combined date range per file.")
            clicks = count(row["clicks"], "Clicks", index)
            impressions = count(row["impressions"], "Impressions", index)
            if clicks > impressions:
                raise ValueError(f"Row {index}: clicks cannot exceed impressions.")
            rows.append({"label": label, "clicks": clicks, "impressions": impressions})
            seen.add(identity)
    except csv.Error as exc:
        raise ValueError("This file is not a valid comma-separated CSV.") from exc
    if not rows:
        raise ValueError("The CSV has no data rows.")
    return kind, rows


def rank_campaigns(options, imports):
    pages = Counter()
    for row in imports.get("pages", []):
        pages[url_key(row["label"])] += row["impressions"] - row["clicks"]
    queries = imports.get("queries", [])
    scores = Counter()
    # Match complete, ordered slug phrases and credit only the most specific tool.
    phrases = {words(option[0]["slug"]) for option in options}
    phrases = sorted((phrase for phrase in phrases if len(phrase) >= 2), key=lambda phrase: (-len(phrase), phrase))
    for row in queries:
        terms = words(row["label"])
        for phrase in phrases:
            if any(terms[index:index + len(phrase)] == phrase for index in range(len(terms) - len(phrase) + 1)):
                scores[phrase] += row["impressions"] - row["clicks"]
                break

    def score(option):
        campaign, url, _ = option
        # Query exports do not identify the landing page or locale.
        fallback = scores[words(campaign["slug"])] if campaign["locale"] == "en" else 0
        return pages.get(url_key(url), fallback)

    return sorted(options, key=score, reverse=True)
