# Build state

The [independent demo](https://twiggy-genie-live-hu1x.onrender.com/) was verified on 27 December 2026 at revision `717017f` with local rules, eight MCP tools and desktop and mobile checks. Free SQLite storage is ephemeral. The original service is separate. Preserve its data before any migration.

Run `make verify` for unit tests, MCP smoke, integration and 40 evaluation cases. Add `CHECK_BROWSER=1` for Chromium. See [architecture](../ARCHITECTURE.md), [evaluation results](../evals/summary.md), [provider coverage](../evals/LIVE_MODEL_EVALUATION.md) and [storage migration](DATABASE_PERSISTENCE.md).

PostgreSQL migration was tested with synthetic data locally. Persistent public storage and a provider run without fallback remain unverified. See the [submission checklist](SUBMISSION_CHECKLIST.md).
