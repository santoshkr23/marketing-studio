"""Run against a disposable deployment with live access to PDFTool4U."""
import os
import subprocess
import time
from pathlib import Path

import httpx

ROOT = os.getenv("TEST_ORIGIN", "http://127.0.0.1:8090")
OUTPUT = Path(os.getenv("TEST_OUTPUT", "./live-results"))
PILOT = {
    "slug": "jpg-to-pdf", "locale": "en", "recipe": "jpg", "format": "portrait",
    "title": "Turn a JPG into a PDF", "description": "Convert a photo to PDF in your browser.",
    "cta": "Try JPG to PDF",
    "script": "Turn a photo into a PDF with PDF Tool for You.\nChoose a photo, then select Make PDF.\nSave your new PDF and try it at PDF Tool for You.",
}


def main():
    with httpx.Client(base_url=ROOT, timeout=60, trust_env=False) as client:
        assert client.get("/api/studio").status_code == 401
        client.post("/api/login", json={"password": os.environ["ADMIN_PASSWORD"]}).raise_for_status()
        client.post("/api/discovery", json={}).raise_for_status()

        def wait_for(select, timeout=1000):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                result = select(client.get("/api/studio").raise_for_status().json())
                if result:
                    return result
                time.sleep(3)
            raise TimeoutError("Workflow did not complete")

        snapshot = wait_for(lambda data: data["catalog"] if any(j["kind"] == "discover" and j["state"] == "succeeded" for j in data["jobs"]) else None, timeout=180)
        assert len(snapshot["data"]["languages"]) > 1
        print(f'Discovered {len(snapshot["data"]["tools"])} tools and {len(snapshot["data"]["languages"])} languages', flush=True)
        pilot = dict(PILOT)
        if os.getenv("PILOT_FORMAT") == "landscape":
            pilot["format"] = "landscape"
        if os.getenv("PILOT_LOCALE") == "es":
            pilot.update(locale="es", title="Convierte una foto JPG en PDF", cta="Prueba JPG a PDF",
                         description="Convierte una foto en PDF desde tu navegador.",
                         script="Convierte una foto en PDF.\nElige una imagen y crea el PDF.\nGuarda el archivo y prueba PDF Tool for You.")
        job_id = client.post("/api/content", json=pilot).raise_for_status().json()["id"]
        print("Queued", job_id, flush=True)
        assert client.post(f"/api/jobs/{job_id}/approve", json={}).status_code == 409
        assert client.post(f"/api/jobs/{job_id}/publish", json={"platform": "youtube"}).status_code == 409
        def completed(data):
            job = next(job for job in data["jobs"] if job["id"] == job_id)
            if job["state"] == "failed":
                raise RuntimeError(f'{job["stage"]}: {job["error"]}')
            return job if job["state"] == "succeeded" else None
        wait_for(completed)
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for endpoint, name in {"video": "campaign.mp4", "captions": "captions.vtt", "recording": "recording.webm", "pin": "pin.png"}.items():
            with client.stream("GET", f"/api/jobs/{job_id}/files/{endpoint}") as response:
                response.raise_for_status()
                with (OUTPUT / name).open("wb") as file:
                    for chunk in response.iter_bytes():
                        file.write(chunk)
        result = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height",
            "-of", "csv=p=0", str(OUTPUT / "campaign.mp4"),
        ], text=True)
        expected = "1920,1080" if pilot["format"] == "landscape" else "1080,1920"
        assert f"h264,{expected}" in result and "aac" in result, result
        assert (OUTPUT / "captions.vtt").read_text().startswith("WEBVTT")
        from PIL import Image
        with Image.open(OUTPUT / "pin.png") as image:
            assert image.size == (1000, 1500)
        client.post(f"/api/jobs/{job_id}/approve", json={}).raise_for_status()
        assert wait_for(completed)["approved_at"]
        print(result.strip(), "\nApproval saved", flush=True)


if __name__ == "__main__":
    main()
