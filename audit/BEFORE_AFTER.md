# Before and after

The baseline mixed basket screenshot follows a REST seed of D0001 and a real click on R085. The corrected screenshot shows the same decision with a multi-line R001 basket. The before and after customer flows share a profile, greeting and discovery sequence. Their totals differ because discovery now waits for selection.

[Original conflict](screenshots/before/mixed.png) · [Decision](screenshots/after/mixed.png) · [Old mobile Explore](screenshots/before/explore390.png) · [New mobile Explore](screenshots/after/explore390.png) · [Menu](screenshots/after/menu1440.png) · [Delivery](screenshots/after/delivery.png)

The initial browser log records the ₹750 greeting failure. The final log records a ₹572 basket, greeting, pause, decline and approval. The original project benchmark stayed at 40 feasibility-aware and 34 conservative passes. The independent flow exposed defects that both scores missed.
