# Fix queue (main session)
- [backend] Combined rate with lease event_cost: EVENT_COST line must use the same cost as the claim (combined rate's event_cost).
- [backend] LLP part without catalogue prices: EVENT_COST line must escalate like the claim does.
- [backend] Totals: hiding a rate must not change month totals (compute totals before the rates filter, or return both).
- [frontend] Reserve balance panel text: "builds up from the latest one" / "history" no longer true — every entered balance resets from its own date.
