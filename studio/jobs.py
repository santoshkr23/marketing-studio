import json
import logging
import os
from uuid import uuid4

from celery import Celery
from sqlalchemy import text

from .db import engine
from .profiles import profile_map

log = logging.getLogger(__name__)
app = Celery("studio", broker=os.getenv("BROKER_URL", "redis://localhost:6379/0"))
render_queue = os.getenv("RENDER_QUEUE", "render")
app.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    task_serializer="json",
    accept_content=["json"],
    beat_schedule={
        "management": {"task": "studio.drain", "schedule": 5.0, "args": ["control"],
                       "options": {"queue": "control", "expires": 10}},
        "video": {"task": "studio.drain", "schedule": 10.0, "args": [render_queue],
                  "options": {"queue": render_queue, "expires": 15}},
        "publish": {"task": "studio.publish_one", "schedule": 20.0,
                    "options": {"queue": "control", "expires": 25}},
        "automatic_campaigns": {"task": "studio.schedule_campaigns", "schedule": 30.0,
                                "options": {"queue": "control", "expires": 35}},
        "discover": {"task": "studio.schedule_discovery", "schedule": 86400.0,
                     "options": {"queue": "control", "expires": 3600}},
    },
)


def enqueue_discovery(conn, profile):
    conn.execute(text("""
        INSERT INTO jobs (id, kind, queue, profile) VALUES (:id, 'discover', 'control', :profile)
        ON CONFLICT DO NOTHING
    """), {"id": uuid4(), "profile": profile})


@app.task(name="studio.schedule_discovery")
def schedule_discovery():
    with engine.begin() as conn:
        for key, profile in profile_map().items():
            if profile["discovery"] != "manual":
                enqueue_discovery(conn, key)


def claim(queue):
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE jobs SET state = CASE WHEN attempts < 3 THEN 'queued' ELSE 'failed' END,
                error = 'Worker lease expired', lease_until = NULL
            WHERE queue=:queue AND state='running' AND lease_until < now()
        """), {"queue": queue})
        return conn.execute(text("""
            WITH next_job AS (
                SELECT id FROM jobs WHERE queue=:queue AND state='queued'
                AND available_at <= now() ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            UPDATE jobs SET state='running', attempts=attempts+1, stage='starting',
                lease_until=now() + interval '30 minutes'
            FROM next_job WHERE jobs.id=next_job.id RETURNING jobs.*
        """), {"queue": queue}).mappings().first()


@app.task(name="studio.drain", time_limit=1680, soft_time_limit=1640)
def drain(queue):
    job = claim(queue)
    if job is None:
        return
    job_id = job["id"]

    def stage(name):
        with engine.begin() as conn:
            conn.execute(text("UPDATE jobs SET stage=:stage WHERE id=:id"), {"stage": name, "id": job_id})

    try:
        if job["kind"] == "discover":
            from .discovery import discover_profile
            stage("discovering")
            catalog = discover_profile(profile_map()[job["profile"]])
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO catalog (profile,data) VALUES (:profile,CAST(:data AS jsonb))
                    ON CONFLICT (profile) DO UPDATE SET data=excluded.data, updated_at=now()
                """), {"data": json.dumps(catalog), "profile": job["profile"]})
        else:
            from .media import render
            with engine.connect() as conn:
                item = conn.execute(text("SELECT * FROM content WHERE id=:id"),
                                    {"id": job["content_id"]}).mappings().one()
            render(item, job_id, stage)
    except Exception as exc:
        # Provider response bodies and subprocess output can contain private content.
        log.error("Job %s on %s failed (%s)", job_id, queue, type(exc).__name__)
        if os.getenv("STUDIO_DEBUG") == "1":
            log.exception("Job traceback")
        from .voices import VoiceConfigurationError
        error = str(exc) if isinstance(exc, VoiceConfigurationError) else f"{type(exc).__name__}. See worker logs for stage diagnostics."
        with engine.begin() as conn:
            conn.execute(text("""
                UPDATE jobs SET state=CASE WHEN attempts < 3 THEN 'queued' ELSE 'failed' END,
                    error=:error, available_at=now()+attempts*interval '30 seconds', lease_until=NULL
                WHERE id=:id
            """), {"id": job_id, "error": error})
    else:
        with engine.begin() as conn:
            conn.execute(text("""
                UPDATE jobs SET state='succeeded', stage='complete', error=NULL, lease_until=NULL WHERE id=:id
            """), {"id": job_id})


@app.task(name="studio.publish_one", time_limit=720)
def publish_one():
    from .publish import send
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE publications SET state='needs_review',error='Worker stopped. Check destination before republishing.'
            WHERE state='publishing' AND started_at < now() - interval '15 minutes'
        """))
        row = conn.execute(text("""
            SELECT p.id, p.job_id, p.platform, j.profile, c.title, c.description, c.locale, c.url, c.slug, c.cta, c.format
            FROM publications p JOIN jobs j ON j.id=p.job_id JOIN content c ON j.content_id=c.id
            WHERE p.state='queued' AND j.state='succeeded' AND j.approved_at IS NOT NULL
            ORDER BY p.created_at LIMIT 1 FOR UPDATE OF p SKIP LOCKED
        """)).mappings().first()
        if row is None:
            return
        conn.execute(text("UPDATE publications SET state='publishing',started_at=now() WHERE id=:id"),
                     {"id": row["id"]})
    try:
        remote_id = send(row["platform"], row, profile_map()[row["profile"]])
    except Exception as exc:
        log.error("Publication %s failed (%s)", row["id"], type(exc).__name__)
        with engine.begin() as conn:
            conn.execute(text("UPDATE publications SET state='needs_review',error=:error WHERE id=:id"),
                         {"id": row["id"], "error": f"{type(exc).__name__}. Verify the destination before republishing."})
    else:
        with engine.begin() as conn:
            conn.execute(text("UPDATE publications SET state='succeeded',remote_id=:remote WHERE id=:id"),
                         {"id": row["id"], "remote": str(remote_id)})


@app.task(name="studio.schedule_campaigns", time_limit=25)
def schedule_campaigns():
    from .automation import plan
    for key, profile in profile_map().items():
        if profile["discovery"] != "manual":
            with engine.begin() as conn:
                plan(conn, key, profile, render_queue, enqueue_discovery)
