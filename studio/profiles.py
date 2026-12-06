import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT = {
    "name": "PDFTool4U", "website": "https://pdftool4u.com", "discovery": "pdf-tools",
    "accent": "#d9baf7", "languages": [], "youtube": "https://www.youtube.com/@pdftool4u",
}


def profile_map():
    config = os.getenv("STUDIO_PROFILES_FILE")
    profiles = json.loads(Path(config).read_text()) if config else {"pdftool4u": DEFAULT}
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError("Configure at least one business profile")
    for key, item in profiles.items():
        site = urlsplit(item.get("website", ""))
        mode = item.get("discovery", "sitemap" if site.netloc else "manual")
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", key)
            or not 1 <= len(item["name"]) <= 55
            or not re.fullmatch(r"#[0-9a-fA-F]{6}", item.get("accent", "#d9baf7"))
            or mode not in {"pdf-tools", "sitemap", "manual"}
            or (mode == "pdf-tools" and item.get("website") != DEFAULT["website"])
            or (mode != "manual" and (site.scheme != "https" or not site.hostname or site.netloc != site.hostname
                                     or site.path not in ("", "/") or site.query or site.fragment))
            or any(not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", language)
                   for language in item.get("languages", []))):
            raise ValueError(f"Invalid settings for business profile {key}")
        item["discovery"] = mode
    return profiles


def public_profiles():
    return {key: {field: value for field, value in item.items()
                  if field in {"name", "website", "discovery", "accent", "languages", "youtube"}}
            for key, item in profile_map().items()}
