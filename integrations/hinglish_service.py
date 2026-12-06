"""Private GPU service for the separately installed voice-clone-hinglish repository."""
import os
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
            source.write_text(body.input, encoding="utf-8")
            subprocess.run(
                [sys.executable, str(repo / "say.py"), "-f", str(source), "-o", str(target),
                 "--lang", language, "--style", body.style],
                cwd=repo, check=True, timeout=52, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if target.stat().st_size > 12_000_000:
                raise HTTPException(502, "Voice output exceeded the size limit")
            return Response(target.read_bytes(), media_type="audio/mpeg")
    except (subprocess.SubprocessError, OSError) as exc:
        raise HTTPException(502, "Voice generation did not complete") from exc
    finally:
        gate.release()
