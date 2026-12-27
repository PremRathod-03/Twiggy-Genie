# Defect register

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
