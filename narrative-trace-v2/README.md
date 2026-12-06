# NARRATIVE TRACE 2.0

Local SOCMINT proof of concept · X, Telegram, Facebook, Instagram, YouTube · Python 3.11 / Streamlit

**Research and analyst review only.** Use non-sensitive organizational or event topics, public records and expressly authorized data. Do not use for individual targeting, private communications or circumventing API access. An API token is not authorization for intelligence analysis. Confirm collection, analysis, derived metrics, retention and export permissions for each source. No scraper, proxy, private endpoints or browser automation is included.

## 1. Install on your Mac

Extract this ZIP in Downloads. The folder is `narrative-trace-v2` so the old project remains intact. Use the Python 3.11.9 installation you already have, not your Mac's default Python 3.9.6.

```bash
cd ~/Downloads/narrative-trace-v2
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 -m venv .venv311
.venv311/bin/python --version
.venv311/bin/python -m pip install --upgrade pip
.venv311/bin/python -m pip install -r requirements.txt
.venv311/bin/python -m streamlit run app.py
```

Open http://localhost:8501 if your browser does not open. Stop with Control+C. Subsequent launches only require:

```bash
cd ~/Downloads/narrative-trace-v2
.venv311/bin/python -m streamlit run app.py
```

Other systems: use any Python 3.11 or 3.12 interpreter to create the environment. No global Python change is required.

## 2. Run a free offline demo first

Select **Synthetic demo**, topic `Acme Bank`, UTC dates 2026-11-01 to 2026-11-07, and all five platforms. Click **Run investigation**. Expect 35 matching posts, 19 account/channel identifiers, 11 lexical narratives and 2 repeated-pattern groups. All content and account names are fictional; example.invalid links are deliberately nonfunctional. One additional unrelated record is excluded by the topic filter. No credentials or API charges are needed for this mode.

## 3. Credential configuration

Select **Authorized live APIs** and the desired platforms. Credentials can be entered in the sidebar password fields; they are not written to `.env` by the UI. To persist locally:

```bash
cp .env.example .env  # only if .env does not already exist
nano .env
```

Fill only the relevant fields. Ctrl+O, Enter, Ctrl+X saves nano. Never commit or share `.env`, `.local`, session files, API tokens or exports without permission. For migration, copy your previous `.env` and Telegram session locally if they exist, then add the new settings from `.env.example` (do not overwrite existing secrets). Keep the app bound to localhost and do not expose it publicly.

| Platform | Required settings | Actual live scope |
|---|---|---|
| X | `X_BEARER_TOKEN` | Recent (7 days) or entitled archive keyword search; API billing separate from X Premium |
| Telegram | `TG_API_ID`, `TG_API_HASH`, `TG_SESSION_PATH`, `TG_CHANNELS` | Configured public broadcast channels only; authenticated session |
| Facebook | `FB_PAGE_ACCESS_TOKEN`, `FB_PAGE_ID`, `META_GRAPH_VERSION` | Published posts of one specified authorized Page; local literal topic filter |
| Instagram | `IG_ACCESS_TOKEN`, `IG_USER_ID`, `META_GRAPH_VERSION` | Media of one authorized professional account using Facebook Login; local caption filter |
| YouTube | `YOUTUBE_API_KEY` | Public video title/description search and video statistics; approval for derived analytics/cross-platform use required |

### X

Visit https://console.x.com/ → app → Keys and tokens → Bearer Token. Check API billing and obtain written permission for the use case before collecting. HTTP 402 usually indicates billing/credit limits. Recent search is not an archive; start date must fall within seven days at UTC midnight. Official docs: https://docs.x.com/x-api/posts/search/introduction and https://docs.x.com/x-api/getting-started/pricing.

### Telegram

Visit https://my.telegram.org/ → API development tools → create application → copy API ID and hash. Store in `.env`. Configure public channel handles separated by commas. Run once:

```bash
.venv311/bin/python telegram_login.py
```

Enter your phone, Telegram login code and 2FA password if asked. The default session is `.local/telegram.session`; in dashboard enter `.local/telegram` without the extension. Do not share this file. Telegram's terms restrict ML/AI use of platform data; do not run the clustering pipeline on Telegram content unless explicitly permitted. See https://core.telegram.org/api/obtaining_api_id and https://core.telegram.org/api/terms.

### Facebook (Meta Graph API)

Visit https://developers.facebook.com/ and create an app with suitable Facebook Login/business access. In Graph API Explorer (https://developers.facebook.com/tools/explorer/), use a user token with `pages_show_list` and `pages_read_engagement` for a Page you manage. Grant only permissions actually needed and authorized. Query `GET /me/accounts?fields=id,name,access_token` to identify your Page and obtain its Page access token. The Page ID is the numeric `id`, not its public username. Copy the Page token into `FB_PAGE_ACCESS_TOKEN` and ID into `FB_PAGE_ID`. Additional permissions or App Review may be necessary depending on access, roles and requested fields. The connector uses `/{page-id}/published_posts`, not a global Facebook keyword search. Facebook personal profile feeds, private groups and comment authors are not collected.

Reference: https://developers.facebook.com/docs/graph-api/reference/page/published_posts/ ; https://developers.facebook.com/docs/graph-api/reference/page/.

### Instagram (Meta Graph API with Facebook Login)

Use an authorized Instagram Business or Creator account linked to a Facebook Page, with the Instagram API with Facebook Login configured in your Meta app. In Graph API Explorer, use the appropriate Facebook Login token with `instagram_basic`, `pages_show_list`, `pages_read_engagement` as applicable, and authorized Page access. Query `GET /{page-id}?fields=instagram_business_account{id,username}`. Copy the numeric Instagram account ID (not the Facebook Page ID) into `IG_USER_ID` and an authorized token for that account into `IG_ACCESS_TOKEN`. Test `GET /{ig-user-id}/media?fields=id,caption,timestamp,permalink` in Explorer. App Review/access levels may be required. The connector uses graph.facebook.com and does not accept the separate Instagram Login token flow or personal Instagram accounts. No global search, DMs, private content or scraping. Carousel children and thumbnails are retained when available.

Reference: https://developers.facebook.com/docs/instagram-platform/instagram-api-with-facebook-login/ ; https://www.postman.com/meta/instagram/overview.

For both Meta connectors, `META_GRAPH_VERSION` defaults to `v27.0`; set this to a version supported by your app. API fields and scopes may change. A missing optional count is null, not zero. A permission error on a requested field can fail the entire request; verify scopes or adapt the field list in `ntrace/additional.py` to approved fields. Instagram scans up to 20 pages per run and can miss older results; both Meta connectors are limited to one account per run.

### YouTube

Open https://console.cloud.google.com/ → create/select project → APIs & Services → Library → enable YouTube Data API v3 → Credentials → Create credentials → API key. Restrict key to YouTube Data API v3 and apply suitable application restrictions where possible. Paste into `YOUTUBE_API_KEY` or the dashboard. `search.list` discovers public videos within the UTC date range, `videos.list` fetches title, description, channel, public statistics and thumbnail. API quota is limited; check your project Quotas page rather than relying on old quota calculators. No video/audio download, transcript, comment collection or sentiment from video content. YouTube restricts aggregation, derived metrics and data retention; check whether your exact research use is permitted and obtain the required approvals before enabling this connector.

Official docs: https://developers.google.com/youtube/data/reference/rest/v3/search/list ; https://developers.google.com/youtube/data/reference/rest/v3/videos/list ; https://developers.google.com/youtube/data/getting-started ; https://developers.google.com/youtube/terms/developer-policies ; https://developers.google.com/youtube/terms/derived-metrics-policy.

## 4. Investigation workflow

Choose topic, dates and platforms. For live mode, confirm authorization separately for each selected source, use a small cap (10–50 posts per platform) and click Run investigation. A failed source is marked failed in coverage; authorized successful sources can still be analyzed. An empty result is not evidence of absence. The whole analysis is capped at 4,000 records; narrow scope if needed. All times are UTC; end date is inclusive. Engagement definitions differ by platform; do not sum or compare them as equivalent audience reach.

Seven tabs: Overview, Posts & media, Narratives, Coordination, Origin & spread, Verification, Export. Clustering is local character n-gram TF-IDF/cosine similarity with complete-link grouping and a simple English stance heuristic. Coordination review uses repeated synchronized near-duplicate text across distinct account identifiers; shared links and post evidence are retained. Account identifiers are platform-scoped, not matched to real people. Legitimate syndication and delayed campaigns can cause errors. Earliest observed means earliest in the collected dataset, not definitive origin. Possible propagation analogues are not proof of causality. Verification is human-reviewed, optionally supported by Google Fact Check candidate search with an authorized analyst-written query. No automatic truth verdict, face recognition, OCR, deepfake detection or external LLM processing. Media are references only and URLs may expire.

## 5. Import and export

Authorized JSON import accepts a list of normalized post objects or an object with `posts` array. Required: `platform` (x, telegram, facebook, instagram, youtube), `post_id`, `account_id`, `account_name`, `text`, `timestamp` (ISO 8601 UTC), `post_url`. Optional: `media`, `engagement`, `account_created_at`, `links`, `references` (type and canonical target such as `youtube:abc`), `collected_at`. See `data/synthetic_demo.json`. Topic matching is literal in import/demo mode; provider searches have different semantics. Do not import data to evade platform terms.

Download JSON, posts CSV, standalone HTML or ZIP containing all evidence tables. Exports may contain restricted content; share/retain only as permitted. The app does not implement automatic API-data deletion/refresh schedules, so live use requires manual compliance controls and review. Browser clear removes session results, not previously downloaded files.

## 6. Tests and reproducibility

```bash
.venv311/bin/python -m pytest -q
.venv311/bin/python evaluate.py
.venv311/bin/python cli.py
```

CLI writes `exports/demo_report.zip`. Use `--help` for authorized import options. Tests include five-platform offline pipeline and mocked API responses, credentials gates, pagination, rate limits, missing metrics and partial results. Synthetic evaluation: 15 true positive, 1 false positive (benign wire syndication), 1 false negative (delayed coordinated pair), 154 true negatives; precision/recall/F1 93.75%. This is a small designed dataset with near-identical text, not evidence of real-world accuracy. The new demo intentionally expands the original three-publisher pattern to six publishers. 21 tests passed at handover; compilation and CLI export passed. Streamlit/Telethon were not installed in the build environment, so browser UI, Telegram login and all real API calls remain unverified. Run a local smoke test before the interview.

## 7. Source layout

- `app.py` Streamlit dashboard; `cli.py` headless demo/import
- `ntrace/collectors.py` X and Telegram; `ntrace/additional.py` Facebook, Instagram and YouTube
- `ntrace/model.py` common schema; `ntrace/analysis.py` clustering, evidence graph and timelines
- `ntrace/io.py`, `ntrace/html_report.py` exports; `ntrace/factcheck.py` optional candidate lookup
- `telegram_login.py` local Telegram session setup
- `data/` reproducible synthetic records and labels; `tests/` test suite; `docs/` methodology and evaluation

AI assistance: code was generated and revised with ChatGPT; API design was checked against public documentation and local tests were run. No live validation or real-world detection benchmark has been completed. Disclose this in the interview.
