# PDFTool4U Marketing Studio

A self-hosted campaign workspace for PDFTool4U and other businesses or creator channels. One installation has a single trusted operator and multiple profiles. Each profile has its own catalog, campaigns, editorial drafts, publication history, branding, and optional provider credentials.

## Start on Hostinger KVM2

Install Docker Engine and the Compose plugin. Place the repository on the VPS and reserve space for images, cached browser data, PostgreSQL, and generated media. Run the studio under a dedicated subdomain.

```bash
umask 077
cp profiles.example.json profiles.json
mkdir -p secrets
{
  printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)"
  printf 'ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 24)"
  printf 'SESSION_SECRET=%s\n' "$(openssl rand -hex 32)"
  printf 'MEDIA_SHARE_SECRET=%s\n' "$(openssl rand -hex 32)"
} > .env
chmod 644 profiles.json
docker compose --profile local-render config --quiet
docker compose --profile local-render up -d --build
docker compose --profile local-render ps
```

The web server binds to loopback by default. Terminate HTTPS with the VPS reverse proxy. For example, use this Caddy site block, substituting your studio hostname.

```caddyfile
studio.example.com {
    @searchImports path /api/search-imports
    request_body @searchImports {
        max_size 2MB
    }
    @otherRequests not path /api/search-imports
    request_body @otherRequests {
        max_size 64KB
    }
    reverse_proxy 127.0.0.1:3000
}
```

Keep `COOKIE_SECURE=1` under HTTPS. For disposable localhost testing, set `COOKIE_SECURE=0`. Sign in using the generated admin password. The admin session is signed, HttpOnly, single-operator, and expires after eight hours. Keep the studio behind a VPN or trusted access gateway when possible. If making it internet-facing, add request throttling at the edge for the sign-in endpoint. Instagram's signed media route must be reachable by Meta. Keep PostgreSQL and Redis on private networks.

Choose **Refresh catalog**. Select **JPG to PDF**, a discovered language, the JPG conversion recording recipe, and a video format. Paste a narration or import a UTF-8 text file, with one short caption per line. Queue the video and open **Review** after it completes. The campaign includes an H.264/AAC video, WebVTT captions, an original WebM recording for site campaigns, and a 1000 × 1500 Pinterest PNG. Approval records the review decision. Publishing requires its own explicit destination selection.

## Add a business or channel

Add a named entry to `profiles.json`. Use a stable key such as `my-tutorial-channel`.

| Setting | Meaning |
|---|---|
| `discovery: "pdf-tools"` | Use PDFTool4U’s published catalog and sitemap. |
| `discovery: "sitemap"` | Use the configured public HTTPS site's URL-set sitemap. Discover language alternates where present. |
| `discovery: "manual"` | Build narrated graphic videos for a channel without a website. Set `languages` explicitly. |
| `default_locale` | Explicit fallback for generic sitemap pages that omit alternate links. |
| `name`, `accent`, `youtube` | Business name, hex accent, and intended YouTube channel URL. |
| `tts_provider`, `tts_voice`, `voice_style` | Optional overrides for the default speech provider and voice. |
| `credentials` | Provider names mapped to read-only credential file paths. |
| `auto_publish` | `true` queues every destination in `credentials` as soon as you approve a video. |
| `hashtags` | Hashtags added to every caption, e.g. `["#PDFTool4U", "#PDF"]`. A tag for the tool (e.g. `#JPGtoPDF`) and `#Shorts` for vertical YouTube videos are added automatically. |
| `youtube_privacy` | `private` (default), `unlisted` or `public`. |
| `ga4_property`, `search_console_property` | Analytics identifiers for that profile. |

Web capture accepts routes from the configured site's catalog and skips cross-origin navigation. Generic websites receive a page-tour recording. Adding file upload and conversion interactions for another tool requires a reviewed Playwright recipe. The generic discovery adapter accepts a URL-set sitemap at `/sitemap.xml`; sitemap indexes and sites that require authenticated browsing need their own adapter.

Choose the profile from the **Business or channel** selector. Profiles share the admin account. Deploy separate instances for independent operators who require access isolation.

## Operation

- PostgreSQL holds authoritative job and approval state. Migrations run in order under an advisory lock. Take a backup before updating. Back up PostgreSQL and the artifact volume as a pair.
- Redis carries Celery wake-up messages. Beat checks for queued work and schedules daily discovery. Render jobs record the stage and retry with backoff up to three times. Review job logs using `docker compose logs worker control scheduler`.
- Resource defaults keep one renderer at a time and reserve CPU for the web application. Tune `RENDER_CPUS`, `RENDER_MEMORY`, and `RENDER_CONCURRENCY` after measuring memory and render time on your particular VPS.
- For a separate renderer, start Compose without `local-render`. Build the `worker` target on the render host. Use the same queue, profile configuration, and privately reachable broker/database URL. Mount the same permission-controlled shared artifact filesystem at `/data` on both hosts, for example using a private NFS-backed named volume. Container UID/GID `10001` needs write access on the worker and read access on the app. Keep private services off the public Internet.
- Store auth and provider secrets in a protected environment or secret files. Set `ADMIN_PASSWORD_FILE` and `SESSION_SECRET_FILE` when deploying a custom secrets mount. If adding a profile credential file under `secrets/`, grant container UID 10001 read access without making it world readable. Never commit real `.env`, token files, or voice samples.
- Render downloads remain in the artifacts volume. Review disk use and retention based on your publishing needs. Preserve files used by publications while those publications remain queued or in progress.
- Restore a PostgreSQL dump into a clean compatible instance, restore its paired artifact volume, then start the web and queues. Verify login, a previous approved render, and a new job before switching traffic.

See [provider setup](PROVIDERS.md) and the [delivery and verification report](STATUS.md).

## Automatic campaigns

For a profile with a website, choose **Enable automation** on the Create page. The scheduler checks every 30 seconds, discovers the catalog if needed, and queues the first campaign when a supported page is available. It then queues up to one portrait video per 24 hours for that profile. It uses built-in English, Spanish and Hindi narration, starts with the JPG conversion demo on PDFTool4U, then records page tours. It selects only actual localized pages and skips previously queued automatic tool/language combinations.

The worker produces the same video, captions and graphic as a manual campaign. The agent pauses at three automatic campaigns queued, processing or awaiting review. Approve or dismiss completed videos to free capacity. **Pause automation** stops new queues for that profile. Existing jobs can finish. Automatic campaigns do not submit publications. Brave Search and an LLM key are optional independent integrations.


### Use Search Console exports to prioritize videos

In Google Search Console, open **Performance → Search results**, choose a reporting period, and export as CSV. Extract the ZIP and upload **Pages.csv**, **Queries.csv**, or both under **Performance → Import Search Console data** in Studio. Use a single export per file type for the period you want to prioritize. Each new upload replaces the previous file of that type for the selected profile. Files must be UTF-8 comma-separated CSVs with English column headings and at most 1 MB and 5,000 rows.

The next automatic campaign prefers eligible catalog pages with the most impressions that did not produce clicks. Pages are matched by website host and path. When page data is unavailable for a candidate, English tool names in query data are matched by ordered URL-slug terms. Unmatched tools keep the original catalog order. The schedule and review requirements still apply. The import needs no API credentials and stores data in Studio's database. If using your own reverse proxy, allow up to 2 MB for POST requests to `/api/search-imports` to accommodate the JSON request body.

### Animate a story ad

Choose **Create → Story animation**. Use a three-line narration to set up a problem, demonstrate a solution, and show the payoff. PDFTool4U has a built-in JPG-to-PDF story script. English stories default to **Cloned English** and need the private cloned-voice service. Choose **English · Piper** for local narration without credentials. Select **Vertical** for 1080 × 1920 or **Landscape** for 1920 × 1080.

Remotion animates the three scenes in sync with the narration, adds captions and a call-to-action end card, and sends the completed MP4 to **Review**. Website recording campaigns fill the frame at the selected aspect ratio. Change the narration voice and use **Re-render** in Review to create a new version.
