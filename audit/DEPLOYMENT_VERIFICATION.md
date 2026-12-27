# Deployment verification

> Release update, 27 December 2026. [Independent demo](https://twiggy-genie-live-hu1x.onrender.com/) at 717017f passed readiness, eight-tool MCP and desktop/mobile checks with local rules. The earlier hold below concerns the original service. Free SQLite storage remains ephemeral.

**Hold deployment.** [Public site](https://twiggy-genie-p5z7.onrender.com/) · [GitHub repository](https://github.com/PremRathod-03/Twiggy-Genie) · [Storage procedure](DATABASE_PERSISTENCE.md)

The recorded public repository creation date is 26 December 2026. Local branch main was checkpointed at 6df5bd3. Remote main was 2e9dbba at inspection. The hosted JavaScript matched cd565e3. SHA-256 of the public /app.js was c0d96dd602cccc2d1b0b51e01c9e24be3fed8c544e5dc382d1d0b82a3d384399. The corrected local file was 8a671549f1394b9d2e35d2f6e27579c79660071222d1d1df1fb91b255b969435. A checksum identifies the asset only. No corrected revision was pushed or deployed.

| Check | Evidence |
|---|---|
| Public GET /health | 120 restaurants, 3,000 dishes. No verification of stored accounts or model. |
| Public token and MCP | Earlier SDK smoke passed on the old build. Automatic approval review rejected a new smoke and browser run because it creates accounts, carts and orders before a safe preservation procedure exists. |
| Public model | No authenticated chat was attempted after that decision. Blueprint variables and successful local API calls cannot verify Render credentials. |
| Public restart | Deliberately withheld because storage is ephemeral. |
| Local Docker | Fresh image built, separate named volume retained a token, basket and receipt through restart. See evidence/restart3.log. |
| Local PostgreSQL | Import and HTTP SDK smoke passed, including the same eight tools. |
| Local browser | Registration, login, demo, Explore, edits, keyboard menu search, switching, approval, cancellation, delivery, recovery and history exercised across audit runs. |

## Release gate

Obtain the frozen export and authorized persistent target described in DATABASE_PERSISTENCE.md. Configure PUBLIC_ORIGIN, DATABASE_URL and private Groq settings together after import. Keep one worker. Verify the same image in staging. Require the owner's explicit permission for synthetic transactions on production. Compare Render's deployed commit and public asset with the reviewed build, verify /ready and repeat the official SDK and fresh-browser journeys. Verify provider events with a controlled non-sensitive request, inspect fallback and compare rankings. Verify an ordinary restart only after durable storage is established. Render Free can sleep and provides no uninterrupted uptime guarantee through 31 January 2027. No submission or uptime commitment was made.
