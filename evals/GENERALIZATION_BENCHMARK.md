# Generalization benchmark

The task file [tasks.txt](tasks.txt) was defined before running the new controller. Each line contains a turn sequence, expected final quantity and answer pattern. All sessions use a Bengaluru vegetarian profile with a peanut exclusion and ₹2,000. The HTTP runner records text, tools, quantities by ID, totals and order statuses. It checks mutations, diet, budget, approval, receipt and response patterns. No greeting loop contributes to this set.

| Task numbers | Area | Original automated | Corrected automated |
|---|---|---:|---:|
| 1–20 | Discovery | 16/20 | 17/20 |
| 21–35 | Multi-turn | 10/15 | 15/15 |
| 36–50 | Editing | 15/15 | 15/15 |
| 51–60 | Ambiguous references | 8/10 | 10/10 |
| 61–70 | Hinglish | 8/10 | 10/10 |
| 71–80 | Restrictions | 10/10 | 10/10 |
| 81–90 | Budget and quantities | 10/10 | 10/10 |
| 91–95 | Approval | 5/5 | 5/5 |
| 96–100 | History and tracking | 5/5 | 5/5 |
| All | First checks | 87/100 | 97/100 |

## Failure review

- 1, 12 and 20 still miss the literal acceptance criteria. The dosa has a variant name before “from”. The dataset contains zero eligible local vegetarian salad or biryani dishes for this profile. Both searches reported no matches. Keep all three uncredited. A future task spec should allow variants and verified unavailability.
- 19 lacked a time explanation. 23 lost the price difference. 24 mutated the basket during discovery. 26 lost the intended two selections. 27 forgot the list after an interruption. 31 missed doubling. 58 did not clarify the fourth option. 59 lacked a dish clarification. 62 treated Hinglish discovery as an order. 70 missed the second option.
- After reviewing the original run, [semantic_review.py](semantic_review.py) added identical checks to saved transcripts on both sides. It verifies displayed eligibility and prices, line arithmetic, and selected intermediate meanings in A–F and the Hinglish ordinal case. Original 84/100, intermediate 94/100, corrected 97/100. Newly detected original failures were 21, 22 and 25. The restaurant follow-up, interrupted second choice and dessert refinement respectively failed. The intermediate pair inserted the third selection first. The corrected pair preserves display order.

## Six traced conversations

A selected the fastest of the last three matching offers at ₹286. ₹13 remained under the strict cap and the service found no eligible side. B selected the second displayed dosa after a name question. C kept the cheaper paneer line, replaced the other and saved ₹68. D returned dairy-free alternatives within 25 minutes and stopped without mutation. E retained the original cart while comparing nut-excluded desserts. F added first and third in that order, removed the second basket line and doubled the original first. These examples reflect the recorded lunch period. Clock-dependent results can vary.

## Reproduction

Run from the project root with a local rules server on a fresh port. Create evals/private/evidence before running. Use a new output label to preserve prior results.

    BASE=http://127.0.0.1:8765 uv run python evals/benchmark.py repeat100
    uv run python evals/semantic_review.py repeat100

Local evidence labels include original100, intermediate100, next100, release100 and verified100. To reproduce the original use the checkpoint server at 6df5bd3 with the current harness. The tests are authored, limited proxies with a small number of deeper transcript checks. The same developer inspected failures during tuning. This is not a blind human evaluation.
