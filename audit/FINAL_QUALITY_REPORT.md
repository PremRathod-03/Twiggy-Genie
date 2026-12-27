# Twiggy Genie quality audit

## Decision

The corrected local build is suitable for a supervised demo. Hold the public submission until the corrected build can be deployed without discarding existing data and the hosted provider is verified. The [public service](https://twiggy-genie-p5z7.onrender.com/) passed its original smoke journey and returned 120 restaurants and 3,000 dishes. Its code predates these repairs.

The original build was a visually coherent prototype with an unreliable purchase flow. It combined navigation, product discovery and transactional chat in one feed. Working backend checks concealed errors in everyday use. Fifteen findings were tracked. Three P0 and seven P1 findings passed targeted local retests. Two of four P2 findings are fully corrected, two retain limitations, and one P3 was corrected. Some baseline findings were identified by code inspection and by exercising intermediate builds. They are identified below.

## What changed for customers

- Signup, login, logout, session loss and isolated demos worked with three independent profiles. Tests exercised duplicate email, invalid credentials, password length, refresh, back navigation, reauthentication, token revocation and restoration. Stored passwords use salted scrypt. Cookies are HttpOnly and SameSite Strict with Secure on HTTPS. Server-side ownership checks apply to the REST and MCP paths. A second login previously spent the first login’s preview by saying yes. The same test now leaves zero orders. An open stream ended one second after logout.
- An existing basket used to supply a restaurant filter that made unrelated messages look actionable. The original ₹750 basket triggered an irrelevant budget error on Hi. The corrected flow greeted the customer with both an empty and populated cart, and read the ₹572 total with ₹428 left. Social turns invalidate pending chat consent. Ordering requires a fresh review after a topic change.
- Multiple compatible lines already worked in the service. Explore offered unrelated dishes, exposed raw errors and repeated its results on every click. The revised view groups open restaurants, filters cuisine, price, rating, vegetarian status and ETA, and opens menus with restriction labels. R001 accepted three dishes. One test produced ₹972 total, ₹2,028 remaining and 43 minutes. Repeated additions incremented one line. REST and MCP returned identical snapshots. The browser kept its three lines when switching was declined. Accepting a different restaurant atomically replaced the basket and invalidated the prior quote.
- The desktop sidebar and mobile basket link keep totals reachable. In screenshots at 1440×900, 1280×800, 768×1024 and 390×844, chat, Explore and menu had no horizontal overflow. Menu navigation and grouping improve readability. Long menus require scrolling. Spoken input and output remain unconfirmed despite real control clicks. No accessibility certification was attempted.

[Before](screenshots/before/mixed.png) · [After](screenshots/after/mixed.png) · [Mobile Explore](screenshots/after/explore390.png) · [Menu](screenshots/after/menu1440.png) · [Completed timeline](screenshots/after/delivery.png)

## Engineering evidence

The original and corrected release checks passed 11 unit tests including the 20-way checkout race, 96,000 eligibility comparisons, login and high-value conversation checks, and the official eight-tool SDK smoke. The 40 supplied cases scored 34 conservative and 40 feasibility-aware both times. The evaluator classifies six fixtures by ID and uses question marks and selected families as proxies. It cannot certify user intent. The old remote stale-button test timed out once. Waiting for turn completion before clicking and allowing for HTTPS latency made both remote widths pass. These remote checks covered the earlier service only.

- [Matched probes](reports/comparison.md) show 142/520 before and 520/520 after. There are 51 independent single prompts, 25 sequences with 95 turns, 19 Hinglish prompts, 40 natural questions, 15 approval variations and 300 social repeats. A baseline greeting failed even if it only read the cart. The assertions check selected effects and some answer content. A polite but irrelevant reply may still pass. Review of actual text caught gulab jamun appearing for a dosa query. A stronger assertion now verifies the first result. Complicated substitutions and interrupted references remain unreliable.
- Live Groq on the local service changed the ranking for “recommend something gentle with less heat”. The first result changed from Rava Upma to Idli Sambar. Synthetic checkout passed with the Groq mode event. Ranking only reorders eligible matches. The backend retains control of totals, eligibility, owner and consent. Actual commerce runs via the HTTP MCP SDK. The streamed answer consists of progressively displayed words following extraction and tool execution. The 40-case release run used local rules. Hosted provider usage remains unconfirmed.
- Diet, Jain, egg and declared allergen checks were tested across all dishes. The price fixtures rejected ₹300+₹250 and ₹400+₹150 under ₹500 without changing the original line. ₹1,999 and ₹2,000 returned READY, ₹2,001 required review. D0087 × 10 cost ₹2,280 and required two approvals with ₹3,000 available. ₹400 blocked it. A failed replacement preserved the prior snapshot. Unlisted ingredients and cross-contact cannot be verified.
- The full 80-second browser run observed placement, acceptance, preparation, dispatch and delivery. A refresh after acceptance preserved progress. Early cancellation succeeded and later cancellation was refused. Order history retained both records. Reordering after delivery and reauthentication succeeded. The mixed history initially caused a lock because a SQLite cursor survived a transaction. Fetching its rows before the next MCP operation fixed the reproducer.

[Browser, API and model evidence index](TEST_MATRIX.md) · [Before and after](BEFORE_AFTER.md) · [Remaining issues](REMAINING_ISSUES.md)

## Defects and corrections

| Defect ID | Severity | Original behavior | Expected behavior | Root cause | Modified files | Correction | Regression test | Browser revalidation | Final status |
|---|---|---|---|---|---|---|---|---|---|
|01|P0|Saving identical settings erased food|Retain compatible lines|Unconditional SQL reset|main.py, app.js|Recheck basket and require versioned consent on conflict|recover.py|Unchanged save, cancel, address edit|Fixed locally|
|02|P0|Another login could use pending text approval|Require reviewing session|User-wide quote pointer|genie.py|Bind stage to token digest|approval.py and recover.py|Two HTTP logins before and after|Fixed locally|
|03|P0|Open delivery stream continued after revocation|Stop updates|Authentication checked only at connect|main.py|Recheck each tick|stream.py|HTTP stream closed in one second|Fixed locally|
|04|P1|Hi and total tried adding another dish|Conversation and queries leave cart intact|Inherited restaurant counted as food intent|genie.py|Route social and basket queries first|probe.py|before and after logs|Fixed locally|
|05|P1|Spicy preference triggered checkout|Return options for discovery|Default add branch|genie.py|Separate browsing and validated selection|probe.py|Chat screenshots|Fixed for tested language|
|06|P1|Second choice lost prior constraints|Select displayed row|No option memory|genie.py|Keep option IDs, version and filters|probe.py|HTTP chat sequences|Fixed for tested paths|
|07|P1|No safe restaurant change|Keep or switch atomically|Independent Explore buttons|commerce.py, main.py, app.js|Versioned validated switch|matrix.py|Cancel, current menu, accept|Fixed locally|
|08|P1|Reorder locked SQLite with multiple orders|Recheck last delivery|Open history cursor during next tool write|genie.py|Fetch rows before calling MCP|journey.py|Delivered reorder|Fixed locally|
|09|P1|Cheapest dosa returned dessert|Dish matches request|Restaurant name matched search term|genie.py|Match dish words before ranking|supplement.py|HTTP chat|Fixed locally|
|10|P1|Expired session left stale UI|Prompt for login|Generic API error|app.js|Reload on unauthorized access|accounts.py|Cookie removed then Orders|Fixed locally|
|11|P2|Repeated Explore created chat lists|Dedicated searchable menu|Append-only rendering|web files|Filtered restaurant navigation|journey.py|Four sizes|Fixed locally|
|12|P2|Raw conflict codes and rejected promises|Explain next steps|No boundary translation|app.js, genie.py|Translate actions and show budget arithmetic|accounts.py, probe.py|Mixed basket and duplicate login|Common paths fixed|
|13|P2|Orders accumulated stale status|Update timeline|Static appended messages|app.js|Replace history, update on latest SSE|journey.py|Delivery and cancelled order|Older concurrent orders require refresh|
|14|P2|Double actions and stale buttons|One effective click|No version on Explore Add|app.js, browser_test.py|Disable pending controls, version writes, wait for stream|recovery.py|Double plus and stale approval|Fixed locally|
|15|P3|No visible current section|Show selected view|Chat always highlighted|style.css, app.js|aria-current and mobile basket link|journey.py|Four sizes|Fixed locally|

## Independent scorecard

| Area | Score | Evidence and deduction |
|---|---:|---|
| Authentication | 9/10 | Isolation, logout and session expiry passed. No large-scale abuse testing. |
| Commerce correctness | 9/10 | Atomic checkout and limits passed. One SQLite writer constrains scale. |
| Basket correctness | 9/10 | Three-line edits, switching and rollback passed. Concurrent external edits still require refresh. |
| Explore functionality | 8/10 | Menus and filters work. Closed locations are omitted and long menus require scrolling. |
| Conversational intelligence | 7/10 | Social routing and discovery improved. Free-form interpretation remains uneven. |
| Multi-turn reliability | 7/10 | Ordinals and short refinements passed. Limited long-term context and interruption recovery. |
| MCP functionality | 9/10 | Eight real tools, isolation and parity verified. Partial network failure recovery. |
| Guardrail reliability | 8/10 | Race, ownership and session approval passed. Ingredient coverage is limited to labels and natural-language parsing. |
| Frontend experience | 8/10 | Four widths, dedicated views and readable decisions. Audio and full keyboard coverage remain open. |
| Overall product usability | 8/10 | Full simulated journey passed. Cold starts and ephemeral hosting reduce reliability. |
| **Total** | **82/100** | Internal engineering judgment for the corrected local build. |

## Competition estimate

The workspace supplied no official scoring weights. A provisional engineering estimate using the same ten equally weighted areas is 55/100 for the original build and 82/100 locally after corrections. The original estimate reflects lost consent isolation, broken browsing and unsafe chat defaults despite working MCP and service tests. These estimates have no official standing. Do not use them as judge scores. No form was submitted.
