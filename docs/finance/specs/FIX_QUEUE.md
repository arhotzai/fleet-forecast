# Fix queue (main session)
- [backend] invoice list / documents `status=awaiting_invoice` filter never matches — drop it or map it.
- [frontend] dayLabel "07 Dec 2026" → "7 Dec 2026" everywhere (notifications, SETTING_HINTS, visit dates).
- [frontend] Notifications: show the backend title for invoice_not_received / month_close_due; label invoice_pending_approval "Invoice to review".
- [frontend] ReservesClaims balance panel text: drop "builds up from the latest one" and "accruals" — every entered balance resets from its own date.
- [frontend] Remove unused old helpers in src/lib/db.ts (filterLines, monthlyTagged, tagOf…) and their tests.
- [frontend] IC_HINTS.lessor example: use a fictional lessor name, not a real company.
- [frontend] Show the unused hints (CASHFLOW_HINTS mode/rates/ownShare/inShop; CF_TIPS entered/diff) or delete them.
