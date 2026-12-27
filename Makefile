bootstrap:
	uv sync --locked
	test -f data/dishes.json || uv run python seed.py
dev: bootstrap
	uv run sh run.sh
test:
	uv run env -u DATABASE_URL python -m unittest discover -s tests
verify: bootstrap test
	uv run --no-env-file sh check.sh
smoke:
	uv run python smoke.py
eval:
	uv run python evaluate.py
browser:
	uv run --with playwright playwright install chromium
	uv run --with playwright python browser_test.py

verify-live:
	uv run --env-file .env sh -c '$(MAKE) live-check'
live-check:
	@test -n "$$GROQ_API_KEY" && test -n "$$GROQ_MODEL" || (echo "Export GROQ_API_KEY and GROQ_MODEL"; exit 1)
	REQUIRE_GROQ=1 $(MAKE) verify
