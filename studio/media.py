from contextlib import nullcontext
from html import escape
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from .profiles import DEFAULT
from .voices import VoiceConfigurationError, japanese_speech, piper_model, voice_settings

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = Path(os.getenv("ARTIFACTS_DIR", "/data")).resolve()
CHROME = os.getenv("CHROMIUM_PATH", "/usr/bin/chromium")


def run(*args, cwd=None, timeout=60):
    subprocess.run(args, cwd=cwd, timeout=timeout, check=True, stdin=subprocess.DEVNULL)


def ffmpeg(*args):
    run("ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *args)


def speak(text, locale, destination, work, branding):
    branding = voice_settings(branding, locale)
    provider = branding.get("tts_provider", os.getenv("TTS_PROVIDER", "espeak"))
    source = work / "speech.txt"
    source.write_text(text, encoding="utf8")
    if provider == "espeak":
        voices = json.loads(os.getenv("TTS_VOICES") or '{"ms":"ms","id":"id","ja":"ja","ko":"ko","pt":"pt-br"}')
        run("espeak-ng", "-v", voices.get(locale, locale.lower()), "-s", "155", "-w", str(destination), "-f", str(source))
    elif provider == "flite" and locale == "en":
        run(
            "ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi",
            "-i", "flite=textfile=speech.txt:voice=slt", str(destination), cwd=work
        )
    elif provider == "piper":
        if locale.lower().split("-")[0] != "en":
            raise VoiceConfigurationError("This Piper voice supports English.")
        model = piper_model(ARTIFACTS / ".voices" / "piper-ljspeech")
        run(sys.executable, "-m", "piper", "-m", str(model), "-i", str(source), "-f", str(destination))
    elif provider == "voicevox":
        if locale.lower().split("-")[0] != "ja":
            raise VoiceConfigurationError("This VOICEVOX voice supports Japanese.")
        japanese_speech(text, destination)
    elif provider in {"openai-compatible", "hinglish"}:
        is_clone = provider == "hinglish"
        key = os.getenv("HINGLISH_API_KEY" if is_clone else "TTS_API_KEY")
        base = os.getenv("HINGLISH_BASE_URL" if is_clone else "TTS_BASE_URL", "").strip()
        if is_clone and (not base or not key):
            raise VoiceConfigurationError("Set HINGLISH_BASE_URL and HINGLISH_API_KEY to use the cloned voice.")
        if not base:
            raise VoiceConfigurationError("Set TTS_BASE_URL for the selected voice provider.")
        headers = {"Authorization": "Bearer " + key} if key else {}
        voices = json.loads(os.getenv("TTS_VOICES") or "{}")
        with httpx.Client(timeout=60) as client, client.stream(
            "POST", base.rstrip("/") + "/audio/speech",
            headers=headers, json={"model": os.getenv("TTS_MODEL", "tts-1"), "input": text,
                                   "voice": branding.get("tts_voice", voices.get(locale, os.getenv("TTS_VOICE", "alloy"))),
                                   "response_format": "wav", **({"language": locale, "style": branding.get("voice_style", "english" if locale.lower().split("-")[0] == "en" else "clear")} if is_clone else {})},
        ) as response:
            response.raise_for_status()
            raw = work / "speech.raw"
            size = 0
            with raw.open("wb") as out:
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > 12_000_000:
                        raise ValueError("Voice response exceeded 12 MB")
                    out.write(chunk)
        ffmpeg("-i", str(raw), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(destination))
    else:
        raise ValueError("Selected speech provider does not support this locale")


def voiceover(lines, locale, work, public, branding):
    cues, files = [], []
    minimum_cue = 2.6 if branding.get("demo_timing") else 0
    elapsed = 0.0
    for index, line in enumerate(lines):
        wav = work / f"voice-{index}.wav"
        speak(line, locale, wav, work, branding)
        normalized = work / f"line-{index}.wav"
        ffmpeg("-i", str(wav), "-af", f"apad=pad_dur=0.25,apad=whole_dur={minimum_cue}",
               "-ar", "48000", "-ac", "1", str(normalized))
        with wave.open(str(normalized)) as audio:
            duration = audio.getnframes() / audio.getframerate()
        if not 0.25 < duration <= 25:
            raise ValueError("Each narration line must be under 25 seconds")
        cues.append({"start": elapsed, "end": elapsed + duration, "text": line})
        elapsed += duration
        files.append(f"file '{normalized.name}'")
    if elapsed > 100:
        raise ValueError("Narration exceeds 100 seconds")
    concat = work / "concat.txt"
    concat.write_text("\n".join(files))
    ffmpeg("-f", "concat", "-safe", "1", "-i", str(concat),
           "-af", "highpass=f=70,loudnorm=I=-16:TP=-2:LRA=7", "-ar", "48000", str(public / "voice.wav"))
    return cues, elapsed


def sample_image(path):
    image = Image.new("RGB", (900, 650), "#faf6ff")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((60, 60, 840, 590), radius=35, fill="#e7d9ff")
    draw.polygon([(200, 500), (395, 220), (620, 500)], fill="#7952bd")
    draw.ellipse((590, 130, 735, 275), fill="#ff9c81")
    image.save(path)


def highlight(locator):
    locator.evaluate("""element => {
      element.animate([
        {outline: '3px solid #6847e8', outlineOffset: '3px'},
        {outline: '5px solid #a58cff', outlineOffset: '6px'},
        {outline: '3px solid #6847e8', outlineOffset: '3px'}
      ], {duration: 1000, iterations: 2});
    }""")


def capture(item, work, public, seconds, cues):
    site = urlsplit(item.get("branding", {}).get("website", DEFAULT["website"]))
    def is_site_url(url):
        parsed = urlsplit(url)
        return parsed.scheme == "https" and parsed.netloc == site.netloc and bool(site.netloc)
    if not is_site_url(item["url"]):
        raise ValueError("Unexpected capture origin")
    portrait = item["format"] == "portrait"
    viewport = {"width": 540, "height": 960} if portrait else {"width": 1280, "height": 720}
    domains = {site.netloc, "cdn.jsdelivr.net", "cdnjs.cloudflare.com", "fonts.googleapis.com",
               "fonts.gstatic.com"}
    relay = httpx.Client(timeout=15) if os.getenv("CAPTURE_CA_RELAY") == "1" else nullcontext()
    with relay as client, sync_playwright() as browser_api:
        proxy = os.getenv("CAPTURE_PROXY")
        browser = browser_api.chromium.launch(
            executable_path=CHROME, proxy={"server": proxy} if proxy else None,
            args=["--disable-dev-shm-usage"],
        )
        try:
            context = browser.new_context(
                locale=item["locale"], viewport=viewport, record_video_dir=work,
                record_video_size=viewport, service_workers="block", accept_downloads=True,
            )
            def guard(route):
                parsed = urlsplit(route.request.url)
                if (parsed.scheme == "https" and parsed.netloc in domains
                    and route.request.method in {"GET", "HEAD"}
                    and (not route.request.is_navigation_request() or is_site_url(route.request.url))):
                    if client is None:
                        route.continue_()
                        return
                    # Cloud proxy CA is already trusted by the verified system HTTP client.
                    try:
                        with client.stream(route.request.method, route.request.url) as upstream:
                            body = bytearray()
                            for chunk in upstream.iter_bytes():
                                body.extend(chunk)
                                if len(body) > 16_000_000:
                                    route.abort()
                                    return
                            headers = {key: value for key, value in upstream.headers.items()
                                       if key not in {"content-encoding", "content-length", "transfer-encoding", "set-cookie"}}
                            route.fulfill(status=upstream.status_code, headers=headers, body=bytes(body))
                    except httpx.HTTPError:
                        route.abort()
                else:
                    route.abort()
            context.route("**/*", guard)
            context.route_web_socket("**/*", lambda socket: socket.close())
            page_started = time.monotonic()
            page = context.new_page()
            page.set_default_timeout(12000)
            response = page.goto(item["url"], wait_until="domcontentloaded", timeout=25000)
            if not response or not response.ok:
                raise ValueError("Tool page returned an unsuccessful response")
            page.locator("h1").first.wait_for()
            if item["recipe"] == "jpg":
                page.locator("#drop").wait_for(timeout=25_000)
            else:
                page.wait_for_timeout(500)
            offset = max(0, time.monotonic() - page_started - 0.20)
            if item["recipe"] == "jpg":
                first_action = min(cues[1]["start"], seconds * 0.35) if len(cues) > 1 else seconds * 0.20
                conversion = min(cues[2]["start"], seconds * 0.62) if len(cues) > 2 else seconds * 0.50
                select = page.locator("#drop button").first
                highlight(select)
                page.wait_for_timeout(int(first_action * 1000))
                image = work / "sample.jpg"
                sample_image(image)
                page.locator('input[type="file"]').first.set_input_files(image)
                run_button = page.locator("#run")
                run_button.wait_for()
                if portrait:
                    page.wait_for_timeout(850)
                run_button.evaluate("element => element.scrollIntoView({block: 'center'})")
                highlight(run_button)
                page.wait_for_timeout(max(350, int((conversion - (time.monotonic() - page_started - offset)) * 1000)))
                run_button.click()
                save = page.locator('[data-act="save"]').first
                save.wait_for()
                save.evaluate("element => element.scrollIntoView({block: 'center'})")
                highlight(save)
                page.wait_for_timeout(450)
                with page.expect_download() as event:
                    save.click()
                download = event.value
                with open(download.path(), "rb") as pdf:
                    if pdf.read(5) != b"%PDF-":
                        raise ValueError("Tool did not produce a valid PDF header")
                page.wait_for_timeout(max(2200, int((seconds + 0.9 - (time.monotonic() - page_started - offset)) * 1000)))
            else:
                page.evaluate("window.scrollBy({top: Math.round(innerHeight * 0.55), behavior: 'smooth'})")
                page.wait_for_timeout(int(seconds * 1000))
        finally:
            context.close()
            browser.close()
        recording = page.video.path()
    shutil.copyfile(recording, public / "recording.webm")
    ffmpeg("-ss", f"{offset:.3f}", "-i", str(recording), "-t", str(seconds + 1),
           "-vf", "fps=30,tpad=stop_mode=clone:stop_duration=1.5",
           "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(public / "demo.mp4"))


def pin_graphic(item, branding, target):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=CHROME)
        try:
            page = browser.new_page(viewport={"width": 1000, "height": 1500})
            page.set_content(f"""<!doctype html><html lang="{escape(item['locale'])}"><meta charset="utf-8">
                <style>
                *{{box-sizing:border-box}} body{{margin:0;color:#fff;background:radial-gradient(ellipse at top right,
                #524075,#181222 70%);font-family:'Noto Sans',sans-serif}} main{{height:100vh;display:flex;
                flex-direction:column;justify-content:center;padding:90px;gap:45px;border:18px solid {branding['accent']}}}
                header{{color:{branding['accent']};font-size:42px;font-weight:bold}} h1{{margin:0;line-height:1.08;
                font-size:80px;overflow-wrap:anywhere}} p{{font-size:39px;margin:0;padding:25px;border-radius:20px;
                color:#161020;background:{branding['accent']};align-self:flex-start;font-weight:bold}}
                </style><main><header>◈ {escape(branding['name'])}</header><h1 dir="auto">{escape(item['title'])}</h1>
                <p dir="auto">{escape(item['cta'])}</p></main></html>""")
            page.screenshot(path=target)
        finally:
            browser.close()


def timestamp(seconds):
    hours, remaining = divmod(round(seconds * 1000), 3600000)
    minutes, remaining = divmod(remaining, 60000)
    seconds, milliseconds = divmod(remaining, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{milliseconds:03}"


def render(item, job_id, stage):
    target = ARTIFACTS / str(job_id)
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target) as directory:
        work = Path(directory)
        public = work / "public"
        public.mkdir()
        stage("voiceover")
        branding = {**DEFAULT, **item.get("branding", {})}
        graphic = item["recipe"] in {"graphic", "animation"}
        cues, duration = voiceover(item["script"].splitlines(), item["locale"], work, public,
                                  {**branding, "demo_timing": item["recipe"] == "jpg"})
        if not graphic:
            stage("recording")
            capture(item, work, public, duration, cues)
        stage("rendering")
        props = work / "props.json"
        props.write_text(json.dumps({
            "title": item["title"], "cta": item["cta"], "locale": item["locale"],
            "portrait": item["format"] == "portrait", "cues": cues, "duration": duration, "recipe": item["recipe"], "preview": False,
            "brand": branding["name"], "accent": branding["accent"], "graphic": graphic,
            "voiceCredit": "VOICEVOX: 四国めたん" if voice_settings(branding, item["locale"]).get("tts_provider") == "voicevox" else "",
            "destination": urlsplit(branding.get("website") or branding.get("youtube", "")).netloc
                if item["recipe"] != "graphic" else "",
        }))
        renderer = ROOT / "renderer"
        run(str(renderer / "node_modules/.bin/remotion"), "render", "index.jsx", "Campaign",
            str(work / "campaign.mp4"), f"--props={props}", f"--public-dir={public}",
            f"--browser-executable={CHROME}", "--chrome-mode=chrome-for-testing", "--gl=angle",
            "--concurrency=1", "--codec=h264", "--pixel-format=yuv420p", "--log=error",
            cwd=renderer, timeout=650)
        stage("graphics")
        pin_graphic(item, branding, work / "pin.png")
        subtitles = ["WEBVTT", ""]
        for cue in cues:
            subtitles.extend([f'{timestamp(cue["start"])} --> {timestamp(cue["end"])}',
                              cue["text"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), ""])
        (work / "captions.vtt").write_text("\n".join(subtitles))
        assets = {"campaign.mp4": work, "captions.vtt": work, "pin.png": work}
        if not graphic:
            assets["recording.webm"] = public
        for name, source in assets.items():
            (source / name).replace(target / name)
