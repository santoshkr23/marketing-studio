import json
from uuid import uuid4

from sqlalchemy import text


def enqueue_render(conn, data, profile, url, lines, queue, *, automated=False):
    branding = {key: profile[key] for key in ("name", "website", "accent", "youtube", "tts_provider", "tts_voice", "voice_style", "voice_overrides") if key in profile}
    preset = data.get("voice_preset")
    if preset:
        branding["voice_preset"] = preset
    item_id, job_id = uuid4(), uuid4()
    conn.execute(text("""
        INSERT INTO content (id, slug, locale, url, title, description, cta, script, format, recipe, profile, branding)
        VALUES (:id,:slug,:locale,:url,:title,:description,:cta,:script,:format,:recipe,:profile,CAST(:branding AS jsonb))
    """), {**data, "id": item_id, "url": url, "branding": json.dumps(branding), "script": "\n".join(lines)})
    conn.execute(text("""
        INSERT INTO jobs (id, content_id, kind, queue, profile, automated) VALUES (:id,:content,'render',:queue,:profile,:automated)
    """), {"id": job_id, "content": item_id, "queue": queue, "profile": data["profile"], "automated": automated})
    return item_id, job_id
