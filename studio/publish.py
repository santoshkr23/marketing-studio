import base64
import hashlib
import hmac
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .metrics import connection, google_token


PLATFORMS = ("youtube", "facebook", "instagram", "pinterest")


def file_token(job_id, expiry, key):
    payload = f"{job_id}:{expiry}".encode()
    return hmac.new(key.encode(), payload, hashlib.sha256).hexdigest()


def asset_root():
    return Path(os.getenv("ARTIFACTS_DIR", "/data")).resolve()


def youtube(client, record, credentials, file):
    key = google_token(client, credentials)
    headers = {"Authorization": f"Bearer {key}"}
    result = client.get("https://www.googleapis.com/youtube/v3/channels",
                        headers=headers, params={"part": "id", "mine": "true"})
    result.raise_for_status()
    ids = {channel["id"] for channel in result.json().get("items", [])}
    if ids != {credentials["channel_id"]}:
        raise ValueError("OAuth authorizes a different YouTube channel")
    endpoint = "https://www.googleapis.com/upload/youtube/v3/videos"
    response = client.post(endpoint, params={"uploadType": "resumable", "part": "snippet,status"},
                           headers={**headers, "X-Upload-Content-Type": "video/mp4",
                                    "X-Upload-Content-Length": str(file.stat().st_size)},
                           json={"snippet": {"title": record["title"], "description": record["description"],
                                             "defaultLanguage": record["locale"], "categoryId": "27"},
                                 "status": {"privacyStatus": "private",
                                            "selfDeclaredMadeForKids": credentials["made_for_kids"]}})
    response.raise_for_status()
    location = urlsplit(response.headers["location"])
    if location.scheme != "https" or location.netloc != "www.googleapis.com" or location.path != "/upload/youtube/v3/videos":
        raise ValueError("Unexpected YouTube upload URL")
    with file.open("rb") as video:
        result = client.put(location.geturl(), headers={**headers, "Content-Type": "video/mp4",
                            "Content-Length": str(file.stat().st_size)}, content=iter(lambda: video.read(1024 * 1024), b""))
    result.raise_for_status()
    return result.json()["id"]


def graph_identifiers(config):
    version, account = config["graph_version"], str(config["account_id"])
    if not re.fullmatch(r"v\d+\.\d+", version) or not account.isdecimal():
        raise ValueError("Invalid Meta Graph version or account ID")
    return version, account


def facebook(client, item, config, file):
    version, account = graph_identifiers(config)
    with file.open("rb") as source:
        result = client.post(f"https://graph-video.facebook.com/{version}/{account}/videos",
                             headers={"Authorization": "Bearer " + config["access_token"]},
                             data={"title": item["title"], "description": item["description"]},
                             files={"source": ("campaign.mp4", source, "video/mp4")})
    result.raise_for_status()
    return result.json()["id"]


def instagram(client, item, config):
    version, account = graph_identifiers(config)
    origin = urlsplit(config["public_studio_url"])
    key = os.environ["MEDIA_SHARE_SECRET"]
    if origin.scheme != "https" or not origin.hostname or origin.username or len(key) < 32:
        raise ValueError("Instagram requires a public HTTPS origin and signing secret")
    expiry = int(time.time()) + 900
    job = item["job_id"]
    media = f"https://{origin.netloc}/api/public/media/{job}?expiry={expiry}&signature={file_token(job, expiry, key)}"
    graph = f"https://graph.facebook.com/{version}"
    headers = {"Authorization": "Bearer " + config["access_token"]}
    response = client.post(f"{graph}/{account}/media", headers=headers,
                           data={"media_type": "REELS", "video_url": media, "caption": item["description"]})
    response.raise_for_status()
    container = str(response.json()["id"])
    if not container.isdecimal():
        raise ValueError("Invalid Instagram media container")
    for _ in range(12):
        time.sleep(6)
        state = client.get(f"{graph}/{container}", params={"fields": "status_code"}, headers=headers)
        state.raise_for_status()
        status = state.json().get("status_code")
        if status == "FINISHED":
            result = client.post(f"{graph}/{account}/media_publish", headers=headers, data={"creation_id": container})
            result.raise_for_status()
            return result.json()["id"]
        if status in {"ERROR", "EXPIRED", "PUBLISHED"}:
            break
    raise RuntimeError("Verify the container status in Meta before starting another publication")


def pinterest(client, item, config, file):
    image = file.read_bytes()
    if len(image) > 10_000_000:
        raise ValueError("Image exceeds the studio pin size limit")
    result = client.post("https://api.pinterest.com/v5/pins",
        headers={"Authorization": "Bearer " + config["access_token"]},
        json={"board_id": config["board_id"], "title": item["title"],
              "description": item["description"][:500],
              **({"link": item["url"]} if item["url"] else {}),
              "alt_text": item["title"],
              "media_source": {"source_type": "image_base64", "content_type": "image/png",
                               "data": base64.b64encode(image).decode("ascii")}})
    result.raise_for_status()
    return result.json()["id"]


def send(platform, item, profile):
    config = connection(profile, platform)
    directory = asset_root() / str(item["job_id"])
    file = directory / ("pin.png" if platform == "pinterest" else "campaign.mp4")
    if not file.is_file():
        raise FileNotFoundError("Required asset is unavailable")
    with httpx.Client(timeout=60) as client:
        if platform == "youtube":
            return youtube(client, item, config, file)
        if platform == "facebook":
            return facebook(client, item, config, file)
        if platform == "instagram":
            return instagram(client, item, config)
        return pinterest(client, item, config, file)
