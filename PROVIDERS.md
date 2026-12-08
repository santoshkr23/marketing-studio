# Provider setup

## Narration and editorial generation

The manual script and editorial workflows work with no LLM. The default eSpeak NG adapter synthesizes locally. Add entries to the `TTS_VOICES` JSON map when a locale needs a specific voice identifier. Check voice quality and pronunciation for each language. Flite is an optional offline English provider for hosts whose FFmpeg build includes libflite.

For local or remote generation, set `LLM_BASE_URL` to the provider’s OpenAI-compatible API base, typically ending in `/v1`, and set `LLM_MODEL`. Set `LLM_API_KEY` when required. For OpenAI-compatible narration use `TTS_PROVIDER=openai-compatible`, `TTS_BASE_URL`, `TTS_MODEL`, `TTS_VOICE`, and optionally `TTS_API_KEY`. Change a single profile’s provider with `tts_provider`. An API billing account and ChatGPT Plus are separate. Public provider requests contain the submitted copy, so select a trusted provider for unpublished text.

### Hinglish adapter

[voice-clone-hinglish](https://github.com/santoshkr23/voice-clone-hinglish) was inspected at revision `de3afa340201d76578e95b023d76f60770f5ed46`. The repository contains a Chatterbox `say.py` CLI and reference recordings. The studio adapter uses it from `/content/voice` by default.

1. Prepare a separate GPU machine or private GPU runtime. Clone the source to `/content/voice` or set `HINGLISH_REPO` to the actual checkout. Install its pinned ML dependencies, FFmpeg, FastAPI and Uvicorn in that Python environment. Warm the model cache before connecting production jobs.
2. Start `uvicorn integrations.hinglish_service:app --host 127.0.0.1 --port 8091 --workers 1` from the Studio checkout using that Python environment.
3. Set a shared random `HINGLISH_API_KEY` of at least 32 characters. Expose the adapter to the render worker only, using authenticated private networking and TLS. Configure `HINGLISH_BASE_URL` with the service's `/v1` base.
4. Add `"tts_provider": "hinglish", "voice_style": "clear"` to the desired profile. Use locale `hi` for Hindi or Hinglish written in Devanagari, and `en` for English. Use source voice references you are authorized to use.

To use the cloned English voice for English campaigns while keeping your existing speech provider for other languages, add this field inside the selected business profile:

```json
"voice_overrides": {
  "en": {"tts_provider": "hinglish", "voice_style": "english"}
}
```

Set `HINGLISH_BASE_URL` and `HINGLISH_API_KEY` in the deployment environment and recreate the render worker. The English style uses the upstream clone's `refs/english.wav`. It reports a voice configuration error if the private service settings are missing. Review a completed video and click **Re-render** to queue a new unapproved copy with the latest profile settings.

On a small GPU, set `HINGLISH_WARM=1` so the service loads the model once at startup instead of per request; otherwise each request reloads it and exceeds the studio's time limit. To run the service on a free Colab T4, open `integrations/colab_voice_service.ipynb` in Colab: it starts the warm service behind a Cloudflare quick tunnel and prints the `HINGLISH_BASE_URL` to set on the server. The tunnel address changes each session.

The adapter invokes the upstream CLI per caption and serializes GPU calls. It returns HTTP 503 while busy. For sustained volume, run a persistent compatible service with warm model weights. The source checkout and the adapter contract were checked. This Cloud instance lacks the provisioned GPU and model runtime for a live cloned-voice acceptance test.

## Analytics and web research

Place a JSON file inside the deployment's protected `secrets/` directory and map its container path from the applicable profile's `credentials` object.

| Profile key | JSON contents | API setup |
|---|---|---|
| `analytics` | `client_id`, `client_secret`, `refresh_token` | Enable Analytics Data API and Search Console API. Use an account with read access to the configured properties. Request offline access with `https://www.googleapis.com/auth/analytics.readonly` and `https://www.googleapis.com/auth/webmasters.readonly`. |
| `search` | `api_key` | Obtain a Brave Search API key. Select a market via the two-letter country field. |

Use a numeric GA4 property ID and a Search Console property such as `sc-domain:pdftool4u.com`. The dashboard uses a deliberate three-day data lag and native GA4 sessions, users, and total revenue. Search Console provides clicks, impressions, and actual top queries. Web search returns sources for keyword ideas, manual competitor comparison and backlink prospecting. It does not report keyword volume or verified backlink inventory.

### Brave Search on Docker Compose

Create a key in the [Brave Search API dashboard](https://api-dashboard.search.brave.com/). Save it as `{"api_key":"your-key"}` in `secrets/brave-search.json`. In the selected profile's `credentials` object in `profiles.json`, add `"search": "/run/studio-secrets/brave-search.json"` alongside any existing entries.

In a standard rootful Docker deployment, grant the API container's UID 10001 access with `sudo chgrp 10001 secrets`, `sudo chmod g+x secrets`, `sudo chown 10001:10001 secrets/brave-search.json`, and `sudo chmod 600 secrets/brave-search.json`. Recreate the API with `docker compose --profile local-render up -d --no-deps --force-recreate api`, then run a query in **Research**. Keep the key file out of Git.

## Publishing

Add the corresponding credential path per profile, for example `"credentials": {"youtube": "/run/studio-secrets/tutorial-youtube.json"}`. Create OAuth credentials and obtain the account's token in the provider's authorized flow, then provision it as a protected file. The app uses separate destination credentials per profile. It does not broker consent or refresh Meta and Pinterest tokens automatically.

| Platform | Credential JSON | Account and API setup |
|---|---|---|
| YouTube | `client_id`, `client_secret`, `refresh_token`, `channel_id`, `made_for_kids` boolean | Enable YouTube Data API v3. Authorize the exact destination channel with `youtube.upload` and `youtube.readonly` scopes. Studio uploads privately. Release through YouTube Studio after platform checks. |
| Facebook | `graph_version`, `account_id` Page ID, `access_token` Page token | Use a Meta app with video publication access for the managed Page, including the approved Page publishing scopes. |
| Instagram | `graph_version`, `account_id` professional Instagram account ID, `access_token`, `public_studio_url` | Configure a professional account connected for Meta Graph publishing and approved content publishing scopes. Use a public HTTPS origin. Make the signed media route reachable by Meta, and suppress query-string logging on that route. |
| Pinterest | `board_id`, `access_token` | Obtain Pinterest API v5 access with board access and `pins:write`. Use a board authorized for the token. |

A missing credential blocks a live integration test. The destination records the remote response ID on success. Uncertain outcomes stay in **Needs review** and are never automatically sent again. Review live quota, privacy, video restrictions, and app permissions using test accounts before production use.

Community posts and backlink outreach are reviewed text exports. The studio does not post to Reddit or send outreach messages. Use the target community's guidelines and disclose affiliation when submitting manually.

### Voice choices in Create and Review

Choose a campaign language first. **English · Piper** runs in the render worker without an API key. Its first use downloads and verifies the pinned LJSpeech voice model from [Piper voices](https://huggingface.co/rhasspy/piper-voices/tree/b9110752e0ab85cfcf6fc4606b9a08df4c5c1c25/en/en_US/ljspeech/medium) and caches it in the artifact volume. **Cloned English** and **Cloned Hinglish** use the private voice-clone service documented above. For Hinglish, select Hindi and write mixed-language scripts in Devanagari when it improves pronunciation.

**Japanese · VOICEVOX** uses the local VOICEVOX CPU service. Start it with `docker compose --profile local-render --profile japanese-voice up -d` or set `VOICEVOX_BASE_URL` to a reachable private engine. The included Compose service does not expose its port to the host. The first pull is large. This preset uses 四国めたん and adds voice credit in the video outro. Follow the [engine and speaker terms](https://voicevox.hiroshiba.jp/term/) when distributing videos.
