# Executed scenarios

## Browser

Counted 24 distinct scenario groups once across runs. Console/network records are in evidence. Expected failures include initial 401, incorrect passwords, duplicate signup, a profile conflict, invalid fields and an intentionally aborted chat. The following are functional groups, not a count of clicks.

| Runner | Scenarios | Evidence |
|---|---|---|
| accounts.py | 1 invalid fields, 2 registration, 3 profile persistence, 4 isolation across three contexts, 5 token creation and revocation, 6 declined conflicting changes, 7 logout/back, 8 duplicate account, 9 wrong then correct password, 10 session loss, 11 isolated demos | accounts.log |
| journey.py | 12 greeting and discovery, 13 menu search and filters, 14 quantity and removal, 15 keep and return to restaurant, 16 basket query and no-op save, 17 decline then confirm, 18 cancel, 19 reload and full timeline, 20 delivered reorder and login | after.log |
| recovery.py | 21 three R001 dishes and accepted switch, 22 clear and interrupted chat, 23 double click, 24 profile validation | recovery.log |
| browser_test.py | Additional repeat runs of checkout, stale button and cancellation | check.log, remote-retry.log |

## Conversation and transactions

- turns.jsonl records 51 single prompts, 95 turns in 25 sequences, 19 Hinglish turns and 300 social turns. The 30 social texts ran in ten contexts. Two contexts use separate new empty accounts. The other eight cover an active basket, at cap, near cap, pending review, failed quantity, rejected allergen, unknown restaurant and a recent order.
- supplement.jsonl covers 40 supplied natural requests and 15 review replies. Generic read assertions check for absence of writes. The dosa test additionally checks the actual first dish. Review the replies directly when judging intent.
- commerce.log includes REST lines, totals, quantity bounds, two synthetic budget conflicts, failed replacements, switching, cart invalidation, high-value boundaries and official SDK actions. recover.log records failed inputs, stale profile and quote retries, session approval, revocation, logout and retained receipts. stream.log records open stream termination.
- check.log captures make verify with Chromium. model.log and rank.log contain paired local rules and real Groq runs. The first remote attempt is in baseline/remote.log. Its browser timeout was followed by a successful retry with the test waiting for turn completion.

## Repeat locally

Run from repository root. For the isolated API use PORT=18775 and a unique temporary DB when running sh run.sh through uv. Set BASE=http://127.0.0.1:18775 for each audit script. Run uv run --with playwright python audit/browser_tests/journey.py after, then accounts.py and recovery.py through the same wrapper. Use uv run python for commerce_tests/matrix.py, conversation_tests/probe.py and regression_tests/recover.py and stream.py. Set RESULT=audit/evidence/supplement.jsonl for supplement.py. Provider comparison expects isolated servers on 18773 and 18774, with the private environment supplied only to 18774. Captures stay local.
