import json
import os
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from studio.api import app
from studio.db import engine, migrate
from studio.media import VoiceConfigurationError, speak, voice_settings


def test_selected_english_clone_uses_english_reference(monkeypatch, tmp_path):
    original = httpx.Client
    monkeypatch.setenv("HINGLISH_BASE_URL", "https://voice.example/v1")
    monkeypatch.setenv("HINGLISH_API_KEY", "example-private-key")
    branding = {"tts_provider": "espeak", "voice_overrides": {
        "en": {"tts_provider": "hinglish", "voice_style": "english"},
    }}
    assert voice_settings(branding, "es")["tts_provider"] == "espeak"

    def request(req):
        assert str(req.url) == "https://voice.example/v1/audio/speech"
        assert req.headers["authorization"] == "Bearer example-private-key"
        body = json.loads(req.content)
        assert body["input"] == "Make a PDF from your photo."
        assert body["language"] == "en-US"
        assert body["style"] == "english"
        return httpx.Response(200, content=b"test-audio")

    monkeypatch.setattr("studio.media.httpx.Client", lambda **kwargs: original(transport=httpx.MockTransport(request), **kwargs))
    monkeypatch.setattr("studio.media.ffmpeg", lambda *args: None)
    speak("Make a PDF from your photo.", "en-US", tmp_path / "output.wav", tmp_path, branding)
    assert (tmp_path / "speech.raw").read_bytes() == b"test-audio"
    monkeypatch.delenv("HINGLISH_API_KEY")
    with pytest.raises(VoiceConfigurationError, match="HINGLISH_API_KEY"):
        speak("Make a PDF from your photo.", "en", tmp_path / "output.wav", tmp_path, branding)


@pytest.mark.skipif(os.getenv("TEST_AUTOMATION_DB") != "1", reason="Requires PostgreSQL DATABASE_URL")
def test_rerender_uses_current_voice_and_keeps_old_review(monkeypatch):
    migrate()
    profile = "test-rerender-" + uuid4().hex[:8]
    profiles = {profile: {"name": "Test", "languages": ["en"]}}
    monkeypatch.setenv("STUDIO_PROFILES_JSON", json.dumps(profiles))
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-rerender-password")
    monkeypatch.setenv("SESSION_SECRET", "test-rerender-session-secret-longer-than-32")
    client = TestClient(app)
    try:
        client.post("/api/login", json={"password": "test-rerender-password"}).raise_for_status()
        campaign = client.post("/api/content", json={
            "profile": profile, "slug": "intro", "locale": "en", "title": "Intro", "cta": "Try this",
            "script": "Welcome to the tool.", "format": "portrait", "recipe": "graphic",
        }).raise_for_status().json()
        original = campaign["id"]
        with engine.begin() as conn:
            conn.execute(text("UPDATE jobs SET state='succeeded',approved_at=now() WHERE id=:id"), {"id": original})
        profiles[profile]["voice_overrides"] = {"en": {"tts_provider": "hinglish", "voice_style": "english"}}
        monkeypatch.setenv("STUDIO_PROFILES_JSON", json.dumps(profiles))
        path = f"/api/jobs/{original}/rerender"
        new = client.post(path, json={}).raise_for_status().json()["id"]
        assert new != original
        assert client.post(path, json={}).raise_for_status().json()["id"] == new

        with engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT jobs.id,jobs.approved_at,content.branding FROM jobs JOIN content ON content.id=jobs.content_id
                WHERE jobs.profile=:profile
            """), {"profile": profile}).mappings().all()
        before, after = ({str(row["id"]): row for row in rows}[key] for key in (original, new))
        assert before["approved_at"] is not None
        assert after["approved_at"] is None
        assert after["branding"]["voice_overrides"] == profiles[profile]["voice_overrides"]
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM jobs WHERE profile=:profile"), {"profile": profile})
            conn.execute(text("DELETE FROM content WHERE profile=:profile"), {"profile": profile})


def test_story_voice_defaults_to_clone_and_rejects_incompatible_presets():
    from fastapi import HTTPException

    from studio.api import select_voice

    assert select_voice(None, "en-US", "animation") == "english-clone"
    assert select_voice("english-piper", "en", "animation") == "english-piper"
    assert select_voice("japanese-voicevox", "ja", "tour") == "japanese-voicevox"
    with pytest.raises(HTTPException) as error:
        select_voice("japanese-voicevox", "en", "animation")
    assert error.value.status_code == 422


def test_voicevox_passes_japanese_text_and_synthesizes_selected_voice(monkeypatch, tmp_path):
    from studio.voices import japanese_speech

    original = httpx.Client
    monkeypatch.setenv("VOICEVOX_BASE_URL", "http://voicevox:50021")
    calls = []

    def request(req):
        calls.append(req.url.path)
        assert req.url.params["speaker"] == "2"
        if req.url.path == "/audio_query":
            assert req.url.params["text"] == "写真をPDFに変換します。"
            return httpx.Response(200, json={"speedScale": 1})
        assert json.loads(req.content) == {"speedScale": 1}
        return httpx.Response(200, content=b"test-japanese-audio")

    monkeypatch.setattr("studio.voices.httpx.Client",
                        lambda **kwargs: original(transport=httpx.MockTransport(request), **kwargs))
    destination = tmp_path / "voice.wav"
    japanese_speech("写真をPDFに変換します。", destination)
    assert calls == ["/audio_query", "/synthesis"]
    assert destination.read_bytes() == b"test-japanese-audio"
