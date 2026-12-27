# Database preservation

## Production hold

The Docker image starts a single process. On Render Free, DB points to /store/twiggy.db on the instance filesystem. A directory created in a Dockerfile does not persist mutable data across instance replacement. [Render Free documentation](https://render.com/docs/free) describes loss on idle spin-down, restart and redeploy, and the lack of persistent disks and shell access. The current API exposes individual sessions only. It cannot export every account, verifier, token, quote and receipt. Deploying an export endpoint would first replace the filesystem that needs to be read.

No production backup was obtained. There was no authorized populated target in the connected Neon project search for Twiggy. No infrastructure was purchased or provisioned. Treat production contents as unknown, even after an idle interval. A health check cannot prove the database is empty.

## Rehearsed import

1. Arrange a provider-assisted write freeze and consistent SQLite export with Render support **before** making any service changes. Do not copy a live main file without its journal. Preserve the original and any journal privately. Obtain the owner's authorization for a dedicated, unused free PostgreSQL database. Verify its retention, usage limits, location and SSL requirements.
2. Use the same verified dataset. Put a TLS-enabled direct connection in DATABASE_URL in a private process environment. Run `uv run python migrate.py /secure/source.db /secure/new-backup.db` from the project. Protect the directory with owner-only permissions. Never commit or log a connection string, database or dump.
3. The importer opens SQLite read-only and writes an exclusive 0600 online backup. It checks integrity, foreign keys, profile and limit schemas, cart IDs and order and quote dish/restaurant IDs. It creates fresh tables transactionally, rejects a conflicting schema, compares every column and record including uid and serialized snapshots, advances the identity sequence and writes a schema marker. Keep both copies. Record counts privately. Login sessions and quotes retain their original expiries. Old chat approvals without a matching session require a new preview.
4. With external traffic frozen, run a single isolated candidate against the migrated target. Verify counts, login with a consented account, owner isolation, history, basket and initial ID allocation. Test restart against the same target. Test synthetic orders on a disposable database copy. Do not start when DATABASE_URL is missing. PostgreSQL startup checks the completed migration marker and never silently falls back on an invalid connection.
5. After verification, set the private service variables and deploy the reviewed commit once. Check the deployed revision and /ready before opening writes. Preserve all backup material encrypted outside the application. Recheck after an ordinary restart.

## Rollback

An import failure rolls back the PostgreSQL transaction. Leave the frozen source and both copies untouched. Before opening writes, a rollback can use the verified SQLite backup on a durable compatible host. Never copy it back to Render Free. After writes resume, freeze again and back up PostgreSQL first. Roll back the application to the tested PostgreSQL-compatible revision while keeping the same database. Returning to an older SQLite-only version requires reconciling intervening orders, tokens and account changes and verifying a new export. No automated reverse migration is provided.

## Local evidence

`TEST_POSTGRES` must point to a disposable local PostgreSQL server at 127.0.0.1 with database creation permission. Run `uv run python audit/test_migration.py`. This creates a randomly named test database and synthetic SQLite source. PostgreSQL 16 accepted two users, two tokens, one active quote and one order. Full equality, verifier, cart, ownership denial, new user ID, duplicate import rejection and single placement across 20 concurrent calls passed. Running with `PORT=18782` and `--serve` also passed smoke.py and integration.py over HTTP and MCP. Reinitialization was tested locally. No hosted restart or production reconciliation occurred.
