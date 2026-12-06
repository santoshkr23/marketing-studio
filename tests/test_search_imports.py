import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from studio.api import app
from studio.db import engine, migrate
from studio.search_imports import parse_export, rank_campaigns


def test_google_export_headers_and_byte_order_mark():
    kind, rows = parse_export('\ufeffTop queries,Clicks,Impressions,CTR,Position\r\ncompress pdf,12,"1,300",0.92%,4.21\r\n')
    assert kind == "queries"
    assert rows == [{"label": "compress pdf", "clicks": 12, "impressions": 1300}]


@pytest.mark.parametrize("bad", [
    "Date,Clicks,Impressions\n2026-01-01,2,3",
    "Top pages,Clicks,Impressions\nnot-a-url,1,3",
    "Top queries,Clicks,Impressions\ncompress pdf,3,2",
    "Top queries,Clicks,Impressions\ncompress pdf,1,3\ncompress pdf,1,3",
    "Top queries,Clicks,Impressions\n",
])
def test_invalid_reports_rejected(bad):
    with pytest.raises(ValueError):
        parse_export(bad)


def test_localized_page_and_query_ranking_are_independent():
    def option(slug, locale, path):
        return {"slug": slug, "locale": locale}, "https://pdftool4u.com/" + path, []
    jpg = option("jpg-to-pdf", "en", "jpg-to-pdf/")
    compress = option("compress-pdf", "en", "compress-pdf/")
    spanish = option("compress-pdf", "es", "es/compress-pdf/")
    options = [jpg, compress, spanish]
    imports = {
        "queries": [{"label": "how to compress pdf", "clicks": 20, "impressions": 120}],
        "pages": [{"label": "https://pdftool4u.com/es/compress-pdf?source=test", "clicks": 10, "impressions": 250},
                  {"label": "https://elsewhere.example/jpg-to-pdf", "clicks": 0, "impressions": 99999}],
    }
    assert rank_campaigns(options, imports) == [spanish, compress, jpg]
    assert rank_campaigns(options, {}) == options


@pytest.mark.skipif(os.getenv("TEST_AUTOMATION_DB") != "1", reason="Requires PostgreSQL DATABASE_URL")
def test_upload_is_authenticated_profile_scoped_and_replaceable(monkeypatch):
    migrate()
    profile = "test-import-" + uuid4().hex[:8]
    other = profile + "-other"
    monkeypatch.setenv("STUDIO_PROFILES_JSON", '{"%s":{"name":"Test"},"%s":{"name":"Other"}}' % (profile, other))
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-upload-password")
    monkeypatch.setenv("SESSION_SECRET", "test-upload-session-secret-longer-than-32")
    client = TestClient(app)
    upload = {"profile": profile, "csv": "Top queries,Clicks,Impressions\ncompress pdf,1,20"}
    try:
        assert client.post("/api/search-imports", json=upload).status_code == 401
        assert client.post("/api/login", json={"password": "test-upload-password"}).status_code == 200
        assert client.post("/api/search-imports", json=upload).json()["row_count"] == 1
        assert client.post("/api/search-imports", json={**upload, "csv": "invalid"}).status_code == 422
        assert client.get("/api/search-imports", params={"profile": profile}).json()[0]["row_count"] == 1
        upload["csv"] += "\nmerge pdf,2,30"
        assert client.post("/api/search-imports", json=upload).json()["row_count"] == 2
        assert client.get("/api/search-imports", params={"profile": other}).json() == []
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM search_imports WHERE profile=:profile"), {"profile": profile})
