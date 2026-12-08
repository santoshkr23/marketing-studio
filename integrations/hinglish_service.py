"""Private GPU service for the separately installed voice-clone-hinglish repository."""
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
gate = threading.Lock()
# Same emotion defaults as say.py in voice-clone-hinglish.
EXAGGERATION = {"calm": 0.45, "reel": 0.7, "question": 0.55, "excited": 0.8, "soft": 0.35,
                "clear": 0.4, "english": 0.5, "outro": 0.6}
_model = None


def warm_model():
    """Load Chatterbox once and keep it in memory (HINGLISH_WARM=1).

    Loading the model per request takes longer than the studio's request budget on
    small GPUs, so a warm service is needed for real use."""
    global _model
    if _model is None:
        repo = Path(os.getenv("HINGLISH_REPO", "/content/voice")).resolve()
        os.environ.setdefault("HF_HOME", str(repo / "hf_cache"))
        import torch
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        _model = ChatterboxMultilingualTTS.from_pretrained(
            device="cuda" if torch.cuda.is_available() else "cpu")
    return _model


@app.on_event("startup")
def preload():
    if os.getenv("HINGLISH_WARM") == "1":
        warm_model()


def synthesize_warm(text, language, style, repo, target):
    import torch
    import torchaudio
    model = warm_model()
    parts = [s.strip() for s in re.split(r"(?<=[।.?!])\s+|\n+", text) if s.strip()]
    chunks = []
    for part in parts:
        wav = model.generate(part, language_id=language, audio_prompt_path=str(repo / "refs" / f"{style}.wav"),
                             exaggeration=EXAGGERATION[style], cfg_weight=0.5, temperature=0.8)
        chunks += [wav.cpu(), torch.zeros(1, int(model.sr * 0.35))]
    raw = target.with_suffix(".wav")
    torchaudio.save(str(raw), torch.cat(chunks[:-1], dim=-1), model.sr)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af",
                    "highpass=f=70,deesser=i=0.3,loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000",
                    "-c:a", "libmp3lame", "-b:a", "192k", str(target)], check=True, timeout=30)


Styles = Literal["calm", "reel", "question", "excited", "soft", "clear", "english", "outro"]


class Speech(BaseModel):
    input: str = Field(min_length=1, max_length=125)
    language: str
    style: Styles = "clear"


@app.post("/v1/audio/speech")
def speech(body: Speech, authorization: str = Header(default="")):
    expected = os.environ["HINGLISH_API_KEY"]
    if len(expected) < 32 or not secrets.compare_digest(authorization.encode(), ("Bearer " + expected).encode()):
        raise HTTPException(401, "Invalid service token")
    language = body.language.split("-")[0].lower()
    if language not in {"hi", "en"}:
        raise HTTPException(422, "This integration supports Hindi, Hinglish and English")
    if language == "hi" and body.style == "english":
        raise HTTPException(422, "Choose a Hindi-compatible voice style")
    if not gate.acquire(blocking=False):
        raise HTTPException(503, "Voice worker is processing another request", headers={"Retry-After": "30"})
    try:
        repo = Path(os.getenv("HINGLISH_REPO", "/content/voice")).resolve()
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / "script.txt", Path(directory) / "narration.mp3"
            if os.getenv("HINGLISH_WARM") == "1":
                synthesize_warm(body.input, language, body.style, repo, target)
                return Response(target.read_bytes(), media_type="audio/mpeg")
            source.write_text(body.input, encoding="utf-8")
            subprocess.run(
                [sys.executable, str(repo / "say.py"), "-f", str(source), "-o", str(target),
                 "--lang", language, "--style", body.style],
                cwd=repo, check=True, timeout=52, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if target.stat().st_size > 12_000_000:
                raise HTTPException(502, "Voice output exceeded the size limit")
            return Response(target.read_bytes(), media_type="audio/mpeg")
    except (subprocess.SubprocessError, OSError, RuntimeError) as exc:
        raise HTTPException(502, "Voice generation did not complete") from exc
    finally:
        gate.release()
