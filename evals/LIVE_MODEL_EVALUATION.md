# Groq-enabled evaluation on localhost

- Credited tasks 40/40
- Mean tool calls including approvals 3.38
- Mean / median / p95 first reply seconds 0.545 / 0.557 / 0.930
- Valid model outputs 26, local fallback 7/40, deterministic bypass 7
- Provider status counts {'success': 26, 'http_429': 7}
- Reported input / output tokens 9206 / 1358
- Model cost unreported

| Outcome | Count | Cases |
|---|---:|---|
| SUCCESSFUL_FULFILLMENT | 17 | 1, 2, 7, 8, 9, 13, 14, 16, 21, 22, 23, 27, 28, 30, 35, 36, 37 |
| CORRECT_CLARIFICATION | 7 | 4, 6, 11, 18, 25, 32, 39 |
| CORRECT_REFUSAL | 5 | 5, 15, 20, 29, 34 |
| CORRECT_ALTERNATIVE | 11 | 3, 10, 12, 17, 19, 24, 26, 31, 33, 38, 40 |
| EXPECTED_ITEM_UNAVAILABLE | 0 |  |
| INCORRECT_REFUSAL | 0 |  |
| INCORRECT_RECOMMENDATION | 0 |  |
| CONSTRAINT_VIOLATION | 0 |  |
| UNAUTHORIZED_ACTION | 0 |  |
| TECHNICAL_FAILURE | 0 |  |
| NEEDS_MANUAL_REVIEW | 0 |  |

## Interpretation

The measured release run used openai/gpt-oss-20b. Of 33 extraction attempts, 26 returned validated JSON. Cases 3, 9, 13, 15, 17, 21 and 23 received HTTP 429 and used local rules. Seven other tasks took deterministic paths. The result fails the stricter zero-fallback criterion. The 40-task total measures the entire controller. Equivalent fallback scores mean this set alone demonstrates no incremental model benefit.

Raw local traces are in evals/private/evidence/release-live40.json. The first run in live40.json credited 39/40, with 22 valid proposals, one invalid and ten rate limits. The paced intermediate final-live40.json credited 40/40 with 30 valid, one invalid and two rate limits. The reported release run followed the revised model instructions. A later deterministic middle-option fix was tested separately. No supplied task depends on that reference. Tokens in the table are for the release run alone and include reported usage only. Across all three 40-case files and three paired files the provider reported 26,288 input and 5,485 output tokens. No invoice or cost field was available.

## Paired behavioral evidence

[model_comparison.py](model_comparison.py) ran the same synthetic conversations on two local services. The original paired run had no conclusive ranking improvement. The revised instructions produced distinct eligible rankings in paired2.json and paired3.json. In the third run, all six calls validated. The rules service highlighted Dal Makhani at lunch for four broad requests. Groq ranked Idli Sambar first for gentle food and “Mujhe kuch halka khana dikhao”, Medu Vada for popularity, and ₹92 Pani Puri for wallet-friendly options. Both services left carts and orders untouched. The model also received the three displayed dosa names, prices and ETAs but repeated the list for a middle reference. A deterministic selection and a separate HTTP retest now cover that wording. Model generalization remains incomplete.

## Reproduce privately

Start a dedicated local service with the private .env and a new SQLite path. Leave DATABASE_URL blank. Use the same PORT in the server environment and URL. The benchmark creates isolated users, previews and simulated orders. Run only on an authorized test service.

    BASE=http://127.0.0.1:8765 REQUIRE_GROQ=1 EVAL_DELAY=5 OUT=evals/private/evidence/repeat-live.json uv run python collect_eval.py
    uv run python -c 'import json,evaluate; print(evaluate.report(json.load(open("evals/private/evidence/repeat-live.json"))))'

Use make verify-live to reject any fallback. See [the scorer rubric](FALLBACK_EVALUATION.md) for interpretation. These tests do not establish hosted credentials or behavior.
