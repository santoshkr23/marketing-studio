import json
import re
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from defusedxml.ElementTree import fromstring

ROOT = "https://pdftool4u.com"
HOST = "pdftool4u.com"
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
ALT = "{http://www.w3.org/1999/xhtml}link"


def is_site_url(url):
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.netloc == HOST


def get(client, url):
    if not is_site_url(url):
        raise ValueError("Unexpected PDFTool4U origin")
    response = client.get(url)
    response.raise_for_status()
    return response.text


def parse_catalog(source, sitemap):
    start = re.search(r',\s*(\{\s*"cats"\s*:)', source)
    if not start:
        raise ValueError("Site catalog format changed")
    catalog, _ = json.JSONDecoder().raw_decode(source[start.start(1):])
    pages = {}
    for node in fromstring(sitemap).findall(NS + "url"):
        location = node.findtext(NS + "loc", "")
        if not is_site_url(location):
            continue
        alternates = {
            link.get("hreflang"): link.get("href")
            for link in node.findall(ALT)
            if link.get("rel") == "alternate"
            and re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", link.get("hreflang", ""))
            and is_site_url(link.get("href", ""))
        }
        pages[location] = alternates
    home = pages.get(ROOT + "/", {})
    default = next((locale for locale, url in home.items() if url == ROOT + "/"), None)
    if default:
        for url, variants in pages.items():
            if not variants:
                variants[default] = url
    tools = [
        {"slug": tool["slug"], "name": tool["name"], "category": tool["cat"], "variants": variants}
        for tool in catalog["tools"]
        if (variants := pages.get(f'{ROOT}/{tool["slug"]}/'))
    ]
    if not tools or not pages.get(ROOT + "/"):
        raise ValueError("The catalog or locale map is empty")
    return {"tools": tools, "languages": sorted(pages[ROOT + "/"])}


def discover():
    with httpx.Client(timeout=25) as client:
        hub = BeautifulSoup(get(client, ROOT + "/tools/"), "html.parser")
        script = hub.find("script", src=re.compile(r"/catalog\.js(?:\?|$)"))
        if not script:
            raise ValueError("Site catalog script is missing")
        return parse_catalog(
            get(client, urljoin(ROOT + "/tools/", script["src"])),
            get(client, ROOT + "/sitemap.xml"),
        )


def discover_profile(profile):
    if profile["discovery"] == "pdf-tools":
        return discover()
    if profile["discovery"] == "manual":
        return {"tools": [], "languages": profile.get("languages", [])}
    root = profile["website"].rstrip("/")
    default = profile.get("default_locale")
    with httpx.Client(timeout=25) as client:
        response = client.get(root + "/sitemap.xml")
        response.raise_for_status()
    tree = fromstring(response.content)
    if tree.tag != NS + "urlset":
        raise ValueError("Use a URL-set sitemap.xml for this profile")
    languages = set()
    tools = []
    for node in tree.findall(NS + "url"):
        location = node.findtext(NS + "loc", "")
        if not location.startswith(root + "/"):
            continue
        variants = {
            link.get("hreflang"): link.get("href")
            for link in node.findall(ALT)
            if link.get("rel") == "alternate"
            and re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", link.get("hreflang", ""))
            and link.get("href", "").startswith(root + "/")
        }
        if default and not variants:
            variants[default] = location
        if not variants:
            continue
        path = urlsplit(location).path.strip("/")
        if len(path) > 94:
            continue
        languages.update(variants)
        tools.append({"slug": path or "home", "name": path.replace("/", " / ").replace("-", " ").title() or "Home",
                      "category": "page", "variants": variants})
        if len(tools) == 500:
            break
    if not tools:
        raise ValueError("Sitemap contained no local routes with language metadata")
    return {"tools": tools, "languages": sorted(languages)}
