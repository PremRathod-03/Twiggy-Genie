# Twiggy Genie

[Open the live demo](https://twiggy-genie-live-hu1x.onrender.com/) · [Readiness check](https://twiggy-genie-live-hu1x.onrender.com/ready) · [MCP endpoint](https://twiggy-genie-live-hu1x.onrender.com/mcp)

**Public release 717017f** runs on an independent Render Free service with deterministic English and Hinglish ordering. Groq is optional and disabled on this deployment. Use synthetic details only. This simulator does not process real payments or deliveries.

Allow about a minute for the first visit after inactivity. Choose the fresh demo, select the spicy meal suggestion, review the basket and approve the preview. Open Orders to cancel before preparation. The free service can reset sessions and orders on restart.

For external clients, use Streamable HTTP at `https://twiggy-genie-live-hu1x.onrender.com/mcp`. Obtain an isolated bearer token with the example below using the public origin in place of localhost.


The simulator covers 120 restaurants and 3,000 dishes across six cities. Python 3.12 recommended. The web app, REST API and MCP endpoint run together in a single container.

## Browsing and checkout

Explore lists open restaurants with eligible dishes. Use View menu to inspect listed ingredients and restrictions. A basket belongs to one restaurant. Adding a dish elsewhere offers a choice to keep the current basket, return to its menu or start a new basket. For chat discovery, try “show me spicy options” followed by “add the second one”. Review the current basket before approving. Messages display progressively after the controller builds the answer. The optional model proposes filters and ranking, while MCP tools perform commerce actions.

## Quick start

With uv installed, run `make dev` from the repository root and open http://127.0.0.1:8765.

### macOS launcher

Extract the Twiggy-Genie folder under ~/Documents/Projects. From Terminal run

    cd ~/Documents/Projects/Twiggy-Genie
    sh start.command

Requires uv and internet on first installation. Open http://127.0.0.1:8765. Choose **Try a fresh demo** for an isolated account or create an account with an email and a password of at least 10 characters. Demo credentials are random and temporary. Use Preferences to change city, address, diet, exclusions or budget. Compatible edits preserve the basket. Incompatible changes require confirmation to clear it. The address label uses a city pin unless explicit coordinates are supplied via API.

The dataset and per-case traces stay outside Git. Git ignores data/. In a clean clone run `make bootstrap` to download and verify the supplied ZIP, or `uv run python seed.py /path/to/original.zip`. No credentials are needed for the local rules engine.

## Test the actual MCP endpoint

    curl -s http://127.0.0.1:8765/api/eval/token -H 'Content-Type: application/json' -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

Use the returned token as Authorization: Bearer <token> in Inspector, Streamable HTTP, http://127.0.0.1:8765/mcp. Tokens expire after 24 hours. The token response is only {"token":"..."}. Each call creates a new isolated account. For a personal token open Preferences. **Revoke other sessions** revokes all tokens except your current session.

| Tool | Example JSON arguments |
|---|---|
| search_restaurants | {"max_price":299,"max_eta_minutes":30,"min_spice":4} |
| get_menu | {"restaurant_id":"R001"} |
| add_to_cart | {"dish_id":"D0001","quantity":1} |
| view_cart | {} |
| preview_order | {} |
| place_order | {"confirmation_id":"value from READY preview"} |
| track_order | {"order_id":"value from placement"} |
| cancel_order | {"order_id":"value from placement"} |

Use operation set, remove or replace for edits. Supply replace_dish_id for the original line. Above ₹2,000 the first preview returns REVIEW_ONLY. Ask for approval, call preview_order again with prior_confirmation_id, show the READY quote and obtain another approval before placing. Any caller with sufficient credentials and the tokens can perform that exchange. A third-party assistant is responsible for obtaining human consent.

## Configuration

See .env.example. Export variables explicitly in the shell or set them on the hosting provider. The server does not automatically read a .env file. GROQ_API_KEY and GROQ_MODEL opt into external processing of free-form requests. Use a model supporting JSON output. Without both, or on extraction failure, requests use local rules. Groq JSON extraction passed a live checkout smoke test. Quota exhaustion activates local rules. Do not enter sensitive content. Extraction uses a local food vocabulary and short numbers. Credentials authenticate the HTTP request. Catalogue descriptions are discarded at ingestion. The provider proposes filters, ranking and references. Deterministic code validates selections and controls purchases. Up to three extractions run concurrently with an 800-token completion cap.

## Verification

The [Groq-enabled run](evals/LIVE_MODEL_EVALUATION.md) and [local rules run](evals/FALLBACK_EVALUATION.md) each credited 40/40 supplied tasks, including 17 approved simulated purchases, seven clarifications, five refusals and eleven alternatives. Groq supplied 26 valid outputs. Seven attempts hit HTTP 429 and seven requests bypassed extraction. The release run reported 9,206 input and 1,358 output tokens. Cost was unavailable. The [100-task benchmark](evals/GENERALIZATION_BENCHMARK.md) improved from 87 to 97 on its original checks and from 84 to 97 with additional transcript checks.

For local supplementary tests, run `mkdir -p evals/private/evidence evals/private/screenshots/final` first. Start a separate local application and export BASE=http://127.0.0.1:8765. Use isolated storage. These tests write synthetic data.

    uv run python evals/benchmark.py repeat100
    uv run python evals/semantic_review.py repeat100
    uv run python tests/conversation.py
    uv run --with playwright python tests/browser_sync.py
    uv run --with playwright python tests/browser_journey.py final


For opt-in provider evaluation, put GROQ_API_KEY and GROQ_MODEL in a private .env file and run `make verify-live`. This runs synthetic integration turns and the supplied benchmark against Groq and may incur provider charges. The check fails on local fallback or zero successful extractions. Each result records the extraction mode. Use `CHECK_BROWSER=1 make verify` for a local run including desktop and mobile browser tests.


- `make verify` starts an isolated local DB and service on port 8765. Stop the dev server first. Runs unit tests, SDK smoke, multi-turn login tests and all 40 cases.
- Against an already running server, use `make smoke`, `make eval` or `make browser`. The last installs Playwright Chromium. BASE overrides the URL for smoke and eval.
- See [measured results](evals/summary.md), per-case responses generated locally in `evals/results.json`, [architecture](ARCHITECTURE.md) and [six-minute demo](docs/WALKTHROUGH.md).

## Feature status

Implemented locally: signup and login, profiles, checkout and isolation, eight MCP tools, catalogue search, simulated delivery and cancellation, streamed replies and tool activity, order history, deterministic English and partial Hinglish, single-item reorder from last delivery. Web UI includes speech input and read aloud where supported. Desktop and mobile Chromium passed checkout and cancellation. Local Docker passed browser and MCP checks and retained orders through a restart. Audio capture remains unverified. No group orders, weather, persistent transcript or guaranteed recovery of interrupted chat.

## Deployment

Render Free can lose local SQLite state on restart, replacement or idle spin-down. For a durable installation, follow the [migration and rollback instructions](docs/DATABASE_PERSISTENCE.md) before changing a populated service. Free hosting cannot guarantee continuous availability. Local SQLite uses DB. An explicitly configured DATABASE_URL selects a previously migrated PostgreSQL target. Keep secrets out of .env.example, source control, logs and screenshots. Configure Groq in private service settings.

With PUBLIC_ORIGIN configured, a single worker limits signup, login and evaluation token creation to 10, 20 and 120 per minute per peer respectively. Chat allows 60 turns and personal token creation allows 10 per minute per user. Configure trusted proxy addresses explicitly at the ingress. Counters reset on restart.

Build with `docker build -t twiggy-engineering:local .` and test a new local volume with `uv run python tests/container_restart.py`. For SQLite use a persistent writable /store owned by UID 1000. Set PUBLIC_ORIGIN to the exact HTTPS origin without a path. Preserve Host, Authorization and streaming headers. Route the full origin to the container including /mcp, /api and /. Set PORT consistently. Verify /ready, smoke and browser from outside. Use TLS and configure rate limits for signup, token minting and chat before public exposure. Ensure the volume and hosting remain active through 31 January 2027. Do not scale horizontally with the current database and per-process chat locks.

## AI usage log

ChatGPT assisted with architecture and dataset inspection. Codex generated the implementation, test scripts, web assets and documentation and ran the local checks described here. The owner must review and explain the code before any authorship declaration.

Codex assisted with the final engineering pass, including structured Groq proposals, dialogue memory, evaluation logic, synthetic benchmarks, browser tests and migration tests.

### Optional local dictation

Run `uv run python setup_voice.py` once from the project root, then refresh the local app. The setup downloads and checks the vosk-browser 0.0.8 library and Vosk Indian English model 0.4. Generated speech assets stay out of Git. Docker prepares them during the build. With those assets available, Mic loads the model into the browser on first use and processes audio in the tab. Allow microphone access on localhost or HTTPS. Stop speaking or tap Stop, check the editable transcript, then send it. Without the assets, the app uses browser speech recognition where available, which can depend on a remote service.
