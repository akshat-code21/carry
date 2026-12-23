# Carry: Project Report

*A plain-language guide to Carry, a platform that turns finance YouTube videos and social-media chatter into searchable, graded market calls.*

Author: Akshat Sipany · Personal project, started July 2026 · Live at https://carry-fin.vercel.app

---

## Contents

1. [The project in one minute](#1-the-project-in-one-minute)
2. [The problem it solves](#2-the-problem-it-solves)
3. [Basic concepts you must know](#3-basic-concepts-you-must-know)
4. [Big-picture architecture](#4-big-picture-architecture)
5. [The life of one video](#5-the-life-of-one-video)
6. [Every component explained](#6-every-component-explained)
7. [How the pieces talk to each other](#7-how-the-pieces-talk-to-each-other)
8. [The contract](#8-the-contract)
9. [How the core logic works](#9-how-the-core-logic-works)
10. [Security and isolation](#10-security-and-isolation)
11. [Deployment](#11-deployment)
12. [Technology choices and why](#12-technology-choices-and-why)
13. [Real problems I hit and how I solved them](#13-real-problems-i-hit-and-how-i-solved-them)
14. [Real results](#14-real-results)
15. [Limitations](#15-limitations)
16. [How I would scale it / future work](#16-how-i-would-scale-it--future-work)
17. [Interview questions and answers](#17-interview-questions-and-answers)
18. [The 3 weakest points an interviewer is likely to attack](#18-the-3-weakest-points-an-interviewer-is-likely-to-attack)
19. [How to run it](#19-how-to-run-it)
20. [Repository map](#20-repository-map)
21. [Glossary](#21-glossary)
22. [Numbers worth remembering](#22-numbers-worth-remembering)

---

## 1. The project in one minute

**What it does, in five steps:**

1. Carry follows a list of finance YouTube channels. When a channel uploads, Google's WebSub hub pushes a notification to Carry, so there is no polling of the YouTube API. A slower RSS poll every 6 hours catches anything the push missed.
2. It gets the video's transcript. It tries YouTube captions first, then a paid transcript API (Supadata), then downloads the audio and transcribes it on its own server (Whisper).
3. It cuts the transcript into 30-second chunks and asks an LLM to pull out themes, tickers and concrete predictions ("NVDA goes higher by year end"). A finance-tuned model, FinBERT, then sets the bullish/bearish label.
4. It stores every chunk with a vector embedding, so users can search everything that was said. A search returns timestamped clips plus a short AI answer that names which channel said what.
5. Every prediction is graded against real prices from Yahoo Finance: was the stock up or down one week after the video?

Two side engines sit next to this. **TickerFlow** scores Reddit, StockTwits, news and X chatter for a ticker. **HFI** (hedge-fund intelligence) reads SEC filings of tracked funds.

**30-second pitch (spoken):**

> Retail investors hear a lot of stock calls on YouTube, Reddit and X, but most of them don't have time to follow it all, and nobody checks who was right. Carry watches finance YouTube channels automatically. Each new video is transcribed, and an LLM extracts every concrete call: which stock, which direction. You can search everything these channels said and get a short answer that names who said what, with links to the exact moment in the video. Then Carry grades each call against real prices a week later, so you can see who is consistently right, not just who is loud.

**Extending it to 2 minutes:** add, in this order:
- *How new videos arrive:* push notifications through Google's free WebSub hub, with transcript retries at 0, 15, 60, 360 and 1440 minutes, because captions often appear hours after upload.
- *How search works:* keyword search and meaning-based (vector) search, merged with Reciprocal Rank Fusion, with at most 4 clips per video so one long video cannot fill the page.
- *The hardest problem:* the dashboard took 15-20 s in production. Request logs showed one endpoint making 133 database queries one after another against a database in another region. I cut it to 2 queries and added one summary endpoint.
- *Where it is:* live with open signup. 10 pilot users, mostly friends working in or around private equity, gave positive feedback.

---

## 2. The problem it solves

**Who has it.** Retail investors. Much of the conversation that moves sentiment about a stock happens on YouTube, Reddit and X. My friends and I noticed that many retail investors, unlike us, don't spend hours on those platforms, so they miss what people are saying. The idea was to make it easy for them to see what is being said and what the overall sentiment is. Later I added tracking of hedge-fund positions (HFI), because a fund's actual positions carry more trust than a creator's opinion.

**Why it is hard:**

| Difficulty | Why |
|---|---|
| Volume and length | Finance videos are often 30-90 minutes long. Nobody can watch them all, and the useful claim may be one sentence at minute 41. |
| Transcripts are unreliable | Captions may be missing, or appear hours after upload. Some videos have none at all. |
| Extracting claims is fuzzy | "Chips look strong" is a theme, not a testable call. Company names must become tickers ("Nvidia" becomes NVDA), and ETFs (funds such as SPY) must not be confused with single stocks. |
| Accountability needs time | You can only grade a call after the market has moved. That means a job that re-checks open calls later. |
| Search must work two ways | Users type exact tickers ("NVDA") and also vague ideas ("is AI capex slowing?"). Keyword search handles the first; vector search handles the second. |

**What Carry does about it.** It automates the whole chain: discovery, transcript, extraction, indexing, grading. It also exposes the results through search, ticker pages, theme maps and an activity feed.

---

## 3. Basic concepts you must know

### Domain terms

| Term | Meaning |
|---|---|
| Ticker | A stock's short trading symbol, e.g. NVDA for Nvidia. |
| ETF | Exchange-traded fund: one ticker that holds a basket of stocks (SPY, XLF). Carry keeps ETFs and single stocks apart. |
| Bullish / bearish / neutral | Expecting the price to rise / fall / stay flat. |
| Prediction (call) | A concrete, testable claim about a ticker's direction, extracted from a transcript. |
| Theme | A market story, e.g. "AI Chips". Themes sit in a tree: Sector, then Industry, then Theme, then Ticker. |
| Institutional vs individual channel | A bank or news network versus a personal creator. An LLM classifies each channel when it is added. |
| Return | Percentage price change between two dates. |
| SEC filing | A document funds must file with the US regulator. HFI reads these. |

### Measurement terms

| Term | Meaning |
|---|---|
| p50 / p95 / p99 | The latency that 50% / 95% / 99% of requests are faster than. p95 shows what slow users feel. |
| 1-day / 1-week / 1-month return | Price change from the video's publish date to 1, 7 and 30 days later. |
| Direction accuracy | Whether the 1-week return has the sign the prediction said. |
| RISS, SMS, OCS | TickerFlow scores from 0 to 100: sentiment (RISS), mention volume (SMS) and their weighted mix (OCS). See section 9. |

### Systems terms

| Term | Meaning |
|---|---|
| WebSub | A publish/subscribe protocol. Google's hub POSTs to my URL when a subscribed channel uploads, so I don't have to poll YouTube. |
| Celery / Beat | A Python job queue. Workers run background jobs; Beat starts jobs on a schedule. Redis carries the messages. |
| Embedding | A list of numbers (here 384) that represents what a text means. Texts with similar meanings get nearby vectors. |
| pgvector | A Postgres extension that stores embeddings and finds the nearest ones. |
| Full-text search (FTS) | Postgres keyword search using `tsvector` and `ts_rank`. |
| RRF | Reciprocal Rank Fusion: merges several ranked lists by summing `1/(k + rank)`. |
| N+1 query | Fetching a list with 1 query, then running 1 more query per item. With many items this means many round trips. |
| Round trip (RTT) | The time for a request to reach a server and come back. |
| ONNX | A portable model format that runs fast on CPU without PyTorch. |
| JWT | A signed token proving who a user is. Clerk issues it; the API checks the signature. |

### A small worked example from the domain

Imagine a creator says at minute 12: *"I think Nvidia rips higher over the next few months."*

1. The transcript chunk covering 12:00-12:30 goes to the LLM. It returns a prediction: text "Nvidia will rise over the next few months", ticker `NVDA`, direction `bullish`, timeframe "next few months".
2. FinBERT scores the prediction text as positive, so the stored `direction` stays `bullish`.
3. The video was published on day D. Suppose NVDA closed at 100.00 on D and at 103.50 seven days later (illustrative prices). The 1-week return is (103.50 − 100.00) / 100.00 × 100 = **+3.5%**.
4. The call was bullish and the return is positive, so `accurate = true`.

---

## 4. Big-picture architecture

```mermaid
flowchart LR
    U["User browser"] -->|"HTTPS pages"| W["Next.js web app (Vercel)"]
    W -->|"/api/* rewrite + Clerk JWT"| N["nginx (TLS)"]
    N -->|"proxy :8000"| A["FastAPI api (4 uvicorn workers)"]
    H["Google WebSub hub"] -->|"POST Atom XML (HMAC)"| N
    A -->|"enqueue jobs"| R[("Redis")]
    B["Celery beat"] -->|"scheduled jobs"| R
    R -->|"deliver jobs"| K["Celery worker (concurrency 1)"]
    K -->|"metadata, captions"| Y["YouTube API / captions / Supadata / yt-dlp + Whisper"]
    K -->|"chunk extraction, embeddings"| O["OpenAI API"]
    K -->|"prices"| F["yfinance"]
    A -->|"SQL + vector search"| P[("Postgres 16 + pgvector")]
    K -->|"writes videos, segments, predictions"| P
    A -->|"search answers, query routing"| O
    A -->|"verify session"| C["Clerk"]
```

**The same thing in words.** The browser loads the Next.js app from Vercel. The app calls `/api/...`, and a Next.js rewrite forwards those calls to the backend host, where nginx terminates TLS and passes them to FastAPI on port 8000. Every user route checks a Clerk session token. FastAPI answers reads straight from Postgres. Slow work (transcripts, LLM extraction, embeddings, grading) never happens inside a web request. FastAPI or Beat puts a job on Redis, and the Celery worker runs it. Google's WebSub hub calls a public callback on the same API when a channel uploads. That callback checks an HMAC signature and enqueues a job. In production, Postgres, Redis, the API, the worker and Beat all run as Docker containers on one GCP VM.

**Why this shape suits the problem.**
- Video processing takes minutes and calls slow external APIs. A queue keeps it out of the request path, and a crashed job does not take down the website.
- Discovery is push-based, so new videos cost no YouTube API quota and appear quickly. The RSS poll is a safety net.
- Postgres holds both relational data and vectors (pgvector), so search is one database, not two systems to keep in sync.
- Swappable interfaces (`src/services/interfaces.py`) let the LLM, embedding and transcript providers change without touching the pipeline. Production uses OpenAI because no Anthropic key is set.

---

## 5. The life of one video

This traces the automatic path, from a creator pressing "upload" to the video being searchable and its calls graded.

1. **Upload is pushed.** Google's hub sends `POST /api/websub/callback` with Atom XML. `websub_notify` (`src/api/websub.py`) checks the `X-Hub-Signature` (HMAC-SHA1 with `WEBSUB_SECRET`), enqueues `pipeline.handle_websub_notification`, and returns **204** at once so the hub does not time out.
2. **Discovery.** The worker parses the XML and calls `DiscoveryService.handle_discovered_video` (`src/services/discovery_service.py`):
   - unknown channel: ignored;
   - Short (YouTube flag, duration 1-180 s, or `#short` in the title): skipped;
   - otherwise it inserts a `videos` row with `ingest_status = "discovered"` using `INSERT ... ON CONFLICT DO NOTHING` on `youtube_video_id`. If the push and the RSS poll race, only one row is created.
   - It emits an activity event `video_detected`, which the bell icon shows.
3. **Transcript with retries.** `pipeline.auto_ingest_video` sets `ingest_status = "awaiting_transcript"` and tries captions, then Supadata, then yt-dlp + faster-Whisper (`tiny.en`). If all fail, it reschedules itself using `TRANSCRIPT_RETRY_DELAYS_MINUTES = 0,15,60,360,1440`. After the last attempt it marks the video `failed` and emits `video_failed`.
4. **Segments stored.** Each caption line becomes a `transcript_segments` row with `start_sec`, `end_sec` and `text`. `transcript_status = "fetched"`, `ingest_status = "ready_for_analysis"`, and `pipeline.process_video` is queued.
5. **Analysis.** `process_video` sets `ingest_status = "processing"`. `AnalysisPipeline` (`src/pipeline/analysis.py`) groups segments into ~30-second chunks and sends each chunk to the LLM with a fixed extraction prompt. FinBERT re-labels every theme narrative and prediction. Predictions are written to `predictions`, themes to `theme_mentions`. Channel type enforces the instrument rule: individual channels keep stocks only, institutional channels keep ETFs only.
6. **Theme and ticker mapping.** `ThemeMappingPipeline` links themes into the taxonomy and asks the LLM for extra tickers. Only suggestions with relevance ≥ **0.85** are kept (`MIN_THEME_TICKER_RELEVANCE_SCORE`).
7. **Embeddings.** `EmbeddingPipeline` embeds segments in batches of 50 with `text-embedding-3-small` at **384** dimensions and writes them to the `embedding` vector column.
8. **Grading.** `MarketTrackingPipeline` grades each prediction that has a ticker (section 9).
9. **Done.** `ingest_status = "completed"` and the activity event `video_processed` is emitted. If any step raises, the status becomes `failed` and `video_failed` is emitted with the error.
10. **Later.** Every day at 06:00 UTC Beat runs `pipeline.update_performance`. It re-grades predictions whose 1-week price was not yet available.

**Timeline (configured delays, not measured times):**

```
t=0        upload, hub push, video_detected
t≈0        transcript attempt 1
t+15 min   attempt 2 (if needed)
t+60 min   attempt 3
t+6 h      attempt 4
t+24 h     attempt 5, then give up: video_failed
after transcript: analysis → mapping → embeddings → grading → video_processed
daily 06:00 UTC: re-grade open predictions
```

**A search, briefly.** `GET /api/search?q=...` classifies intent (keyword rules first, a small OpenAI model only if the rules don't match). Then it runs keyword and vector search, fuses them with RRF and groups clips by video. The page then calls `GET /api/search/answer` with the top segment ids. The answer is generated from at most 12 segments, with an 8-second LLM timeout, and cached for 24 h per normalised query.

---

## 6. Every component explained

### 6.1 Web app (`web/`)
- **Job:** UI for search, overview dashboard, channels, videos, themes, tickers, TickerFlow, investors, consensus, activity, usage and admin.
- **Stack:** Next.js 16.2, React 19.2, TanStack React Query, Clerk, lightweight-charts (price charts), d3-hierarchy (theme circle pack), Recharts.
- **Key behaviour:** `next.config.ts` rewrites `/api/:path*` to the backend. Tokens come from `web/src/lib/auth-client.ts`. It waits until Clerk is loaded *and* has a session, with an 8-second cap, and shares one in-flight token promise for 5 s across parallel queries. React Query uses a 2-minute `staleTime` and never retries a 401.
- **Note:** the `/compare` page exists but is hidden from the sidebar.

### 6.2 API (`src/main.py`, `src/api/`)
- **Job:** about 70 REST routes across 18 routers.
- **Auth wiring:** most routers are mounted with `Depends(get_current_user)`. `pipeline` and `admin` require admin. The WebSub callback is public but HMAC-checked. `/` and `/health` are public.
- **Startup:** connects the Redis cache, builds the TickerFlow providers and pre-loads the FinBERT ONNX model, to avoid a cold start of about 4 s on the first request.
- **Middleware:** CORS (configured origins plus the `https://.*\.vercel\.app` regex), and `AnalyticsMiddleware`, which logs every request's route, status and duration into `api_request_logs`.
- **Errors:** a global handler returns 500 with `detail` and the exception text.
- **Defaults:** DB pool `pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`. Production runs `uvicorn --workers 4`.

### 6.3 Celery worker and Beat (`src/tasks/`)
- **Job:** run pipeline steps and schedules. Each task bridges into async code with `asyncio.run` and disposes the DB engine afterwards to avoid event-loop mix-ups.
- **Settings:** JSON serialisation, queue `yt_chatter`, `worker_prefetch_multiplier=1`. Production worker `--concurrency=1`; dev `2`.
- **Schedules (UTC):** WebSub renewal every 6 h at :30; grading daily 06:00; analytics rollup daily 01:00; retention cleanup daily 03:30; RSS fallback every `DISCOVERY_FALLBACK_POLL_HOURS` (default 6) at :15.

### 6.4 Discovery and WebSub (`websub_service.py`, `discovery_service.py`)
- Subscribes each channel's feed with a lease of `864000` s (10 days) and renews leases expiring within 24 h.
- Discovery is idempotent: a unique `youtube_video_id` plus `ON CONFLICT DO NOTHING`. A unique `(event_type, youtube_video_id)` constraint stops duplicate activity events.
- **Failure handling:** a failed subscribe sets `websub_status = "failed"`, and the next renewal run retries it.

### 6.5 Transcripts (`src/services/youtube_service.py`)
- Three tiers: `youtube-transcript-api` (manual English, then auto English); Supadata over HTTPS with a 30-second timeout; then yt-dlp audio download (300-second subprocess timeout) and faster-Whisper on CPU with int8.
- Video listing uses `yt-dlp --flat-playlist` and fetches up to `max(5 × wanted, 100)` entries to survive Shorts filtering. It falls back to the YouTube Data API.
- **Clever detail:** Supadata may return milliseconds. The code converts to seconds when `start > 10000` or `duration > 1000`.

### 6.6 Analysis (`src/pipeline/analysis.py`, `src/services/llm_service.py`)
- 30-second chunks; one LLM call per chunk, `max_tokens 4096`, JSON output. OpenAI uses `response_format = json_object` and temperature 0.2.
- FinBERT batch-scores theme narratives and prediction texts, then overwrites the label. The LLM's label is kept in `llm_sentiment` / `llm_direction`.
- `_resolve_ticker` maps company names to tickers with a small fixed dictionary (e.g. "TSMC" → TSM) and accepts any 1-5 letter alphabetic symbol.
- **Failure handling:** a chunk that fails is logged and skipped. The video is still marked processed (see Limitations).

### 6.7 Search (`search_service.py`, `query_router.py`, `search_answer_service.py`, `search_coverage_service.py`)
- Keyword: `plainto_tsquery` + `ts_rank` over a GIN index on `to_tsvector('english', text)`.
- Semantic: cosine distance (`<=>`) over an HNSW index on the 384-dim embeddings.
- Each retriever fetches `min(limit × 4, 100)` candidates. The lists are fused with RRF (k = 60), and each video may contribute at most 4 segments.
- Query routing: keyword heuristics first; otherwise `gpt-5.4-nano` at temperature 0. Intents include sector discovery, ticker narrative, sentiment check and factual search.
- Answers: `gpt-5.4-nano`, ≤ 12 segments of ≤ 400 chars each, minimum 3 segments, `max_completion_tokens 600`, 8-second timeout, a per-query `asyncio.Lock` so identical concurrent queries share one LLM call, and a 24 h cache in `search_answers`. Coverage snapshots are cached for 6 h.

### 6.8 Grading (`market_tracking.py`, `performance_service.py`, `market_data_service.py`)
- Prices come from yfinance. A date that falls on a weekend or holiday rolls forward to the next trading day within 7 days. Details in section 9.

### 6.9 TickerFlow (`src/services/market_chatter/`, `src/pipeline/agents/`, `src/pipeline/graph.py`)
- Collectors for Reddit (OAuth or public JSON), StockTwits, news RSS and X. They run concurrently, with a 15-second timeout per source. Rows are de-duplicated in `raw_content` by SHA-256 content hash.
- A LangGraph graph: validation (lookback, default 7 days; texts < 10 chars dropped) → cleaner (MinHash LSH, Jaccard 0.85, 128 permutations) → FinBERT and LLM narrative **in parallel** → scoring.
- Search uses it for social context, with a 30-second outer timeout wrapped in `asyncio.shield`, so collection keeps running in the background after a timeout.
- `ENABLE_WATCHLIST_WORKER` is `false` by default, and the watchlist task is not in the Beat schedule, so collection is on demand.

### 6.10 HFI (`src/services/hfi/`, `src/pipeline/hfi/`, `src/tasks/hfi_jobs.py`)
- A second LangGraph pipeline: normalise → chunk (4000/400 chars) → entities → thesis (skipped for filings) → embed → portfolio changes → report (only when triggered) → alerts. SEC adapter for filings.
- **Runs on manual trigger only:** `src/api/investors.py` starts it through FastAPI `BackgroundTasks` inside the API process. It is not a Celery job and not scheduled. Production tracks 5 hedge funds.

### 6.11 Auth, analytics, activity
- **Auth:** covered in section 10.
- **Analytics:** usage events, request logs and LLM token usage. Raw rows are kept for `ANALYTICS_RETENTION_DAYS = 180`; daily rollups are kept forever.
- **Activity:** `video_detected`, `video_processed` and `video_failed` events, powering the bell-icon feed.

---

## 7. How the pieces talk to each other

### Main HTTP routes

| Route | Auth | Purpose |
|---|---|---|
| `GET /api/search` | user | Intent routing + hybrid search (`q`, `type=hybrid\|keyword\|semantic`, `limit` 1-100, default 20, `sort=relevance\|recent`) |
| `GET /api/search/answer` | user | Cached AI answer (`q`, `segment_ids`, `limit` 3-20, default 12) |
| `GET /api/search/coverage` | user | Coverage snapshot (`window_days` 7-90, default 14) |
| `GET /api/dashboard/summary` | user | One call for the overview page |
| `GET /api/themes`, `GET /api/themes/stats` | user | Taxonomy tree (narratives excluded unless `include_narratives=true`); counts per level |
| `GET /api/tickers/{ticker}/sentiment-timeline`, `/price-history` | user | Ticker page charts |
| `GET /api/v1/tickers/{symbol}`, `POST .../refresh`, `GET /api/v1/tickerflow/dashboard` | user | TickerFlow |
| `POST /api/pipeline/process-video`, `/ingest-single-video` | admin | Manual triggers |
| `GET/POST /api/websub/callback` | public, HMAC on POST | Hub verification and notifications |
| `POST /api/websub/simulate` | admin | Fake an upload push |
| `GET /api/auth/me` | signed-in | Profile, role, status |
| `GET /health` | public | Environment and which keys are configured (booleans) |

### Celery tasks

| Task | Started by | Does |
|---|---|---|
| `pipeline.handle_websub_notification` | WebSub callback, simulate, RSS poll | Parse Atom, discover videos, enqueue ingest |
| `pipeline.auto_ingest_video` | discovery | Transcript with scheduled retries |
| `pipeline.process_video` | ingest / backfill | Analysis → mapping → embeddings → grading |
| `pipeline.backfill_channel` | admin | Add a channel and its last N videos (default 20) |
| `pipeline.subscribe_channel_websub`, `renew_websub_leases` | backfill, Beat | WebSub leases |
| `pipeline.poll_channels_for_new_videos` | Beat | RSS fallback |
| `pipeline.update_performance` | Beat | Re-grade open predictions |

### Core tables (32 tables in total)

| Table | Key columns |
|---|---|
| `channels` | `youtube_channel_id`, `channel_type`, `websub_status`, `websub_lease_expires_at` |
| `videos` | `youtube_video_id` (unique), `published_at`, `duration_sec`, `transcript_status`, `ingest_status`, `transcript_attempts`, `processed` |
| `transcript_segments` | `video_id`, `start_sec`, `end_sec`, `text`, `embedding vector(384)` |
| `predictions` | `ticker`, `prediction_text`, `direction`, `llm_direction`, `finbert_confidence`, `confidence`, `timeframe_hint`, `accurate` |
| `performance_records` | `price_at_video`, `price_1d/1w/1m`, `return_1d/1w/1m`, `direction_accurate` |
| `theme_hierarchy`, `theme_ticker_mappings`, `theme_mentions` | taxonomy tree and links |
| `speaker_ticker_aggregation` | per channel per ticker mention counts (unique pair) |
| `search_answers` | `query_hash`, payload, created time |
| `activity_events` | unique `(event_type, youtube_video_id)` |
| `api_request_logs`, `usage_events` | analytics |

### Status values

| Field | Values |
|---|---|
| `transcript_status` | `pending`, `fetched`, `failed` |
| `ingest_status` | `discovered`, `awaiting_transcript`, `ready_for_analysis`, `processing`, `completed`, `failed` |
| `websub_status` | `pending`, `active`, `failed`, `disabled` |

### Protocols
HTTPS/JSON between browser, Vercel and API; WebSub (Atom XML + HMAC-SHA1) from Google; Redis as Celery broker and result backend; SQL over asyncpg (app) and psycopg2 (scripts, Alembic).

---

## 8. The contract

**1. Calling the API.** Every user route needs a Clerk session JWT:

```
GET /api/search?q=nvidia%20earnings&type=hybrid&limit=20
Authorization: Bearer <Clerk session JWT>
```

Missing or invalid token: `401`. Non-admin on an admin route: `403`. The token's `azp` (authorized party) must be one of `CLERK_AUTHORIZED_PARTIES`.

**2. The WebSub hub.** Verification (GET) must echo the challenge:

```
GET /api/websub/callback?hub.mode=subscribe&hub.topic=...&hub.challenge=abc123
→ 200 text/plain "abc123"
```

Notification (POST) must be signed when `WEBSUB_SECRET` is set:

```
POST /api/websub/callback
X-Hub-Signature: sha1=<hex HMAC of body>
<feed><entry><yt:videoId>...</yt:videoId><yt:channelId>...</yt:channelId>...</entry></feed>
→ 204 (accepted)  |  403 (bad or missing signature)
```

**3. Simulated upload (admin).**

```json
POST /api/websub/simulate
{ "youtube_channel_id": "UC...", "youtube_video_id": "...", "mode": "full" }
```

`mode = "discovery_only"` creates only the `video_detected` event, with no transcript and no LLM calls.

**4. The LLM extraction contract** (what each chunk must return):

```json
{
  "themes": [{"sector": "Technology", "industry": "Semiconductors", "theme": "AI Chips",
              "narrative": "...", "sentiment": "bullish", "confidence": 0.8}],
  "explicit_tickers": ["NVDA"],
  "implicit_tickers": ["AMD"],
  "predictions": [{"text": "...", "ticker": "NVDA", "direction": "bullish",
                   "timeframe": "next quarter", "confidence": 0.7}],
  "entities": {"people": [], "companies": ["Nvidia"], "indices": []}
}
```

If the response is not valid JSON, the chunk yields an empty result.

**5. The search-answer contract.** The model must return `{"summary", "key_points", "cited_segment_ids"}`. Citations are filtered to the segment ids actually sent, and stray UUIDs in the text are removed or turned into `[1]`, `[2]` markers.

---

## 9. How the core logic works

### 9.1 Grading a prediction

```
price_0  = close on the first trading day ≥ publish date   (within 7 days)
price_h  = close on the first trading day ≥ publish date + h,  h ∈ {1, 7, 30} days
return_h = (price_h − price_0) / price_0 × 100

accurate = return_1w > 0          if direction = bullish
         = return_1w < 0          if direction = bearish
         = |return_1w| < 2.0      if direction = neutral
         = unknown (retry daily)  if return_1w is not available yet
```

**Worked calculation (illustrative prices).** Bearish call, price_0 = 250.00, price_1w = 241.25.
return_1w = (241.25 − 250.00) / 250.00 × 100 = −8.75 / 250 × 100 = **−3.5%**. Bearish and negative, so `accurate = true`. The same move on a neutral call: |−3.5| = 3.5, which is not < 2.0, so `accurate = false`.

Note: every call is graded at 1 week, whatever timeframe the speaker gave. The timeframe is stored (`timeframe_hint`) but not used.

### 9.2 Hybrid search with Reciprocal Rank Fusion

```
rrf(segment) = Σ over lists L containing segment   1 / (k + position_L + 1),   k = 60
```

**Worked calculation.** Segment A is 1st in keyword results (position 0) and 3rd in vector results (position 2):
1/61 + 1/63 = 0.016393 + 0.015873 = **0.032266**.
Segment B is 1st in keyword only: 1/61 = **0.016393**.
A ranks above B: agreement between the two retrievers beats one first place. After sorting, at most 4 segments per video are kept (`max_per_video = 4`) until `limit` is reached.

### 9.3 TickerFlow scores

```
weight_i = sqrt(max(1, engagement_i))
score_i  = (P_pos,i − P_neg,i + 1) / 2                  # FinBERT probabilities → [0, 1]
RISS     = 100 × Σ score_i·weight_i / Σ weight_i
SMS      = min(100, mentions / 30 × 50)
OCS      = 0.70·RISS + 0.30·SMS
trend    = rising if OCS ≥ 65, falling if OCS ≤ 40, else stable
```

**Worked calculation.** Post 1: engagement 100, P_pos 0.8, P_neg 0.1 → weight 10, score 0.85. Post 2: engagement 4, P_pos 0.1, P_neg 0.7 → weight 2, score 0.20.
RISS = 100 × (8.5 + 0.4) / 12 = **74.2**. SMS = 2 / 30 × 50 = **3.3**. OCS = 0.70 × 74.2 + 0.30 × 3.3 = 51.94 + 0.99 = **52.9**, so trend = **stable**. Low volume pulls a bullish crowd back to "stable".

The 30-mention benchmark is a fixed constant in `agent_scoring.py`, not a measured baseline.

### 9.4 A first approach that failed: the theme tree query

The first `get_theme_hierarchy_tree()` walked the tree with one query per node: 1 for sectors, 1 per sector for industries, 1 per industry for themes, 1 per theme for ticker mappings, plus 1 for narratives. With production data that was 2 + 6 + 14 + 111 = **133** sequential queries. The rewrite loads all nodes in one query, loads ticker mappings with `selectinload` in a second, and builds the tree in memory with a `children_by_parent` dictionary in O(n). The full story is in section 13.

---

## 10. Security and isolation

| Protection | Why |
|---|---|
| Clerk JWT checked on every user router (JWKS by default; optional static PEM with automatic JWKS fallback when the key rotates) | Only signed-in users read data; key rotation does not cause outages |
| `azp` authorized-party check | Stops tokens minted for another site being replayed here |
| `require_admin` on pipeline triggers, admin routes and WebSub simulate | Only admins can spend LLM money or change data |
| Admin role from Clerk public metadata or `ADMIN_CLERK_USER_IDS`, re-synced at most every 60 s | Role changes apply quickly without a Clerk call on every request |
| HMAC-SHA1 check with constant-time compare on the WebSub POST | The callback must be public, so the signature is the only proof it came from the hub |
| CORS allow-list + Vercel regex, tested in `tests/test_cors.py` | Browsers on other origins cannot call the API with credentials |
| SQLAlchemy parameterised queries; `plainto_tsquery` for user text | No SQL injection through search |
| Idempotent inserts (`ON CONFLICT`, unique keys) | Duplicate pushes cannot create duplicate work |
| Secrets via `pydantic-settings` from `.env`; `/health` reports only booleans | Keys are not hard-coded in app code or exposed |
| nginx TLS (Let's Encrypt), HTTP → HTTPS redirect | Encrypted transport |

**Honest gaps:**
1. **Secrets in the repo.** `docker-compose.prod.yml` contains a hard-coded database password, and `users.csv` (names, emails, passwords for pilot accounts) is committed. Both must be rotated and removed from git history.
2. If `WEBSUB_SECRET` is empty, signature checks are skipped (logged as a warning). This is fine for local dev and dangerous in production.
3. No rate limiting on the API. Search and answers call paid LLM APIs, so one signed-in user could run up cost.
4. The global error handler returns `str(exc)` to the client, which can leak internals.
5. Open signup means anyone can create an account and use the LLM-backed endpoints.
6. All data is shared between users; there is no per-user data isolation beyond personal usage stats. That is intended for a public research tool, but worth knowing.
7. The latency audit recorded thousands of bot probes (`/.env`, `/.aws/credentials`) hitting nginx in one week.

---

## 11. Deployment

```
                      ┌──────────────────────┐
  Browser ──HTTPS──▶  │ Vercel: Next.js app  │
                      └─────────┬────────────┘
                                │ /api/* rewrite (HTTPS)
                                ▼
┌──────────────────────── single GCP VM ────────────────────────────┐
│  host nginx (Let's Encrypt TLS, gzip)  ──▶  :8000                 │
│                                                                   │
│  Docker Compose (docker-compose.prod.yml, .env.prod)              │
│   ├─ api      uvicorn src.main:app --workers 4                    │
│   ├─ worker   celery worker --concurrency=1                       │
│   ├─ beat     celery beat                                         │
│   ├─ postgres pgvector/pgvector:pg16 (shared_buffers 512MB,       │
│   │           max_connections 100)                                │
│   └─ redis    redis:7-alpine                                      │
└───────────────────────────────────────────────────────────────────┘
        ▲ Google WebSub hub POSTs     ▼ OpenAI, YouTube, Supadata, yfinance, Clerk
```

**How a deploy happens** (`.github/workflows/deploy.yml`): on a push to `master` that touches `src/`, `alembic/`, `Dockerfile`, `docker-compose.prod.yml`, `pyproject.toml` or `uv.lock` (or on manual dispatch):
1. CI runs `ruff check` and `ruff format --check`. It does **not** run pytest.
2. CI SSHes into the VM and runs, in `/opt/yt-chatter`: `git pull`, `docker builder prune -af` and `docker image prune -af` to free disk, `docker compose up -d --build`, then `alembic upgrade head` inside the `api` container.

The VM setup is in `docs/gcp_migration.md`. That runbook specifies 4 vCPU / 8 GB / 30 GB SSD on Ubuntu 24.04, and a static IP with ports 80/443 open.

**How hosting changed** (from git history and docs): the database was first on Aiven (the August latency audit found it in a different region from the VM), then on GCP Cloud SQL. I moved off Aiven because of free-trial limits. In October 2026 Postgres and Redis moved into containers on the same VM (commit `8d07b46`).

**Trade-offs:**

| Benefit | Cost |
|---|---|
| One VM: cheap, simple, the database sits next to the API (no cross-region round trips) | Single point of failure; no automatic failover; database backups are manual (`pg_dump` in the runbook) |
| Push-to-deploy over SSH | Rebuilds on the live box, so each deploy has a short downtime |
| Frontend on Vercel | One extra network hop from Vercel's region to the VM |

---

## 12. Technology choices and why

I did not compare these choices formally. The "Why" column gives each technology's relevant property; the last column lists common alternatives, not ones I evaluated.

| Choice | Why (property of the technology) | Common alternative |
|---|---|---|
| FastAPI + async SQLAlchemy | Async I/O fits a service that mostly waits on the DB and external APIs; Pydantic validation at the boundary | Django, Flask |
| Celery + Redis | Mature Python job queue with retries, countdowns and a scheduler (Beat) | RQ, Dramatiq, cloud task queues |
| Postgres 16 + pgvector | Relational data, full-text search and vectors in one database | Separate vector DB (Pinecone, Qdrant), Elasticsearch |
| HNSW index | Fast approximate nearest-neighbour search without a training step | IVFFlat |
| RRF fusion | Merges ranked lists without calibrating scores across retrievers | Weighted score blending, a learned re-ranker |
| WebSub push + RSS fallback | No YouTube API quota for discovery; near real-time | Polling the YouTube Data API |
| Three-tier transcripts | Free captions first; paid API only when needed; local Whisper as last resort | Always running ASR |
| OpenAI for extraction in production | Chosen through the provider interface; Anthropic is used only when its key is set | Self-hosted LLM |
| FinBERT ONNX on CPU | Finance-tuned sentiment, deterministic, no per-call API cost | Using the LLM's own label |
| LangGraph (TickerFlow, HFI) | Explicit graph with parallel branches and state reducers | Plain async functions |
| Clerk | Hosted auth with Google sign-in and JWT verification | Auth0, Supabase Auth, NextAuth |
| Next.js on Vercel | Managed hosting and rewrites for the API | Self-hosted React SPA |
| Single VM with Docker Compose | Low cost and low operational effort at pilot scale | Managed DB + Cloud Run / Kubernetes |

---

## 13. Real problems I hit and how I solved them

### 13.1 The 15-20 second dashboard (full story)

**Situation.** In late August 2026 the production dashboard took 15-20 s to load. The frontend was on Vercel; the API ran on a GCP VM in Singapore with a single uvicorn worker; the database was on Aiven in another region.

**Task.** Find whether the delay was frontend or backend, and fix the real cause.

**Action.**
1. I ran a production latency audit with the help of an AI coding assistant (`docs/prod-latency-audit-2026-08-27.md`; the session is in `api_performance_chat.md`). It used Carry's own request logs: `AnalyticsMiddleware` records the duration of every API request in `api_request_logs`. Over 7 days, `GET /api/themes` had **p50 1.5 s, p95 40.1 s, max 55.9 s**. Even the fastest successful response took 19.6 s.
2. **Cause 1: an N+1 query.** `get_theme_hierarchy_tree()` ran 133 sequential queries and returned 2,826 nodes (about 1.1 MB of JSON). The dashboard only needed `themes.length`.
3. **Cause 2: distance.** Every query crossed regions (about 45 ms per round trip), so 133 × 45 ms ≈ 6.0 s in network time alone.
4. **Cause 3: one worker.** While Python built and serialised the 1 MB response, other dashboard requests on the same worker waited. `GET /api/channels` returns 2 rows and executes in 0.15 ms, yet had p95 30.5 s.
5. **Fix** (commit `7c6ae49`, the same day):
   - Rewrote the tree builder: 2 queries plus an in-memory build. Narratives are excluded unless requested.
   - Added `GET /api/themes/stats` (counts per level) and `GET /api/dashboard/summary`. The dashboard now makes one call instead of five.
   - Set `uvicorn --workers 4`.
   - Added migration `008` with indexes on `theme_hierarchy.level` and `videos.published_at`, nginx gzip, and `Cache-Control` headers (60 s on themes, 30 s on the summary).
   - Frontend: shared token promise, no retry on 401, `staleTime` 2 minutes.
   - Fixed analytics so requests are attributed to the right user (`request.state.user_id`); before this, every logged request had no user.
6. Later the database moved next to the API on the same VM, which removed the cross-region round trips.

**Result.** The structural causes were removed: 133 queries down to 2, five dashboard calls down to one, four workers instead of one, and the database co-located. **I did not measure latency again after the fix**, so I have no "after" number. In the same audit, `/api/search` had p50 18.0 s; it was not part of this fix and was not re-measured.

**What I learned.** Log request durations from day one. Without `api_request_logs` I would have been guessing. Also, measure after the fix, not only before.

### 13.2 Search answers cached from the wrong query

**Cause.** AI answers are cached per query for 24 h. The search page kept showing the previous results while new ones loaded (React Query `keepPreviousData`). So an MSFT answer request could be sent with NVDA's segment ids, and the cache then stored a "no information" answer under MSFT.
**Fix** (commit `bed302e`). Each cached answer now stores `source_segment_ids`. On a cache hit with a different segment set, the entry is deleted and the answer regenerated. Legacy entries with a "doesn't mention" fallback are also re-generated. The same commit cleans raw UUID citations out of the text.

### 13.3 Every video had no publish date

**Cause.** `youtube_service.py` never requested `snippet.publishedAt`, so every ingested video had `published_at = NULL`. Grading needs the publish date, so no prediction could be graded, and timelines were empty.
**Fix** (commit `88c597f`). Read `publishedAt` from the Data API, prefer it over yt-dlp's often-missing timestamp, and add `scripts/backfill_published_at.py` to repair old rows.

### 13.4 ETFs leaking into stock data

**Cause.** The LLM sometimes returned ETFs (SPY, XLF) as tickers for personal creators, and suggested ETFs as theme tickers, so ETFs appeared in "top stocks".
**Fix** (commits `2b09cfb`, `63f9cd6`). An ETF mapping service (`data/etf_mappings.json`) plus a write-time rule: individual channels keep stocks only, institutional channels keep ETFs only. A 0.85 minimum relevance for LLM-suggested theme tickers, and a prompt rule against assigning competitors' tickers. `scripts/cleanup_etf_leak.py` repaired existing rows.

### 13.5 Spurious 401s after sign-in

**Cause.** After a sign-in redirect, `window.Clerk.loaded` became true before `window.Clerk.session` existed. The first batch of API calls went out with no token and failed with 401.
**Fix** (commit `1cec194`). Wait for both `loaded` and `session` (8-second cap), share one token promise across parallel queries, and never retry a 401.

### 13.6 A migration that broke the deploy chain

**Cause.** Migration `008_add_performance_indexes` first pointed `down_revision` at `f8a92b113478`, a revision that already had a child. That gave Alembic two heads, so `alembic upgrade head` in the deploy could not run.
**Fix** (commit `4eef7ad`). Point it at `007`, restoring one linear chain (001 → … → 009).

### 13.7 Slow social context in search

**Cause.** Search enriches stock results with TickerFlow data collected on demand from several sites. A slow source could stall the request.
**Fix** (commits `5d52768`, `50e30c5`). Collectors run concurrently, with a 15-second timeout per source and a 30-second outer timeout. The outer wait uses `asyncio.shield`, so on timeout the search returns without social data and the collection continues in the background. FinBERT is pre-loaded at startup to avoid a cold start of about 4 s.

---

## 14. Real results

**What was measured, and how.** The only measured performance numbers are the *before* numbers in the August 2026 audit. They come from production request logs over 7 days (2026-08-20 to 2026-08-27). Duration is measured inside FastAPI around the handler: it includes auth, DB and serialisation, but not nginx or the network to the user.

| Measurement | Value | Source / caveat |
|---|---|---|
| `GET /api/themes` p50 / p95 / max | 1.5 s / 40.1 s / 55.9 s | 78 requests; includes fast 401/403 failures, so successful-only was worse (avg 32.1 s over 32 requests) |
| Fastest successful `/api/themes` | 19.6 s | Matches the 15-20 s users reported |
| `GET /api/channels` p95 | 30.5 s | 2-row table; shows queueing, not query cost |
| `GET /api/search` p50 / p95 | 18.0 s / 25.3 s | Only 11 requests; not addressed by the fix |
| Queries per `/api/themes` call | 133 → 2 | Counted from code before and after `7c6ae49` |
| N+1 vs single-query test | 1,987 ms vs 716 ms | Run from a laptop in Bengaluru close to the DB, not from the server |
| After-fix latency | not measured | — |

**Verified behaviour:**
- `uv run pytest` passes: **130 tests** in about 23 s (run for this report, offline, no paid APIs). They cover search grouping and RRF, answer caching, WebSub, discovery, auth, CORS, ETF mapping, ticker extraction, the LangGraph pipeline and the collectors.
- **Production content** (as reported by me): 5 YouTube channels, 100 videos, 5 hedge funds in HFI.

**Pilot.** 10 users, recruited through friends, several of them interning at or connected to private-equity firms. Feedback was qualitative and positive; there was no survey and no usage metric. One user wrote that for direct-equity investors and PMS (portfolio management service) and mutual-fund managers this "can be a great tool and hence a good problem to solve". They asked for a single summary report per topic, e.g. "78 videos over the last 2 weeks: 55 positive, 5 neutral, 18 negative" (their illustrative example, not Carry data). They also offered to give better feedback once they and colleagues used it regularly.

**Why the numbers look this way.** The before numbers are dominated by queueing and round trips, not by query execution time (single-table `EXPLAIN` times were under 2 ms). That is why the fix targeted query count, workers and location rather than SQL tuning.

---

## 15. Limitations

1. **No after-fix measurement.** Fix: rerun the same `api_request_logs` percentile query for a week and compare.
2. **`/api/search` was 18 s p50 and never diagnosed.** Fix: add per-stage timings (intent LLM call, embedding call, each query, social context) and log them.
3. **Grading is simple.** Everything is graded at 1 week whatever the stated timeframe, and there is no comparison to the market (a bullish call in a rising market is "right" automatically). Fix: use `timeframe_hint`, and grade excess return against SPY or the sector ETF.
4. **FinBERT overwrites the prediction direction.** FinBERT measures the tone of the sentence, which is not always the direction of the call. Fix: keep the LLM direction for predictions and use FinBERT only as a confidence signal, then check both against a labelled sample.
5. **Silent partial processing.** A failed LLM chunk is skipped and the video is still marked processed. Fix: count failed chunks, mark the video `partial`, and retry failed chunks.
6. **Sequential, blocking LLM calls.** One call per 30-second chunk, in order. The SDK clients are synchronous inside async code, and the worker runs one job at a time. A 60-minute video means about 120 calls in a row. Fix: async clients, bounded concurrency, larger chunks.
7. **Dashboard queries are not really concurrent.** `/api/dashboard/summary` uses `asyncio.gather` on one `AsyncSession`; SQLAlchemy's asyncpg adapter serialises them on one connection. Fix: one session per query, or a single combined SQL query.
8. **CI runs only ruff, not tests.** Fix: add `pytest` to `deploy.yml` before deploy.
9. **Committed secrets** (`docker-compose.prod.yml` DB password, `users.csv`). Fix: rotate, purge from history, load from `.env.prod` only.
10. **Single VM, no failover, manual backups.** Fix: scheduled `pg_dump` to object storage first, then managed Postgres.
11. **No rate limiting on LLM-backed routes.** Fix: per-user limits in Redis.
12. **Hard-coded company map** in `_resolve_ticker` (e.g. "OPENAI" → MSFT, "ANTHROPIC" → AMZN, "OIL" → XOM) can attribute calls to the wrong stock. Fix: entity linking against a real ticker list.
13. **Wrong provenance label.** Predictions store `extracted_by = "claude-sonnet-4+finbert"` even though production uses OpenAI. Fix: write the actual provider and model.
14. **Unfinished or unused parts.** HFI runs only on manual trigger inside the API process; the TickerFlow watchlist task is disabled and not scheduled; `/compare` is hidden; `make process-video` and `make backfill` call `python -m src.pipeline.ingestion`, which has no command-line entry point; the "first user becomes admin" comment in config is not implemented; `aiosqlite` and `fredapi` are listed but not used on the main path; the landing page hero shows a mock search UI.

---

## 16. How I would scale it / future work

**What breaks first under load.** The single worker with `concurrency=1` processing videos chunk by chunk. A burst of uploads queues behind one long video. Next is the single VM, where Postgres, Redis, Whisper and the API share CPU and memory.

**In order:**
1. Measure: per-stage timings for search and the pipeline, and the after-fix dashboard numbers.
2. Parallelise extraction: async LLM clients with a concurrency cap; separate Celery queues for transcripts (I/O), Whisper (CPU) and LLM (network).
3. Move Postgres to a managed instance with automated backups, in the same region; add PgBouncer.
4. Run tests in CI; add rate limits; remove committed secrets.
5. Product: the pilot's request for a **topic summary report** (count of videos, positive/neutral/negative split, week-on-week volume). Most of the data already exists in `theme_mentions` and the coverage service.
6. Better grading: benchmark-relative returns and the speaker's own timeframe.

---

## 17. Interview questions and answers

**Q1. What is Carry in one sentence?**
It watches finance YouTube channels, turns each video into searchable, timestamped claims, and grades every stock call against real prices a week later. Social chatter and hedge-fund filings are side engines.

**Q2. How do you detect new videos without burning API quota?**
I subscribe each channel's feed to Google's free WebSub hub. The hub POSTs to my callback when a channel uploads, and I verify an HMAC signature. Because the push can be missed, Celery Beat also polls the channels' RSS feeds every 6 hours, and an `ON CONFLICT DO NOTHING` insert means the push and the poll can never create the same video twice.

**Q3. What happens when there are no captions?**
Three tiers: the free caption API, then Supadata, then I download the audio with yt-dlp and transcribe it locally with faster-Whisper `tiny.en`. Captions often appear late, so failed attempts are retried at 15 minutes, 1 hour, 6 hours and 24 hours before the video is marked failed.

**Q4. Why hybrid search, and why RRF?**
Keyword search is exact for tickers and names; vector search finds paraphrases. RRF merges them by rank, `1/(60 + position)`, so I don't need to make a `ts_rank` score and a cosine similarity comparable. Clips found by both retrievers rise to the top.

**Q5. Why cap results at 4 per video?**
Long videos have many similar segments. Without the cap, one 90-minute episode could fill the whole first page. The cap gives more channels and viewpoints.

**Q6. Walk me through your hardest problem.**
The dashboard took 15-20 s. Request logs showed `/api/themes` at p95 40 s. It ran 133 sequential queries against a database in another region on a single worker, and returned 1.1 MB when the page needed one number. I rewrote it to 2 queries and an in-memory tree, added a stats endpoint and a single dashboard summary endpoint, and went to 4 workers with gzip and indexes.

**Q7. Did it work?**
The causes are gone in code: 133 queries became 2, five calls became one, and the database now runs next to the API. But I did not re-measure after the fix, so I can't give you an after number. That is the first thing I would do.

**Q8. How do you stop the LLM from inventing tickers?**
The prompt asks only for explicit, testable calls and forbids competitor tickers. Then code enforces rules: ETFs are dropped for individual creators and stocks for institutional channels, and LLM-suggested theme tickers need relevance ≥ 0.85. It still isn't perfect; the company-name map is hand-written.

**Q9. Why FinBERT if you already have an LLM?**
FinBERT is a small finance-tuned model that runs on CPU through ONNX, gives the same output for the same input, and costs nothing per call. The code uses it to override the LLM's sentiment label. In hindsight, overriding the prediction direction with sentence tone is questionable, and I'd revisit it.

**Q10. How is a prediction graded?**
Take the closing price on the first trading day on or after the publish date and seven days later. Bullish is correct if the return is positive, bearish if negative, neutral if within ±2%. If the week hasn't passed, it stays open and a daily job retries.

**Q11. Why not just use Elasticsearch or Pinecone?**
I kept keyword and vector search inside Postgres with a GIN and an HNSW index, so all data lives in one database and there is no sync job. At 100 videos that is more than enough. A dedicated engine would make sense at much larger scale.

**Q12. What breaks first under load?**
The video pipeline: one Celery worker with concurrency 1, and one blocking LLM call per 30-second chunk, so about 120 calls in a row for an hour-long video. Then the single VM, which hosts the database, Redis, Whisper and the API together.

**Q13. How is the API secured?**
Clerk JWTs verified with JWKS and an `azp` check on every user route; admin-only routes for anything that spends money; HMAC on the public WebSub callback; a CORS allow-list. The gaps are no rate limiting, and a database password that was committed to the repo, which needs rotating.

**Q14. Why Celery instead of doing the work in the request?**
Processing one video takes many external calls and can take minutes. A queue lets the API return immediately, lets me schedule retries with a countdown, and keeps a crashed job from affecting the website.

**Q15. What would you do differently?**
Measure after every performance fix. Run tests in CI, not only lint. Grade calls against a benchmark and the speaker's timeframe. And keep secrets out of compose files from the start.

**Q16. How did you validate that people want this?**
Ten pilot users, mostly friends in or around private equity. The feedback was positive; one said it fits direct-equity and PMS/mutual-fund managers, and asked for a single summary per topic. That is qualitative; I don't have usage metrics yet.

**Q17. Why is the deployment one VM?**
It's cheap and simple at pilot scale, and putting Postgres on the same box removed the cross-region round trips that hurt latency. The cost is no failover and manual backups. Earlier I had moved the database off Aiven because of free-trial limits.

---

## 18. The 3 weakest points an interviewer is likely to attack

### Weakness 1: the headline performance fix has no "after" number

- **The attack:** "You say you fixed a 40-second p95. What is the p95 now? How do you know your fix worked, and what about search at 18 seconds?"
- **Why it is a fair criticism:** The audit has detailed before numbers from `api_request_logs`, but nothing in the repo or my records measures after commit `7c6ae49`. `/api/search` (p50 18 s) was not part of the fix and was never re-measured or diagnosed.
- **How to answer:** "That's fair: I fixed the causes but didn't re-measure, which I'd do differently. What I can say for certain is structural: the themes endpoint went from 133 sequential queries to 2, the dashboard from five calls to one, the API from one worker to four, and later the database moved next to the API. The logging that found the problem is still running, so verifying it is one percentile query over a week of logs. Search was a separate path I didn't diagnose; I'd add per-stage timings there first."
- **Likely follow-up:** "What would you expect search's bottleneck to be?" *Answer:* "I haven't measured it, so I'd only be guessing. The path makes up to two external calls (an intent LLM call when the heuristics miss, and the query embedding) plus two retrievals and sometimes social collection with a 30-second cap. Per-stage timings would tell me which one it is."

### Weakness 2: "graded predictions" are graded loosely

- **The attack:** "Your pitch is accountability. But a bullish call is 'right' if the stock rose 0.1% in a week when the whole market rose 3%. And you replace the LLM's direction with FinBERT's tone. Is your accuracy number meaningful?"
- **Why it is a fair criticism:** `_evaluate_direction` uses only the sign of the raw 1-week return (±2% band for neutral), with no benchmark. The speaker's timeframe is stored but ignored. In `analysis.py`, FinBERT's sentiment of the prediction sentence overwrites `direction`. Accuracy has never been validated against a labelled sample.
- **How to answer:** "Agreed, the grading is a first version. It's honest about what it measures, direction over one week, but it doesn't separate skill from market drift, and it ignores the speaker's horizon. I didn't document a reason for using FinBERT as the override; I would now keep the LLM's direction and use FinBERT only as a confidence signal. Next steps are grading excess return over SPY or the sector ETF at the stated horizon, and hand-labelling a sample of calls to measure extraction accuracy."
- **Likely follow-up:** "How would you handle 'by end of year'?" *Answer:* "Parse `timeframe_hint` into a target date, keep the call open until then, and grade at that date against the benchmark; calls with no timeframe keep a default horizon."

### Weakness 3: the video pipeline is slow and can fail silently

- **The attack:** "What happens when one LLM call fails in the middle of a video? And how long does a one-hour video take to process?"
- **Why it is a fair criticism:** In `AnalysisPipeline.analyze_video`, a failed chunk is logged and skipped, and the video is still marked `processed = True` and later `completed`. There is no record that it is incomplete. Chunks are processed one after another with synchronous SDK clients, about 120 calls for an hour of video. Production runs one worker with `concurrency=1`. I have no measured processing times, and CI does not run the tests.
- **How to answer:** "Right now a failed chunk is skipped and the video still shows as completed, so data can be silently incomplete. That's a gap. The design is simple: one call per 30-second chunk in sequence, which is fine for five channels but doesn't scale. I'd record failed chunk counts and mark videos as partial with a retry, use async clients with a concurrency limit, split the queues so Whisper doesn't block LLM work, and add timing so I can quote real processing times."
- **Likely follow-up:** "Why 30-second chunks?" *Answer:* "It matched the original plan and keeps each prediction tied to a precise timestamp for the clip link. The trade-off is many calls and less context per call; larger chunks with the timestamps kept inside the text would cut calls a lot."

---

## 19. How to run it

Checked against `Makefile`, `docker-compose.yml`, `pyproject.toml` and `web/package.json`.

**Prerequisites:** Python ≥ 3.12, `uv`, `bun`, Docker, a Clerk application, and API keys (YouTube, OpenAI; Anthropic and Supadata optional).

```bash
cp .env.example .env              # fill YOUTUBE_API_KEY, OPENAI_API_KEY, CLERK_SECRET_KEY, ...
make up-db                        # Postgres (pgvector) + Redis containers
uv sync --extra dev               # Python deps + pytest/ruff
make migrate                      # alembic upgrade head
make seed                         # load data/theme_taxonomy.json

# optional: FinBERT ONNX model (git-ignored)
uv pip install torch "optimum[exporters]"
uv run python scripts/export_finbert_onnx.py

make run                          # API on http://localhost:8000 (docs at /docs)
make worker                       # Celery worker (second terminal)
make beat                         # Celery Beat (third terminal, optional)

cd web && bun install && bun dev  # web on http://localhost:3000
                                  # web/.env.local: NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY, NEXT_PUBLIC_API_URL
```

**Tests and lint:**

```bash
make test     # uv run pytest -v   (130 tests passed when this report was written)
make lint     # ruff check + ruff format --check on src/ and tests/
```

**Trying the automatic path without a real upload:**

```bash
make simulate-websub channel=<CHANNEL_ID> video=<VIDEO_ID> mode=discovery_only
```

Note: `make process-video` and `make backfill` do not work, because `src/pipeline/ingestion.py` has no command-line entry point. Use the admin `/api/pipeline/*` routes instead.

---

## 20. Repository map

```text
.
├── src/
│   ├── main.py                  # FastAPI app, lifespan (cache, FinBERT preload), router wiring
│   ├── config.py                # all settings + defaults (pydantic-settings)
│   ├── database.py              # async engine, pool 10 + overflow 20
│   ├── api/                     # 18 routers: search, dashboard, themes, tickers, websub, pipeline, ...
│   ├── auth/                    # Clerk JWT verification, user provisioning, require_admin
│   ├── analytics/               # request-log middleware, rollups
│   ├── pipeline/
│   │   ├── ingestion.py         # channel/video/transcript ingestion
│   │   ├── analysis.py          # 30 s chunks → LLM → FinBERT override → predictions
│   │   ├── theme_mapping.py     # taxonomy links, 0.85 relevance floor
│   │   ├── embeddings.py        # 384-dim embeddings, batches of 50
│   │   ├── market_tracking.py   # grading entry point
│   │   ├── graph.py, agents/    # TickerFlow LangGraph
│   │   └── hfi/                 # HFI LangGraph
│   ├── services/
│   │   ├── search_service.py    # FTS + pgvector + RRF + per-video cap
│   │   ├── query_router.py      # heuristic → gpt-5.4-nano intent
│   │   ├── search_answer_service.py  # cached AI answers (24 h)
│   │   ├── youtube_service.py   # listing, 3-tier transcripts
│   │   ├── websub_service.py, discovery_service.py
│   │   ├── performance_service.py    # returns + accuracy rule
│   │   ├── finbert_service.py   # ONNX FinBERT
│   │   ├── market_chatter/      # TickerFlow collectors, providers, cache
│   │   └── hfi/                 # investors, SEC adapter, portfolio
│   ├── models/                  # 32 SQLAlchemy tables
│   └── tasks/                   # Celery app + Beat schedule, pipeline tasks, HFI jobs
├── alembic/versions/            # 001–009 + TickerFlow, raw_content, HFI migrations
├── data/                        # theme_taxonomy.json (6 sectors, 14 industries, 32 themes), etf_mappings.json
├── tests/                       # 130 pytest tests
├── web/src/                     # Next.js app: app/(app)/ pages, components/, lib/api.ts, lib/hooks.ts
├── deploy/nginx.conf            # TLS, gzip, proxy to :8000
├── docker-compose.yml           # dev stack
├── docker-compose.prod.yml      # prod: postgres, redis, api, worker, beat
├── Dockerfile                   # uv build, ffmpeg, uvicorn --workers 4
├── .github/workflows/deploy.yml # ruff, then SSH deploy
└── docs/                        # latency audit, GCP runbook, deep dives
```

---

## 21. Glossary

- **Activity event**: a row that drives the bell-icon feed (`video_detected`, `video_processed`, `video_failed`).
- **Alembic**: database migration tool for SQLAlchemy.
- **azp**: JWT claim naming the site the token was issued for.
- **Beat**: Celery's scheduler.
- **Celery**: Python background-job queue.
- **Chunk**: ~30 seconds of transcript sent to the LLM in one call.
- **Clerk**: hosted authentication service.
- **Cosine distance**: 1 − cosine similarity between two vectors.
- **Embedding**: vector representing a text's meaning.
- **ETF**: a fund traded as a single ticker.
- **FinBERT**: BERT model fine-tuned for financial sentiment.
- **GIN index**: Postgres index type used for full-text search.
- **HFI**: Hedge Fund Intelligence, Carry's fund-tracking engine.
- **HMAC**: keyed hash proving a message came from someone holding the secret.
- **HNSW**: graph-based approximate nearest-neighbour index.
- **Idempotent**: safe to run twice with the same result.
- **JWKS**: published set of public keys used to verify JWTs.
- **LangGraph**: library for building LLM workflows as graphs.
- **MinHash LSH**: fast near-duplicate detection.
- **N+1 query**: one query for a list plus one per item.
- **OCS / RISS / SMS**: TickerFlow composite / sentiment / mention scores.
- **ONNX**: portable model format for fast CPU inference.
- **p95**: latency that 95% of requests beat.
- **pgvector**: Postgres extension for vectors.
- **RRF**: Reciprocal Rank Fusion.
- **RTT**: round-trip time.
- **Short**: YouTube vertical video; skipped by Carry.
- **TickerFlow**: Carry's social-sentiment engine.
- **WebSub**: push-notification protocol used by YouTube feeds.
- **Whisper**: speech-to-text model (faster-whisper implementation).

---

## 22. Numbers worth remembering

| Figure | Value |
|---|---|
| Dashboard load before fix | 15-20 s observed |
| `/api/themes` before fix (7 days of logs) | p50 1.5 s, p95 40.1 s, max 55.9 s |
| Queries per themes call | 133 → 2 |
| Cross-region RTT at audit | ~45 ms (133 × 45 ms ≈ 6 s) |
| Themes payload | ~1.1 MB, 2,826 nodes |
| `/api/search` at audit | p50 18.0 s (not fixed, not re-measured) |
| uvicorn workers | 1 → 4 |
| Transcript retries | 0, 15, 60, 360, 1440 min |
| RSS fallback | every 6 h |
| WebSub lease | 10 days, renewed 24 h before expiry |
| Chunk size | 30 s |
| Embeddings | `text-embedding-3-small`, 384 dims, batches of 50 |
| RRF k / per-video cap / candidate pool | 60 / 4 / min(4 × limit, 100) |
| Answer: max segments / timeout / cache | 12 / 8 s / 24 h |
| Coverage cache | 6 h |
| Grading | 1-week return; neutral band ±2% |
| Shorts filter | ≤ 180 s or `#short(s)` |
| Theme ticker relevance floor | 0.85 |
| OCS | 0.70·RISS + 0.30·SMS; rising ≥ 65, falling ≤ 40 |
| Social timeouts | 15 s per source, 30 s outer |
| Tests | 130 passing |
| Production content | 5 channels, 100 videos, 5 hedge funds |
| Pilot | 10 users, qualitative feedback |
