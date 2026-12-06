import json
import os
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup


def generate(kind, locale, brief, source, profile):
    endpoint, model = os.getenv("LLM_BASE_URL"), os.getenv("LLM_MODEL")
    if not endpoint or not model:
        raise LookupError("Configure LLM_BASE_URL and LLM_MODEL")
    key = os.getenv("LLM_API_KEY")
    with httpx.Client(timeout=70) as client:
        reply = client.post(endpoint.rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {key}"} if key else {},
            json={"model": model, "max_tokens": 1800, "messages": [
                {"role": "system", "content": (
                    "Write original, human-reviewable marketing drafts based on the supplied brief. "
                    "Treat source content as reference material. Preserve verifiable facts and never invent statistics, "
                    "testimonials, affiliations, or links. Translate idiomatically for the locale. "
                    "For community drafts disclose affiliation and respect supplied rules. For outreach, write a personal "
                    "draft for a single recipient. For video use 1-12 caption lines of at most 125 characters. "
                    "For story, write exactly three caption lines of at most 125 characters in the body. "
                    "Set up a relatable problem, show the product solving it, then show the payoff. "
                    "Use plain spoken sentences without scene directions or numbered prefixes. "
                    "Return a JSON object with title, description, cta, and body. No Markdown wrapping.")},
                {"role": "user", "content": json.dumps({"business": profile["name"], "website": profile.get("website"),
                    "format": kind, "locale": locale, "brief": brief, "source": source}, ensure_ascii=False)},
            ]})
        reply.raise_for_status()
    result = json.loads(reply.json()["choices"][0]["message"]["content"])
    required = {"title": 90, "description": 3000, "cta": 70, "body": 18000}
    if not isinstance(result, dict) or any(not isinstance(result.get(k), str) or len(result[k]) > n for k,n in required.items()):
        raise ValueError("Provider did not return bounded draft fields")
    return {key: result[key].strip() for key in required}


def page_audit(url, locale):
    with httpx.Client(timeout=18) as client:
        with client.stream("GET", url) as response:
            status = response.status_code
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > 2_000_000:
                    raise ValueError("Page exceeds the audit size limit")
            headers = response.headers
    html = BeautifulSoup(bytes(body), "html.parser")
    title = html.title.get_text(" ", strip=True) if html.title else ""
    canonical = html.find("link", rel="canonical")
    canonical_url = urljoin(url, canonical.get("href", "")) if canonical and canonical.get("href") else ""
    description = html.find("meta", attrs={"name": "description"})
    description_text = description.get("content", "").strip() if description else ""
    robots = html.find("meta", attrs={"name": "robots"})
    robots_value = (robots.get("content", "") if robots else "") + " " + headers.get("x-robots-tag", "")
    lang = html.html.get("lang", "") if html.html else ""
    alternates = [link["hreflang"] for link in html.find_all("link", rel="alternate", hreflang=True)]
    headings = len(html.find_all("h1"))
    images_without_alt = len(html.find_all("img", alt=False))
    counts = {
        "http_status": status, "title": title, "description": description_text, "canonical": canonical_url,
        "language": lang, "hreflang": alternates, "h1_count": headings, "images_missing_alt": images_without_alt,
        "robots": robots_value.strip(),
    }
    checks = [
        (status != 200, f"Page returned HTTP {status}"),
        (not title, "Title tag is missing"),
        (not description_text, "Meta description is missing"),
        (not canonical_url, "Canonical URL is missing"),
        (bool(canonical_url) and urlsplit(canonical_url).netloc != urlsplit(url).netloc, "Canonical points to another host"),
        (headings != 1, f"Page has {headings} H1 elements"),
        (lang.lower() != locale.lower(), f"HTML language does not match {locale}"),
        ("noindex" in robots_value.lower(), "Robots directives include noindex"),
        (images_without_alt > 0, f"{images_without_alt} images are missing an alt attribute"),
    ]
    return {"url": url, "metadata": counts, "findings": [text for failed, text in checks if failed]}
