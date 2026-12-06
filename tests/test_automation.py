import json
import os

import pytest
from sqlalchemy import text

from studio.automation import candidates, plan
from studio.db import engine, migrate
from studio.jobs import enqueue_discovery


PROFILE = {"name": "PDFTool4U", "discovery": "pdf-tools", "website": "https://pdftool4u.com"}
CATALOG = {"tools": [
    {"slug": "compress-pdf", "name": "Compress PDF", "variants": {"en": "https://pdftool4u.com/compress-pdf/"}},
    {"slug": "jpg-to-pdf", "name": "JPG to PDF", "variants": {
        "en": "https://pdftool4u.com/jpg-to-pdf/",
        "es": "https://pdftool4u.com/es/jpg-to-pdf/",
        "fr": "https://pdftool4u.com/fr/jpg-to-pdf/",
    }},
]}


def test_candidates_use_localized_routes_and_supported_recipes():
    selected = list(candidates(CATALOG, "pdf-tools"))
    assert [(item["slug"], item["locale"], item["recipe"]) for item, _, _ in selected] == [
        ("jpg-to-pdf", "en", "jpg"), ("jpg-to-pdf", "es", "jpg"), ("compress-pdf", "en", "tour"),
    ]
    assert selected[1][1] == "https://pdftool4u.com/es/jpg-to-pdf/"
    assert selected[1][2][0] == "Abre la herramienta de JPG a PDF."


@pytest.mark.skipif(os.getenv("TEST_AUTOMATION_DB") != "1", reason="Requires PostgreSQL DATABASE_URL")
def test_scheduler_discovery_daily_limit_and_backlog():
    migrate()
    with engine.connect() as conn, conn.begin() as transaction:
        profile = "test-automation"
        params = {"profile": profile}
        conn.execute(text("INSERT INTO campaign_automation (profile,enabled) VALUES (:profile,true)"), params)

        def tick():
            plan(conn, profile, PROFILE, "render", enqueue_discovery)

        def advance():
            conn.execute(text("UPDATE campaign_automation SET next_run=now() WHERE profile=:profile"), params)
            tick()

        def render_count():
            return conn.execute(text("SELECT count(*) FROM jobs WHERE profile=:profile AND automated"), params).scalar_one()

        tick()
        assert conn.execute(text("SELECT kind FROM jobs WHERE profile=:profile"), params).scalar_one() == "discover"
        advance()
        assert render_count() == 0
        conn.execute(text("INSERT INTO catalog (profile,data) VALUES (:profile,CAST(:data AS jsonb))"),
                     {**params, "data": json.dumps(CATALOG)})
        conn.execute(text("""
            INSERT INTO search_imports (profile,kind,rows) VALUES (:profile,'pages',CAST(:rows AS jsonb))
        """), {**params, "rows": json.dumps([
            {"label": "https://pdftool4u.com/compress-pdf/", "clicks": 5, "impressions": 500},
        ])})
        advance()
        assert render_count() == 1
        assert conn.execute(text("SELECT slug FROM content WHERE profile=:profile"), params).scalar_one() == "compress-pdf"
        tick()
        assert render_count() == 1
        advance()
        advance()
        advance()
        assert render_count() == 3
        assert "Paused" in conn.execute(text("SELECT status FROM campaign_automation WHERE profile=:profile"), params).scalar_one()
        conn.execute(text("UPDATE jobs SET state='succeeded',dismissed_at=now() WHERE profile=:profile AND automated"), params)
        advance()
        assert render_count() == 3
        assert "new catalog entries" in conn.execute(text("SELECT status FROM campaign_automation WHERE profile=:profile"), params).scalar_one()
        transaction.rollback()
