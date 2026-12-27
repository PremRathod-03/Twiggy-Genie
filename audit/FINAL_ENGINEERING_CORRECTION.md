# Final engineering correction

> Release update, 27 December 2026. [Independent demo](https://twiggy-genie-live-hu1x.onrender.com/) at 717017f passed readiness, eight-tool MCP and desktop/mobile checks with local rules. The earlier hold below concerns the original service. Free SQLite storage remains ephemeral.

**Local release checks passed. Public submission remains blocked.** The original audit checkpoint is 6df5bd3. The recorded pre-change status is in audit/baseline/pre-engineering.txt. The existing application, shared commerce layer, token response and eight-tool SDK contract were preserved. No application data or credentials were published.

## Changes and evidence

- Chat separates bounded suggestion memory from session-checked pending actions. It preserves ordinals across interruptions, supports pair edits, compares replacement prices and stops on changed intent. Guardrails remain in the transaction boundary. Free-form proposals use validated JSON and can refine rankings or ask about a reference. Paired model probes changed four broad rankings. An indirectly phrased middle choice failed in the paired test, then passed the separate deterministic and HTTP retests.
- The independent scorer reads request, expectations, profile and catalogue, inspects before and after state for each turn and checks preview, approval and receipt. [Groq-enabled](LIVE_MODEL_EVALUATION.md) and [local rules](FALLBACK_EVALUATION.md) each credited 40/40. Only 26 release tasks used validated provider output. Seven were rate-limited and seven bypassed inference. The last reference-specific patch was checked separately after the measured live run.
- [100 distinct tasks](GENERALIZATION_BENCHMARK.md) improved from 87 to 97 under initial checks and 84 to 97 under deeper review. All original 520 assertions passed again. Three hundred are repeated social turns. No independent human review is implied.
- The web client refreshes visible basket versions, polls open history, protects pending edits, exposes sticky menu search and keyboard focus, and handles network interruption without automatic checkout retries. Chromium tested multiple widths and observed the full delivery timeline, reauthentication and reorder. A separate browser test verified older cancellation visibility, stale-write rejection and external edits.
- Hinglish multi-turn tests included quantity, vegetarian preference, peanut exclusion, a ₹300 cap, negation and renewed approval. Five injected India time periods prioritized eligible dishes. Speech controls support review and stopping. The browser exposed APIs and briefly reported speaking with zero voices. Neither speech recognition nor audible playback was confirmed. Group ordering was deferred.
- CHECK_BROWSER=1 make verify passed 15 unit tests, the official SDK, login, high-value checkout, 40 cases and desktop and mobile checks. A fresh Docker image preserved session, cart and receipt across a local restart. PostgreSQL 16 preserved synthetic account, quote, basket and order data and passed a concurrent approval race, SDK and integration tests. [Storage procedure](DATABASE_PERSISTENCE.md) and [public verification](DEPLOYMENT_VERIFICATION.md) explain the release hold.

## Evidence map

Local-only evidence includes verified-final.log, verifiedprobe.jsonl, verifiedsupplement.jsonl, verified100.json, final.log, recovery.log, sync.log, hinglish.log, paired3.json, release-live40.json, postgres.log, restart3.log and public-health.log in audit/evidence. Screenshots are under audit/screenshots/final. The latest rules run is evals/results.json. Raw output stays outside public Git.

The [weighted engineering estimate](OFFICIAL_RUBRIC_SCORECARD.md) is 83 core plus 8 provisional bonus points. The separate technical walkthrough contributes half of the final result. [Owner actions and limitations](FINAL_REMAINING_ISSUES.md) remain open. No public rollout or competition form submission occurred.
