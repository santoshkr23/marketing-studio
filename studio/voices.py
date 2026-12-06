import hashlib
import os
import tempfile
from pathlib import Path

import httpx


class VoiceConfigurationError(ValueError):
    """A voice cannot run with the configured provider settings."""


PRESETS = {
    "english-clone": ("Cloned English", ("en",), {"tts_provider": "hinglish", "voice_style": "english"}),
    "hinglish-clone": ("Cloned Hinglish", ("hi",), {"tts_provider": "hinglish", "voice_style": "reel"}),
    "english-piper": ("English · Piper", ("en",), {"tts_provider": "piper"}),
    "japanese-voicevox": ("Japanese · VOICEVOX", ("ja",), {"tts_provider": "voicevox"}),
}

PIPER_BASE = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/b9110752e0ab85cfcf6fc4606b9a08df4c5c1c25/"
    "en/en_US/ljspeech/medium/"
)
PIPER_FILES = {
    "en_US-ljspeech-medium.onnx": (63531379, "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22"),
    "en_US-ljspeech-medium.onnx.json": (4972, "141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860"),
}


def language(locale):
    return locale.lower().split("-")[0]


def voice_options():
    return [{"id": key, "label": label, "languages": languages}
            for key, (label, languages, _) in PRESETS.items()]


def voice_settings(branding, locale):
    overrides = branding.get("voice_overrides", {})
    settings = {**branding, **overrides.get(locale.lower(), overrides.get(language(locale), {}))}
    if preset := branding.get("voice_preset"):
        if preset not in PRESETS or language(locale) not in PRESETS[preset][1]:
            raise VoiceConfigurationError("The selected voice does not support the campaign language.")
        settings.update(PRESETS[preset][2])
    return settings


def piper_model(cache):
    cache.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=35, follow_redirects=True) as client:
        for name, (size, checksum) in PIPER_FILES.items():
            target = cache / name
            if target.is_file() and target.stat().st_size == size:
                with target.open("rb") as existing:
                    if hashlib.file_digest(existing, "sha256").hexdigest() == checksum:
                        continue
            digest = hashlib.sha256()
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=cache, delete=False) as out:
                    temporary = Path(out.name)
                    with client.stream("GET", PIPER_BASE + name) as reply:
                        reply.raise_for_status()
                        total = 0
                        for chunk in reply.iter_bytes():
                            total += len(chunk)
                            if total > size:
                                raise ValueError("Unexpected Piper voice model size.")
                            digest.update(chunk)
                            out.write(chunk)
                if total != size or digest.hexdigest() != checksum:
                    raise ValueError("Piper voice model checksum did not match.")
                temporary.replace(target)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
    return cache / next(iter(PIPER_FILES))


def japanese_speech(script, destination):
    url = os.getenv("VOICEVOX_BASE_URL", "").rstrip("/")
    if not url:
        raise VoiceConfigurationError("Start the VOICEVOX Japanese voice service and set VOICEVOX_BASE_URL.")
    with httpx.Client(timeout=55) as client:
        query = client.post(url + "/audio_query", params={"speaker": 2, "text": script})
        query.raise_for_status()
        with client.stream("POST", url + "/synthesis", params={"speaker": 2}, json=query.json()) as reply:
            reply.raise_for_status()
            total = 0
            with destination.open("wb") as out:
                for chunk in reply.iter_bytes():
                    total += len(chunk)
                    if total > 12_000_000:
                        raise ValueError("Japanese voice output exceeded the expected size.")
                    out.write(chunk)
