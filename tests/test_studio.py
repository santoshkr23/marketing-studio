import json
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from integrations.hinglish_service import app as voice
from studio.api import app
from studio.discovery import parse_catalog
from studio.editorial import page_audit
from studio.media import timestamp
from studio.profiles import profile_map, public_profiles
from studio.publish import file_token, hashtag, social_text, youtube


def test_discovery_uses_home_metadata_and_sitemap():
    sitemap = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
      xmlns:xhtml="http://www.w3.org/1999/xhtml">
      <url><loc>https://pdftool4u.com/</loc>
        <xhtml:link rel="alternate" hreflang="de" href="https://pdftool4u.com/"/>
        <xhtml:link rel="alternate" hreflang="hi" href="https://pdftool4u.com/hi/"/>
        <xhtml:link rel="alternate" hreflang="x-default" href="https://pdftool4u.com/"/>
      </url>
      <url><loc>https://pdftool4u.com/test/</loc>
        <xhtml:link rel="alternate" hreflang="hi" href="https://pdftool4u.com/hi/test/"/>
        <xhtml:link rel="alternate" hreflang="fr" href="https://attacker.invalid/"/>
      </url>
      <url><loc>https://pdftool4u.com/untranslated/</loc></url></urlset>"""
    data = {"cats": [], "tools": [{"slug": slug, "cat": "edit", "name": slug}
                                  for slug in ("test", "untranslated", "missing")]}
    report = parse_catalog("Object.assign({}, " + json.dumps(data) + ");", sitemap)
    assert report["languages"] == ["de", "hi"]
    assert report["tools"][0]["variants"] == {"hi": "https://pdftool4u.com/hi/test/"}
    assert report["tools"][1]["variants"] == {"de": "https://pdftool4u.com/untranslated/"}
    assert len(report["tools"]) == 2


def test_profile_credentials_never_in_profile_listing(monkeypatch, tmp_path):
    config = tmp_path / "profiles.json"
    config.write_text(json.dumps({"channel": {"name": "Channel", "languages": ["hi"],
                                               "credentials": {"youtube": "/run/secret"}}}))
    monkeypatch.setenv("STUDIO_PROFILES_FILE", str(config))
    assert profile_map()["channel"]["discovery"] == "manual"
    assert "credentials" not in public_profiles()["channel"]


def test_api_auth_and_cross_origin_mutations(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "A" * 20)
    monkeypatch.setenv("COOKIE_SECURE", "1")
    monkeypatch.setenv("SESSION_SECRET", "B" * 40)
    client = TestClient(app, base_url="https://studio.example")
    assert client.get("/api/studio").status_code == 401
    assert client.post("/api/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/login", json={"password": "A" * 20},
                       headers={"sec-fetch-site": "cross-site"}).status_code == 403
    response = client.post("/api/login", json={"password": "A" * 20})
    assert response.status_code == 200
    assert all(flag in response.headers["set-cookie"].lower() for flag in ("httponly", "secure", "samesite=strict"))
    assert client.post("/api/logout", json={}).status_code == 200
    assert client.get("/api/studio").status_code == 401


def test_hinglish_adapter_uses_cli_without_shell(monkeypatch):
    monkeypatch.setenv("HINGLISH_API_KEY", "x" * 32)
    monkeypatch.setenv("HINGLISH_REPO", "/content/voice")
    def synthesize(args, **kwargs):
        assert args[1] == "/content/voice/say.py"
        assert args[-4:] == ["--lang", "hi", "--style", "clear"]
        assert Path(args[3]).read_text() == "आज एक पीडीएफ बनाते हैं।"
        Path(args[5]).write_bytes(b"test-audio")
    monkeypatch.setattr("integrations.hinglish_service.subprocess.run", synthesize)
    client = TestClient(voice)
    payload = {"input": "आज एक पीडीएफ बनाते हैं।", "language": "hi-IN"}
    assert client.post("/v1/audio/speech", json=payload).status_code == 401
    response = client.post("/v1/audio/speech", json=payload,
                           headers={"Authorization": "Bearer " + "x" * 32})
    assert response.content == b"test-audio"


def test_youtube_private_oauth_upload_and_stream(tmp_path):
    calls = []
    def handle(request):
        calls.append(request)
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "test"})
        if request.url.path == "/youtube/v3/channels":
            return httpx.Response(200, json={"items": [{"id": "test-channel"}]})
        if request.method == "POST":
            assert json.loads(request.content)["status"]["privacyStatus"] == "private"
            return httpx.Response(200, headers={"Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=test"})
        assert request.content == b"video"
        return httpx.Response(200, json={"id": "uploaded"})
    file = tmp_path / "video.mp4"
    file.write_bytes(b"video")
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        assert youtube(client, {"title": "Video", "description": "", "locale": "en"},
                       {"channel_id": "test-channel", "client_id": "test", "client_secret": "test",
                        "refresh_token": "test", "made_for_kids": False}, file) == "uploaded"
    assert len(calls) == 4


def test_caption_timing_and_asset_signature():
    assert timestamp(3601.123) == "01:00:01.123"
    job = uuid4()
    assert file_token(job, 12, "a") != file_token(job, 13, "a")
    assert file_token(job, 12, "a") != file_token(uuid4(), 12, "a")


def test_audit_metadata(monkeypatch):
    html = '<html lang="es"><head><title>Title</title><meta name="robots" content="noindex"></head><h1>PDF</h1><img src="x"></html>'
    class Client:
        def __init__(self, **kwargs):
            self.client = original(transport=httpx.MockTransport(lambda _: httpx.Response(200, text=html)))
        def __enter__(self):
            return self.client
        def __exit__(self, *args):
            self.client.close()
    original = httpx.Client
    monkeypatch.setattr("studio.editorial.httpx.Client", Client)
    result = page_audit("https://example.com/", "es")
    assert result["metadata"]["language"] == "es"
    assert "Robots directives include noindex" in result["findings"]
    assert "1 images are missing an alt attribute" in result["findings"]


def test_social_requests_are_bound_to_the_configured_destination(monkeypatch, tmp_path):
    from studio.publish import facebook, instagram, pinterest
    monkeypatch.setenv("MEDIA_SHARE_SECRET", "s" * 32)
    monkeypatch.setattr("studio.publish.time.sleep", lambda _: None)
    seen = []
    job = uuid4()
    def handle(request):
        seen.append(request)
        assert request.headers["authorization"] == "Bearer scoped-token"
        if request.url.path == "/v5/pins":
            body = json.loads(request.content)
            assert body["board_id"] == "destination-board"
            assert body["media_source"]["data"] == "cG5n"
            return httpx.Response(200, json={"id": "pin"})
        if request.url.path.endswith("/videos"):
            assert request.url.host == "graph-video.facebook.com"
            assert b"campaign.mp4" in request.content
            return httpx.Response(200, json={"id": "facebook"})
        if request.url.path.endswith("/media"):
            from urllib.parse import parse_qs, urlsplit
            params = parse_qs(request.content.decode())
            media = urlsplit(params["video_url"][0])
            assert media.netloc == "studio.example"
            assert media.path == f"/api/public/media/{job}"
            query = parse_qs(media.query)
            assert query["signature"][0] == file_token(job, int(query["expiry"][0]), "s" * 32)
            return httpx.Response(200, json={"id": "99"})
        if request.url.path.endswith("/99"):
            return httpx.Response(200, json={"status_code": "FINISHED"})
        assert request.url.path.endswith("/123/media_publish")
        assert request.content == b"creation_id=99"
        return httpx.Response(200, json={"id": "reel"})
    asset = tmp_path / "asset"
    asset.write_bytes(b"png")
    item = {"job_id": job, "title": "Title", "description": "Caption", "url": "https://example.com/"}
    config = {"account_id": "123", "graph_version": "v23.0", "access_token": "scoped-token",
              "board_id": "destination-board", "public_studio_url": "https://studio.example"}
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        assert pinterest(client, item, config, asset) == "pin"
        assert facebook(client, item, config, asset) == "facebook"
        assert instagram(client, item, config) == "reel"
    assert len(seen) == 5


def test_social_text_adds_link_and_hashtags():
    item = {"description": "Open the JPG to PDF tool.", "cta": "Try it free", "url": "https://pdftool4u.com/jpg-to-pdf/",
            "slug": "jpg-to-pdf", "format": "portrait"}
    profile = {"discovery": "pdf-tools"}
    assert hashtag("merge-pdf") == "#MergePDF"
    youtube_text = social_text(item, profile, "youtube")
    assert "https://pdftool4u.com/jpg-to-pdf/" in youtube_text
    assert youtube_text.endswith("#PDFTool4U #JPGtoPDF #PDF #FreePDFTools #Shorts")
    instagram_text = social_text(item, {"hashtags": ["#Travel"]}, "instagram")
    assert "https://" not in instagram_text and instagram_text.endswith("#Travel #JPGtoPDF")
