# Delivery and verification

## Completed milestones

| Milestone | Implemented |
|---|---|
| Source inspection | PDFTool4U public catalog, sitemap, and JPG conversion workflow. `pdf-tools` returned HTTP 404 to an unauthenticated GitHub request. `ai-voice-studio` was accessible at `042a62437b06b7f49b678c6a2540fbe87de67fab` and contained a README and license. |
| Campaign MVP | Dynamic website and language discovery, single-admin campaign UI, UTF-8 scripts, synthetic sample in the JPG conversion recipe, local and remote voice adapters, 1080 × 1920 and 1920 × 1080 Remotion renders, animated and WebVTT captions, Pinterest PNG, approval and artifact export. |
| Reusable profiles | Separate catalogs, jobs, publishing destinations, editorial drafts, branding, and voice settings. Non-website channels support narrated branded graphics. Generic public websites support URL-set discovery and page tours. |
| Editorial and growth | Manual and OpenAI-compatible video and article drafting, localization from supplied copy, human-approved blog/community/outreach exports, live on-page audit, Brave web research, and native GA4 and Search Console metric clients. |
| Publishing | Approval-gated queued adapters for YouTube private video, Facebook Page video, Instagram Reels, and Pinterest pins. Each requires provider credentials. |
| Operations | PostgreSQL migrations, bounded Celery workers, Redis scheduling, timeouts, retry and lease recovery, Compose and CI workflows, deployment and API setup guides. |

## Verified in this workspace

- Cloud services ran with PostgreSQL and Redis in Docker plus API, Celery, Chromium, FFmpeg, Remotion, and Next.js on the host. No production website changes, content publications, outreach, or account changes were made.
- Live catalog discovery returned **93 tools** and **13 languages**. Locale availability is selected per route.
- Live JPG to PDF produced a PDF from a generated image. The test checked the PDF signature. English portrait and landscape files passed H.264/AAC stream and resolution checks.
- Spanish landscape completed through the Next.js API proxy with local eSpeak NG narration, WebVTT, a 1000 × 1500 PNG, and persisted approval. Video frames show the localized selection, conversion, and result states.
- A Hindi graphic-only portrait campaign ran under the example channel profile. The run verified job separation from PDFTool4U, pin export, a missing recording where expected, approval, and publication prerequisites.
- Unit cases cover discovery, credential redaction, protected routes and session flags, adapter CLI invocation, mocked YouTube OAuth/upload, signed media tokens, caption timing, and SEO metadata.
- The authenticated Playwright browser smoke passed profile switching, UTF-8 Hindi script import, editorial approval/export, profile scoping and a live Spanish page audit through the built Next.js app.
- The social client tests use synthetic in-process HTTP responses. No requests were made to production publishing endpoints.

## Failed attempts and outstanding checks

- The first direct launch started before Playwright’s FFmpeg component finished installing. The first queued capture also failed against Chromium’s trust store under the Cloud proxy. The successful Cloud captures used an opt-in relay through the verified HTTP client. Standard deployment uses direct browser requests.
- Initial visual review showed that page startup consumed part of the recording. The capture now aligns the recording start with the ready state and times the conversion to narration cues. The Spanish render was inspected after this change.
- The first page-audit unit test found a bytes conversion bug, which was corrected and re-tested. The browser smoke initially selected ambiguous or insufficiently named elements. Explicit dropdown names and scoped assertions were added.
- Docker Compose configuration validation passed. The full image build in this Cloud runtime failed with `no space left on device` in BuildKit. The complete containerized deployment and Hostinger rollout still need a successful run. The on-demand CI workflow builds the stack and exercises the pilot on a clean runner.
- The GitHub connection returned HTTP 401 and the designated output directory was absent on the read-only filesystem. The work is in a separate local Git repository. Pushing to GitHub requires valid credentials and a separate target repo.
- Live Brave Search, LLM generation, Google Analytics/Search Console, and social publication tests require the profile credentials described in PROVIDERS.md. The Chatterbox adapter requires a GPU service, a usable reference voice, and model weights. No voice-clone audio was generated in this runtime.
- Research supports source discovery, competitor inspection and prospect preparation. Specialized search-volume and backlink datasets require a separate data provider. Content quality and cultural appropriateness require reviewer acceptance. The product does not promise one million visits.
