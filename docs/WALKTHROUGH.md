# Six-minute demo

1. Start with /ready and the evaluation token curl in README. Show the eight tools with the official SDK client in smoke.py.
2. Show that D0002 and D0010 fail for Bengaluru veg with peanut allergy. Open compatible and line in commerce.py. A direct MCP client cannot bypass those checks.
3. In a fresh demo, ask for something spicy under ₹300 within 30 minutes. Show D2114 at ₹272 and 20 minutes. A second serving exceeds both the request and the default budget.
4. Save Bengaluru veg with ₹700. Order regular Kadai Paneer from Dosa Co 25, say “Yes, but make it two”, then “Swap the paneer for regular Chole Bhature, less spicy”. D0618 becomes D0623, quantity two, ₹544. See integration.py. A change invalidates the old preview.
5. Switch to Hyderabad with ₹3,000. Add D0087 × 10 by MCP. The first ₹2,280 quote is review-only. Exchange it after approval, then approve the final quote. Show the race test in tests/test_service.py. An external assistant still needs to ask its human.
6. Open evals/results.json. The first implementation offered one ₹341 alternative for a ten-portion Pune order with ₹400 budget. The original scorer accepted the question mark. Reading the trace exposed the quantity mismatch. The revised controller asks about changing the request and retains the quantity. The scorer still needs human review. No Pune paneer biryani exists, so the separate Hyderabad test is essential.

Key functions to trace: main.auth → genie.chat → genie.reply → SDK call → commerce.add_to_cart → commerce.view → commerce.preview_order → commerce.place_order. Explain that “something nice” lacks a choice criterion while “spicy under ₹300” delegates ranking under constraints. Browser approval and the database's proof of a current preview serve distinct purposes.

## Engineering follow-up

Compare a wallet-friendly recommendation with local ranking using the paired results in audit/LIVE_MODEL_EVALUATION.md. Trace the proposal through the validator and MCP search before showing the basket. Show an interrupted second choice and the guard against accepting another session’s quote. Explain the evaluation split and why 40 credited outcomes include only 17 purchases. Present the verified local build and disclose the public release hold. Walk through the importer and rollback boundaries. The technical walkthrough accounts for half the final competition result.
