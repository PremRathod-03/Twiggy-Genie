# Twiggy Genie

[Open the live demo](https://twiggy-genie-p5z7.onrender.com/) · [Readiness check](https://twiggy-genie-p5z7.onrender.com/ready) · [MCP endpoint](https://twiggy-genie-p5z7.onrender.com/mcp)

Allow about a minute for the first visit after inactivity. Choose the fresh demo, select the spicy meal suggestion, review the basket and approve the preview. Open Orders to cancel before preparation. The free service can reset sessions and orders on restart.

For external clients, use Streamable HTTP at `https://twiggy-genie-p5z7.onrender.com/mcp`. Obtain an isolated bearer token with the example below using the public origin in place of localhost.


A local food-ordering simulator for the supplied six-city dataset. No real purchases. Python 3.12 recommended. The web app, REST API and MCP endpoint run together in a single container.

## Browsing and checkout

Explore lists open restaurants with eligible dishes. Use View menu to inspect listed ingredients and restrictions. A basket belongs to one restaurant. Adding a dish elsewhere offers a choice to keep the current basket, return to its menu or start a new basket. For chat discovery, try “show me spicy options” followed by “add the second one”. Review the current basket before approving. Messages display progressively after the controller builds the answer. The optional model proposes filters and ranking, while MCP tools perform commerce actions.

## Start on macOS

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

See .env.example. Export variables explicitly in the shell or set them on the hosting provider. The server does not automatically read a .env file. GROQ_API_KEY and GROQ_MODEL opt into external processing of free-form requests. Use a model supporting JSON output. Without both, or on extraction failure, requests use local rules. Groq JSON extraction passed a live checkout smoke test. Quota exhaustion activates local rules. Do not enter sensitive content. Extraction uses a local food vocabulary and short numbers. Credentials authenticate the HTTP request. Catalogue descriptions are discarded at ingestion. The provider can suggest filters only. Up to three extractions run concurrently with an 800-token completion cap.

## Verification

For opt-in provider evaluation, put GROQ_API_KEY and GROQ_MODEL in a private .env file and run `make verify-live`. This runs synthetic integration turns and the supplied benchmark against Groq and may incur provider charges. The check fails on local fallback or zero successful extractions. Each result records the extraction mode. Use `CHECK_BROWSER=1 make verify` for a local run including desktop and mobile browser tests.


- `make verify` starts an isolated local DB and service on port 8765. Stop the dev server first. Runs unit tests, SDK smoke, multi-turn login tests and all 40 cases.
- Against an already running server, use `make smoke`, `make eval` or `make browser`. The last installs Playwright Chromium. BASE overrides the URL for smoke and eval.
- See [measured results](evals/summary.md), per-case responses generated locally in `evals/results.json`, [architecture](ARCHITECTURE.md) and [walkthrough](docs/WALKTHROUGH.md).

## Feature status

Implemented locally: signup and login, profiles, checkout and isolation, eight MCP tools, catalogue search, simulated delivery and cancellation, streamed replies and tool activity, order history, deterministic English and partial Hinglish, single-item reorder from last delivery. Web UI includes speech input and read aloud where supported. Desktop and mobile Chromium passed checkout and cancellation. Local Docker passed browser and MCP checks and retained orders through a restart. Hosted CI passed. Audio capture remains unverified. No group orders, weather, persistent transcript or guaranteed recovery of interrupted chat. See docs/BUILD_STATE.md for limitations.

## Free deployment

[Deploy this Docker service on Render](https://render.com/deploy?repo=https://github.com/PremRathod-03/Twiggy-Genie). The blueprint selects Free and reads the public URL from Render. Enter GROQ_API_KEY privately when prompted. Free instances sleep after 15 idle minutes and may take about a minute to wake. SQLite sessions and orders can disappear on restart. Use a fresh demo for each presentation. See [Render limitations](https://render.com/docs/free).

## Deployment

For an independent judging URL, run the Dockerfile with one always-on replica, automatic restarts, and a persistent /store mount. Disable idle sleep and keep billing active through **31 January 2027**. Set the health probe to `/ready`. Put GROQ_API_KEY in the service secret settings and GROQ_MODEL in its environment. Local rules continue serving checkout during provider outages. Use a dedicated provider key with a spending limit.

Open the HTTPS root in a clean browser, choose the demo, request a spicy meal and approve the preview. Check order updates and cancellation. Set BASE to the public origin and run `make smoke browser` against the deployed simulator. The submission needs the root URL, the repository URL and the same root with `/mcp` appended for external clients.


With PUBLIC_ORIGIN configured, a single worker limits signup, login and evaluation token creation to 10, 20 and 120 per minute per peer respectively. Chat allows 60 turns and personal token creation allows 10 per minute per user. Configure trusted proxy addresses explicitly at the ingress. Counters reset on restart.

Build with `docker build -t twiggy .` and run a single instance with a persistent writable volume at /store owned by UID 1000. Set PUBLIC_ORIGIN to the exact HTTPS origin without a path. Preserve Host, Authorization and streaming headers. Route the full origin to the container including /mcp, /api and /. Set PORT consistently. Verify /ready, smoke and browser from outside. Use TLS and configure rate limits for signup, token minting and chat before public exposure. Ensure the volume and hosting remain active through 31 January 2027. Do not scale horizontally with the current database and per-process chat locks.

## AI usage log

ChatGPT assisted with architecture and dataset inspection. Codex generated the implementation, test scripts, web assets and documentation and ran the local checks described here. The owner must review and explain the code before any authorship declaration. No human review or submission has been recorded.

