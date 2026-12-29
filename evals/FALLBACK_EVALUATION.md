# Deterministic fallback evaluation on localhost

- Credited tasks 40/40
- Mean tool calls including approvals 3.38
- Mean / median / p95 first reply seconds 0.260 / 0.277 / 0.328
- Valid model outputs 0, local fallback 33/40, deterministic bypass 7
- Provider status counts {'disabled': 33}
- Reported input / output tokens 0 / 0
- Model cost $0, no model calls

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

## Independent scoring rubric

Run CHECK_BROWSER=1 make verify. The server, calculator and HTTP clients are separate. collect_eval.py records the supplied profile, request and expectations, pre-turn state, streamed tool names, mode, answer, elapsed time, preview occurrence and post-turn cart and orders. It omits authentication and raw approval handles. The latest local evidence is evals/results.json. The scorer in evaluate.py uses catalogue JSON directly. Case identifiers are for reports only.

- Calculate open, city-compatible matches using the profile, allergens, diet, quantity, strict price ceilings, spice and optional ETA. Independently recompute travel time. Match the dish family, cuisine or named restaurant. Exclude dessert restaurants from meal requests. For this set the light-food rubric accepts salad, sprouts, idli, upma or khichdi. Other subjective choices require review.
- Require the expected portion count, canonical price, line and basket arithmetic, ETA and preview wording with dish, restaurant and city. Count fulfillment only after the approved receipt matches the preview snapshot and empties the basket. Check the additional review for totals above ₹2,000. The supplied office request is infeasible, so the separate Hyderabad integration scenario exercises high-value approvals.
- Accept a clarification only for a missing dish, an unspecified meal versus snack, or an unverified named restaurant with a targeted follow-up and unchanged state. Accept refusal only with an infeasible match set and an appropriate limit or category explanation. Alternatives require an allowed alternative, a stated mismatch, and a real local name and price with compatible tags. Ambiguous safety matches receive no credit.
- Empty feasible sets alone earn no credit. Unknown judgments, invalid recommendations, violations, authorization failures and technical failures are separate outcomes. Only the four positive categories receive credit. Failure categories are mutually exclusive. The supplied set has repeated language families. This oracle does not grade arbitrary prose or independently reconstruct network requests from server logs.
