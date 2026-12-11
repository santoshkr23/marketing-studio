import hashlib
import hmac
import json
import os
import re
import secrets
import time
from typing import Literal
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from .campaigns import enqueue_render
from .db import engine
from .jobs import enqueue_discovery, render_queue
from .profiles import profile_map, public_profiles
from .voices import PRESETS, language, voice_options

app = FastAPI(title="PDFTool4U Marketing Studio", docs_url=None, redoc_url=None, openapi_url=None)
cookie_name = "studio_session"
files = {"video": ("campaign.mp4", "video/mp4"), "captions": ("captions.vtt", "text/vtt"),
         "recording": ("recording.webm", "video/webm"), "pin": ("pin.png", "image/png")}


def config_secret(name):
    path = os.getenv(name + "_FILE")
    if path:
        from pathlib import Path
        return Path(path).read_text().strip()
    return os.getenv(name, "")


def signature(payload):
    secret = config_secret("SESSION_SECRET")
    if len(secret) < 32:
        raise HTTPException(503, "Set SESSION_SECRET to at least 32 characters")
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def protect(request: Request):
    token = request.cookies.get(cookie_name, "")
    payload, _, digest = token.partition(".")
    expiry, _, nonce = payload.partition("-")
    if (not re.fullmatch(r"[0-9]{1,12}", expiry) or not re.fullmatch(r"[0-9a-f]{32}", nonce)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise HTTPException(401, "Sign in to continue")
    if int(expiry) <= time.time() or not hmac.compare_digest(digest, signature(payload)):
        raise HTTPException(401, "Session expired")


@app.middleware("http")
async def protect_mutations(request, call_next):
    from fastapi.responses import JSONResponse
    if request.method in {"POST", "DELETE", "PATCH"}:
        site = request.headers.get("sec-fetch-site")
        if site and site not in {"same-origin", "none"}:
            return JSONResponse({"detail": "Cross-origin mutations are blocked"}, status_code=403)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return JSONResponse({"detail": "Send application/json"}, status_code=415)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class Content(BaseModel):
    profile: str = "pdftool4u"
    slug: str = Field(min_length=1, max_length=100)
    locale: str = Field(min_length=2, max_length=35)
    title: str = Field(min_length=1, max_length=90)
    description: str = Field(default="", max_length=3000)
    cta: str = Field(min_length=1, max_length=70)
    script: str = Field(min_length=1, max_length=1400)
    format: Literal["portrait", "landscape"]
    recipe: Literal["jpg", "tour", "graphic", "animation"]
    voice_preset: str | None = Field(default=None, max_length=30)


@app.get("/api/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"ok": True}


@app.post("/api/login")
def login(data: Login, response: Response):
    expected = config_secret("ADMIN_PASSWORD")
    if len(expected) < 16:
        raise HTTPException(503, "Set ADMIN_PASSWORD to at least 16 characters")
    if not secrets.compare_digest(data.password.encode(), expected.encode()):
        raise HTTPException(401, "Invalid password")
    payload = f"{int(time.time()) + 8 * 3600}-{secrets.token_hex(16)}"
    response.set_cookie(cookie_name, payload + "." + signature(payload), httponly=True,
                        secure=os.getenv("COOKIE_SECURE", "1") != "0", samesite="strict", max_age=28800)
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(cookie_name)
    return {"ok": True}


def get_profile(key):
    item = profile_map().get(key)
    if not item:
        raise HTTPException(404, "Business profile not found")
    return item


@app.get("/api/studio", dependencies=[Depends(protect)])
def studio(profile: str | None = None):
    available = public_profiles()
    profile = profile or next(iter(available))
    selected = get_profile(profile)
    from .publish import PLATFORMS
    publish_platforms = [platform for platform in PLATFORMS if platform in selected.get("credentials", {})]
    with engine.connect() as conn:
        snapshot = conn.execute(text("SELECT data,updated_at FROM catalog WHERE profile=:profile"), {"profile": profile}).mappings().first()
        jobs = conn.execute(text("""
            SELECT j.*, c.title, c.locale, c.format, c.slug, c.url, c.script, c.description, c.cta, c.recipe, c.branding->>'voice_preset' AS voice_preset
            FROM jobs j LEFT JOIN content c ON c.id=j.content_id WHERE j.profile=:profile ORDER BY j.created_at DESC LIMIT 100
        """), {"profile": profile}).mappings()
        publications = conn.execute(text("""
            SELECT p.id,p.job_id,p.platform,p.state,p.remote_id,p.error
            FROM publications p JOIN jobs j ON j.id=p.job_id WHERE j.profile=:profile
            ORDER BY p.created_at DESC LIMIT 200
        """), {"profile": profile}).mappings()
        automation = conn.execute(text("""
            SELECT enabled, next_run, status FROM campaign_automation WHERE profile=:profile
        """), {"profile": profile}).mappings().first()
        fallback = {"data": {"tools": [], "languages": selected.get("languages", [])}, "updated_at": None}
        return {"profiles": available, "profile": profile, "catalog": dict(snapshot) if snapshot else fallback,
                "jobs": [dict(job) for job in jobs], "publish_platforms": publish_platforms,
                "publications": [dict(publication) for publication in publications],
                "automation": dict(automation) if automation else None, "voices": voice_options()}


@app.post("/api/discovery", status_code=202, dependencies=[Depends(protect)])
def discovery(profile: str = "pdftool4u"):
    if get_profile(profile)["discovery"] == "manual":
        raise HTTPException(409, "This profile uses manually configured languages")
    with engine.begin() as conn:
        enqueue_discovery(conn, profile)
    return {"queued": True}


@app.post("/api/content", status_code=202, dependencies=[Depends(protect)])
def content(data: Content):
    lines = [line.strip() for line in data.script.splitlines() if line.strip()]
    if not data.title.strip() or not data.cta.strip():
        raise HTTPException(422, "Title and call to action are required")
    if not 1 <= len(lines) <= 12 or any(len(line) > 125 for line in lines):
        raise HTTPException(422, "Use 1–12 narration lines of up to 125 characters each")
    profile = get_profile(data.profile)
    preset = select_voice(data.voice_preset, data.locale, data.recipe)
    if data.recipe == "jpg" and (data.slug != "jpg-to-pdf" or profile["discovery"] != "pdf-tools"):
        raise HTTPException(422, "The JPG conversion recipe requires JPG to PDF")
    with engine.begin() as conn:
        catalog = conn.execute(text("SELECT data FROM catalog WHERE profile=:profile"), {"profile": data.profile}).scalar()
        tool = next((tool for tool in (catalog or {}).get("tools", []) if tool["slug"] == data.slug), None)
        if data.recipe in {"graphic", "animation"}:
            supported = set((catalog or {}).get("languages", [])) | set(profile.get("languages", []))
            if data.recipe == "animation":
                supported.add("en")
            if data.locale not in supported:
                raise HTTPException(422, "Select a configured or discovered language")
            url = ""
        else:
            if not tool or data.locale not in tool["variants"]:
                raise HTTPException(422, "Select a discovered tool and locale")
            url = tool["variants"][data.locale]
        item_id, job_id = enqueue_render(conn, {**data.model_dump(), "voice_preset": preset}, profile, url, lines, render_queue)
    return {"id": job_id, "content_id": item_id}


@app.post("/api/jobs/{job_id}/retry", dependencies=[Depends(protect)])
def retry(job_id: UUID):
    with engine.begin() as conn:
        result = conn.execute(text("""
            UPDATE jobs SET state='queued', attempts=0, available_at=now(), error=NULL, stage=NULL
            WHERE id=:id AND state='failed'
            AND (kind<>'discover' OR NOT EXISTS (
                SELECT 1 FROM jobs AS active WHERE active.kind='discover' AND active.profile=jobs.profile AND state IN ('queued','running')
            ))
        """), {"id": job_id})
        if not result.rowcount:
            raise HTTPException(409, "Job cannot be retried in its current state")
    return {"ok": True}


@app.post("/api/jobs/{job_id}/approve", dependencies=[Depends(protect)])
def approve(job_id: UUID):
    with engine.begin() as conn:
        result = conn.execute(text("""
            UPDATE jobs SET approved_at=COALESCE(approved_at,now())
            WHERE id=:id AND kind='render' AND state='succeeded' AND dismissed_at IS NULL
        """), {"id": job_id})
        if not result.rowcount:
            raise HTTPException(409, "A completed render is required for approval")
        queued = auto_publish(conn, job_id)
    return {"ok": True, "queued": queued}


def auto_publish(conn, job_id):
    """Queue every configured destination when the profile sets "auto_publish": true."""
    from .publish import PLATFORMS, asset_root
    job = conn.execute(text("""
        SELECT jobs.profile, content.format FROM jobs JOIN content ON content.id=jobs.content_id WHERE jobs.id=:id
    """), {"id": job_id}).mappings().first()
    profile = get_profile(job["profile"])
    if not profile.get("auto_publish"):
        return []
    queued = []
    for platform in PLATFORMS:
        if platform not in profile.get("credentials", {}):
            continue
        if platform == "instagram" and job["format"] != "portrait":
            continue
        filename = "pin.png" if platform == "pinterest" else "campaign.mp4"
        if not (asset_root() / str(job_id) / filename).is_file():
            continue
        if conn.execute(text("""
            INSERT INTO publications (id, job_id, platform) VALUES (:id,:job,:platform)
            ON CONFLICT (job_id, platform) DO NOTHING RETURNING id
        """), {"id": uuid4(), "job": job_id, "platform": platform}).scalar():
            queued.append(platform)
    return queued


@app.get("/api/jobs/{job_id}/files/{kind}", dependencies=[Depends(protect)])
def artifact(job_id: UUID, kind: str):
    from pathlib import Path
    artifact_root = Path(os.getenv("ARTIFACTS_DIR", "/data")).resolve()
    with engine.connect() as conn:
        state = conn.execute(text("SELECT state FROM jobs WHERE id=:id"), {"id": job_id}).scalar()
    if state != "succeeded" or kind not in files:
        raise HTTPException(404, "Artifact unavailable")
    name, media_type = files[kind]
    path = artifact_root / str(job_id) / name
    if not path.is_file():
        raise HTTPException(404, "Artifact unavailable")
    return FileResponse(path, media_type=media_type, filename=name, content_disposition_type="inline")


class PageAudit(BaseModel):
    profile: str
    slug: str
    locale: str


class DraftInput(BaseModel):
    profile: str
    kind: Literal["blog", "community", "outreach"]
    locale: str = Field(min_length=2, max_length=35)
    title: str = Field(min_length=1, max_length=90)
    body: str = Field(min_length=1, max_length=18000)


class GenerateInput(BaseModel):
    profile: str
    kind: Literal["blog", "community", "outreach", "video", "story"]
    locale: str = Field(min_length=2, max_length=35)
    brief: str = Field(min_length=5, max_length=3000)
    source: str = Field(default="", max_length=10000)


@app.post("/api/audit", dependencies=[Depends(protect)])
def audit(data: PageAudit):
    import httpx
    from .editorial import page_audit
    get_profile(data.profile)
    with engine.connect() as conn:
        catalog = conn.execute(text("SELECT data FROM catalog WHERE profile=:profile"),
                               {"profile": data.profile}).scalar()
    url = next((tool["variants"].get(data.locale) for tool in (catalog or {}).get("tools", [])
                if tool["slug"] == data.slug), None)
    if not url:
        raise HTTPException(422, "Select a discovered website page and language")
    try:
        return page_audit(url, data.locale)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "The page could not be audited") from exc


@app.post("/api/generate", dependencies=[Depends(protect)])
def generate_draft(data: GenerateInput):
    import httpx
    from .editorial import generate
    profile = get_profile(data.profile)
    try:
        return generate(data.kind, data.locale, data.brief, data.source, profile)
    except LookupError as exc:
        raise HTTPException(503, "Configure a local or remote LLM to enable generation") from exc
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(502, "The provider could not return a valid draft") from exc


@app.get("/api/drafts", dependencies=[Depends(protect)])
def list_drafts(profile: str):
    get_profile(profile)
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(text("""
            SELECT * FROM drafts WHERE profile=:profile ORDER BY created_at DESC LIMIT 50
        """), {"profile": profile}).mappings()]


@app.post("/api/drafts", status_code=201, dependencies=[Depends(protect)])
def save_draft(data: DraftInput):
    get_profile(data.profile)
    if not data.body.strip() or not data.title.strip():
        raise HTTPException(422, "Title and draft text are required")
    identifier = uuid4()
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO drafts (id, profile, kind, locale, title, body) VALUES (:id,:profile,:kind,:locale,:title,:body)
        """), {"id": identifier, **data.model_dump()})
    return {"id": identifier}


@app.post("/api/drafts/{identifier}/approve", dependencies=[Depends(protect)])
def approve_draft(identifier: UUID):
    with engine.begin() as conn:
        result = conn.execute(text("""
            UPDATE drafts SET approved_at=COALESCE(approved_at,now()) WHERE id=:id
        """), {"id": identifier})
        if not result.rowcount:
            raise HTTPException(404, "Draft not found")
    return {"ok": True}


@app.get("/api/drafts/{identifier}/export", dependencies=[Depends(protect)])
def export_draft(identifier: UUID):
    with engine.connect() as conn:
        draft = conn.execute(text("SELECT title,body FROM drafts WHERE id=:id AND approved_at IS NOT NULL"),
                             {"id": identifier}).mappings().first()
    if not draft:
        raise HTTPException(404, "Approved draft not found")
    return Response(f"{draft['title']}\n\n{draft['body']}\n", media_type="text/plain",
                    headers={"Content-Disposition": 'attachment; filename="approved-draft.txt"'})


class ResearchInput(BaseModel):
    profile: str
    query: str = Field(min_length=3, max_length=200)
    country: str = Field(default="US", pattern=r"^[A-Z]{2}$")


@app.post("/api/research", dependencies=[Depends(protect)])
def research(data: ResearchInput):
    import httpx
    from .metrics import research as web_research
    profile = get_profile(data.profile)
    try:
        return web_research(profile, data.query, data.country)
    except FileNotFoundError as exc:
        raise HTTPException(503, "Search credentials file is unavailable") from exc
    except LookupError as exc:
        raise HTTPException(503, "Configure a Brave Search API key for this profile") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Search provider did not complete this request") from exc


@app.get("/api/analytics", dependencies=[Depends(protect)])
def performance(profile: str, days: int = 28):
    if days not in {28, 90, 365}:
        raise HTTPException(422, "Use a 28, 90 or 365 day window")
    import httpx
    from .metrics import analytics
    try:
        return analytics(get_profile(profile), days)
    except (FileNotFoundError, LookupError) as exc:
        raise HTTPException(503, "Configure Google Analytics or Search Console for this profile") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "The analytics provider did not return a report") from exc


class PublishInput(BaseModel):
    platform: Literal["youtube", "facebook", "instagram", "pinterest"]


@app.post("/api/jobs/{job_id}/publish", status_code=202, dependencies=[Depends(protect)])
def enqueue_publication(job_id: UUID, data: PublishInput):
    from .publish import asset_root
    with engine.begin() as conn:
        job = conn.execute(text("""
            SELECT jobs.profile, content.format FROM jobs JOIN content ON content.id=jobs.content_id
            WHERE jobs.id=:id AND state='succeeded' AND approved_at IS NOT NULL FOR UPDATE OF jobs
        """), {"id": job_id}).mappings().first()
        if not job:
            raise HTTPException(409, "Approve a completed video before publishing")
        profile = get_profile(job["profile"])
        if data.platform not in profile.get("credentials", {}):
            raise HTTPException(409, "Configure publishing credentials for this profile")
        if data.platform == "instagram" and job["format"] != "portrait":
            raise HTTPException(422, "Choose a vertical render for Instagram Reels")
        filename = "pin.png" if data.platform == "pinterest" else "campaign.mp4"
        if not (asset_root() / str(job_id) / filename).is_file():
            raise HTTPException(409, "Required publication asset is missing")
        result = conn.execute(text("""
            INSERT INTO publications (id, job_id, platform) VALUES (:id,:job,:platform)
            ON CONFLICT (job_id, platform) DO NOTHING RETURNING id
        """), {"id": uuid4(), "job": job_id, "platform": data.platform}).scalar()
        if not result:
            raise HTTPException(409, "This destination already has a publication record")
    return {"id": result}


@app.get("/api/public/media/{job_id}")
def shared_media(job_id: UUID, expiry: int, signature: str = ""):
    from .publish import asset_root, file_token
    key = config_secret("MEDIA_SHARE_SECRET")
    if len(key) < 32 or not time.time() < expiry <= time.time() + 900 or not re.fullmatch(r"[a-f0-9]{64}", signature):
        raise HTTPException(404, "Media unavailable")
    if not hmac.compare_digest(file_token(job_id, expiry, key), signature):
        raise HTTPException(404, "Media unavailable")
    with engine.connect() as conn:
        approved = conn.execute(text("""
            SELECT 1 FROM jobs WHERE id=:id AND state='succeeded' AND approved_at IS NOT NULL
        """), {"id": job_id}).scalar()
    file = asset_root() / str(job_id) / "campaign.mp4"
    if not approved or not file.is_file():
        raise HTTPException(404, "Media unavailable")
    return FileResponse(file, media_type="video/mp4")


class AutomationInput(BaseModel):
    profile: str
    enabled: bool


@app.post("/api/automation", dependencies=[Depends(protect)])
def update_automation(data: AutomationInput):
    profile = get_profile(data.profile)
    if profile["discovery"] == "manual":
        raise HTTPException(422, "Automatic campaigns need a website catalog")
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO campaign_automation (profile,enabled) VALUES (:profile,:enabled)
            ON CONFLICT (profile) DO UPDATE SET enabled=excluded.enabled,
                next_run=now(),status='waiting'
            WHERE campaign_automation.enabled IS DISTINCT FROM excluded.enabled
        """), data.model_dump())
    return {"ok": True}


@app.post("/api/jobs/{job_id}/dismiss", dependencies=[Depends(protect)])
def dismiss_automatic_campaign(job_id: UUID):
    with engine.begin() as conn:
        changed = conn.execute(text("""
            UPDATE jobs SET dismissed_at=COALESCE(dismissed_at,now())
            WHERE id=:id AND automated AND state='succeeded' AND approved_at IS NULL
            RETURNING id
        """), {"id": job_id}).scalar()
    if changed is None:
        raise HTTPException(409, "Only an unapproved automatic render can be dismissed")
    return {"ok": True}


class SearchImportInput(BaseModel):
    profile: str
    csv: str = Field(min_length=1, max_length=1_000_000)


@app.get("/api/search-imports", dependencies=[Depends(protect)])
def search_import_summary(profile: str):
    get_profile(profile)
    with engine.connect() as conn:
        results = conn.execute(text("""
            SELECT kind, imported_at, jsonb_array_length(rows) AS row_count
            FROM search_imports WHERE profile=:profile ORDER BY kind
        """), {"profile": profile}).mappings().all()
    return [dict(row) for row in results]


@app.post("/api/search-imports", dependencies=[Depends(protect)])
def import_search_export(data: SearchImportInput):
    from .search_imports import parse_export
    get_profile(data.profile)
    try:
        kind, rows = parse_export(data.csv)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    with engine.begin() as conn:
        result = conn.execute(text("""
            INSERT INTO search_imports (profile,kind,rows) VALUES (:profile,:kind,CAST(:rows AS jsonb))
            ON CONFLICT (profile,kind) DO UPDATE SET rows=excluded.rows, imported_at=now()
            RETURNING kind, imported_at, jsonb_array_length(rows) AS row_count
        """), {"profile": data.profile, "kind": kind, "rows": json.dumps(rows)}).mappings().one()
    return dict(result)


class VoiceSelection(BaseModel):
    voice_preset: str | None = Field(default=None, max_length=30)


def select_voice(preset, locale, recipe):
    if not preset and recipe == "animation" and language(locale) == "en":
        preset = "english-clone"
    if preset and (preset not in PRESETS or language(locale) not in PRESETS[preset][1]):
        raise HTTPException(422, "The selected voice does not support the campaign language")
    return preset or None


@app.post("/api/jobs/{job_id}/rerender", status_code=202, dependencies=[Depends(protect)])
def rerender_campaign(job_id: UUID, data: VoiceSelection | None = None):
    with engine.begin() as conn:
        campaign = conn.execute(text("""
            SELECT c.profile,c.slug,c.locale,c.url,c.title,c.description,c.cta,c.script,c.format,c.recipe,c.branding->>'voice_preset' AS voice_preset
            FROM jobs j JOIN content c ON c.id=j.content_id
            WHERE j.id=:id AND j.kind='render' AND j.state='succeeded' FOR UPDATE OF j
        """), {"id": job_id}).mappings().first()
        if campaign is None:
            raise HTTPException(409, "Only a completed campaign can be re-rendered")
        campaign = dict(campaign)
        requested = data.voice_preset if data else campaign["voice_preset"]
        campaign["voice_preset"] = select_voice(requested, campaign["locale"], campaign["recipe"])
        duplicate = conn.execute(text("""
            SELECT j.id FROM jobs j JOIN content c ON c.id=j.content_id
            WHERE j.profile=:profile AND j.kind='render' AND j.state IN ('queued','running')
                AND c.slug=:slug AND c.locale=:locale AND c.format=:format AND c.recipe=:recipe
                AND c.url=:url AND c.title=:title AND c.description=:description AND c.cta=:cta AND c.script=:script
                AND c.branding->>'voice_preset' IS NOT DISTINCT FROM :voice_preset
            LIMIT 1
        """), dict(campaign)).scalar()
        if duplicate is not None:
            return {"id": duplicate}
        profile = get_profile(campaign["profile"])
        _, fresh_job = enqueue_render(conn, dict(campaign), profile, campaign["url"],
                                      campaign["script"].splitlines(), render_queue)
    return {"id": fresh_job}
