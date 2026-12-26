# Build state

uv installed the locked environment on Python 3.13. Local verification exercised the service suite, mocked provider extraction, official MCP client, login and multi-turn checkout, and 40 cases. Playwright Chromium passed at 1280×900 and 390×844, including stale preview rejection and cancellation over SSE. Microphone availability was checked through the UI only.

Groq returned a validated extraction through chat with openai/gpt-oss-20b. The smoke test saw a preview and placed a simulated order only after confirmation. A prior 40-case run used Groq on 5 requests and local rules elsewhere, and failed the strict provider check. The completion limit was increased and reasoning effort reduced before the successful smoke test. The latest summary is the deterministic local release run. GitHub Actions passed on the initial public commit. The free Render blueprint needs an authenticated hosting account.

1. Harden session handling and rate limits. Add idempotent turn receipts and durable audit logs before scaling. Store sensitive pending actions separately. Use the profile API for custom coordinates. UI address text alone does not geocode.
2. Verify hosted CI and volume persistence after container replacement. Review catalogue redistribution terms. Do not add data/ to public Git.
3. Initialize a public GitHub repository after the unlock and deploy with persistent storage. No remote repository or public URL exists yet. Run the remote smoke test and verify incognito before locking any submission.
