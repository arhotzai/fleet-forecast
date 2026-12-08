# Sample rows for the new sheets (FAKE data)

All tails, serials, lessors, invoice numbers and amounts are fictional. Part A extends the existing
TEST_DATABASE contracts L-CBP-01, L-PIE-01, L-APU-01, L-NEW-01 (Config As_Of_Date 2026-10-14) and
must load with **no errors** (expected warnings listed). Part B is a separate "bad" fixture: each
row triggers exactly one check. Spec references: LP = lease_periods.md, RH = rate_history.md,
OB = opening_balances_and_ledger.md, EH = event_history_and_consistency.md,
IR = invoice_reconciliation.md.

## Part A — valid rows (add to TEST_DATABASE)

### Changes to existing sheets
| Sheet | Change | Why |
|---|---|---|
| Leases | L-APU-01 Redelivery_Date 2028-12-31 → **2030-12-31** | header = end of last period (LP Ex. 4) |
| Lease_Events | new column **Period_No**, blank on all 13 existing rows | blank = all periods |
| Lease_Events | + (L-PIE-01, MLG_RH, —, MR, FLAT, FC, Rate 20.00, Rate_Start_Date 2027-03-15, Escalation_Pct 2.0, Escalation_Date 2028-03-15, Reimbursable Yes, **Period_No 2**) | period-specific MR rate (LP Ex. 2) |
| Rate_Tables | + RT-V25-CURVE-B: (1.2, 120), (1.5, 106), (2.0, 95), (2.5, 89), Derate blank | amended table (RH Ex. 2) |

### Lease_Periods
| Lease_ID | Period_No | Period_Start | Period_End | Monthly_Rent | Currency | Rent_Escalation_Pct | Rent_Escalation_Date | Reason | Notes |
|---|---|---|---|---|---|---|---|---|---|
| L-PIE-01 | 1 | 2024-10-01 | 2027-03-14 | 270000 | USD | 2.5 | 2025-10-01 | Original | SAMPLE |
| L-PIE-01 | 2 | 2027-03-15 | 2030-10-25 | 255000 | USD | 2.0 | 2028-03-15 | Amendment | SAMPLE: boundary month 2027-03 |
| L-APU-01 | 1 | 2025-01-01 | 2028-12-31 | 18000 | USD | 3.0 | 2026-01-01 | Original | SAMPLE |
| L-APU-01 | 2 | 2029-01-01 | 2030-12-31 | 16500 | USD | 2.0 | 2030-01-01 | Extension | SAMPLE: MR row (blank Period_No) continues |
L-CBP-01 and L-NEW-01: no rows → implicit Period 1 from Leases (LP Ex. 3).

### Rate_History
| Lease_ID | Event_ID | Unit_ID | Effective_From | Period_No | Rate | Rate_Table_ID | Basis | Currency | Reason | Source | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L-APU-01 | FH | APU2029 | 2026-01-01 | | 39.20 | | FH | USD | Escalation | Invoice | lessor rounded (contract 39.14) |
| L-APU-01 | FH | APU2029 | 2026-07-01 | | 40.00 | | FH | USD | Amendment | Letter | escalation continues after |
| L-CBP-01 | FC | EN10155 | 2026-11-01 | | | RT-V25-CURVE-B | FH | USD | Amendment | Letter | table switch |
| L-CBP-01 | PRSV | EN10154 | 2025-11-01 | | 104.20 | | FH | USD | True-up | Invoice | provisional, valid to 2026-10-31 (RH 3c) |

### MR_Opening_Balances
| Lease_ID | Event_ID | Unit_ID | As_Of_Date | Balance | Currency | Notes |
|---|---|---|---|---|---|---|
| L-CBP-01 | 24MT | | 2026-06-30 | 61250.00 | USD | OB Ex. 1 |
| L-CBP-01 | 48MT | | 2026-09-30 | 140000.00 | USD | OB Ex. 2 (test injects 48MT visit 2027-01-20) |
| L-APU-01 | FH | APU2029 | 2026-10-14 | 41870.00 | USD | OB Ex. 3, mid-month |

### MR_Ledger
| Lease_ID | Event_ID | Unit_ID | Date | Type | Reference | Amount | Currency | Notes |
|---|---|---|---|---|---|---|---|---|
| L-CBP-01 | 24MT | | 2026-06-01 | Accrual | INV-7006 | 2227.89 | USD | ≤ OB date → ignored (info) |
| L-CBP-01 | 24MT | | 2026-07-01 | Accrual | INV-7007 | 2227.89 | USD | |
| L-CBP-01 | 24MT | | 2026-08-01 | Accrual | INV-7008 | 2228.00 | USD | lessor rounding wins |
| L-CBP-01 | 24MT | | 2026-08-20 | Claim | CLM-24-001 | 40000.00 | USD | entered positive, used as −40,000.00 |
| L-CBP-01 | 24MT | | 2026-09-15 | Reimbursement | CLM-24-001 | 40000.00 | USD | matches claim → cash only |
| L-CBP-01 | 24MT | | 2026-09-20 | Payment | PAY-7008 | 2228.00 | USD | cash only |
| L-CBP-01 | 24MT | | 2026-10-01 | Accrual | INV-7010 | 2227.89 | USD | Sep has no row → "ledger gap" warning |
Expected 24MT balances: Jul 63,477.89 · Aug 25,705.89 · Sep 27,933.78 · Oct 30,161.67 · Nov 32,456.40.

### Event_History
| Unit_ID | Event_ID | Event_Date | TSN_At_Event | CSN_At_Event | Workscope | Shop | Cost | Currency | Notes |
|---|---|---|---|---|---|---|---|---|---|
| EN10154 | PRSV | 2016-09-12 | 18410.00 | 13560.00 | Performance | Sample Engine Shop | 4200000 | USD | older visit |
| EN10154 | PRSV | 2026-05-25 | 32252.29 | 23988.57 | Core | Sample Engine Shop | 5100000 | USD | → SLSV 1,083.13 FH / 911.28 FC |
| EN10155 | PRSV | 2026-05-25 | 24412.15 | 18938.74 | Core | Sample Engine Shop | 4900000 | USD | → SLSV 0.23 FH / 0.00 FC |
| TS-CBP | 6Y | 2025-06-27 | | | 6Y check | Sample MRO | 850000 | USD | → 15.57 months |
Expected warnings: C01 on Unit_Status TSN_At_LSV / CSN_At_LSV for EN10154 and EN10155 (legacy
counters disagree; derived wins). The existing legacy C02 warnings on other engines remain.

### Documents (metadata sheet)
| doc_id | kind | file_name | lease_id | asset_id | year | month | extraction_status | notes |
|---|---|---|---|---|---|---|---|---|
| DOC-INV-2608 | Invoice | INV-SCP-2608.pdf | L-PIE-01 | TS-PIE | 2026 | 8 | reviewed | IR Ex. 2 |
| DOC-INV-2609 | Invoice | INV-SCP-2609.pdf | L-PIE-01 | TS-PIE | 2026 | 9 | reviewed | IR Ex. 1 |
| DOC-INV-2703 | Invoice | INV-SCP-2703.pdf | L-PIE-01 | TS-PIE | 2027 | 3 | reviewed | IR Ex. 3 |

### Invoice_Lines
| Doc_ID | Line_No | Lease_ID | Event_ID | Unit_ID | Year | Month | Line_Type | Quantity | Quantity_Unit | Rate | Amount | Currency | Notes | expected |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DOC-INV-2609 | 1 | L-PIE-01 | | | 2026 | 9 | Rent | 1 | Month | 276750.00 | 276750.00 | USD | | OK |
| DOC-INV-2609 | 2 | L-PIE-01 | MLG_RH | | 2026 | 9 | MR | 159 | FC | 18.45 | 2933.55 | USD | | OK (Δ 5.17 ≤ 14.64) |
| DOC-INV-2609 | 3 | L-PIE-01 | | | 2026 | 9 | Other | | | | 412.50 | USD | late interest | UNMATCHED |
| DOC-INV-2608 | 1 | L-PIE-01 | MLG_RH | | 2026 | 8 | MR | 203.13 | FC | 18.91 | 3841.19 | USD | | C09 (Δ 93.44, rate) |
| DOC-INV-2608 | 2 | L-PIE-01 | 6Y | | 2026 | 8 | MR | 1 | Month | 1000.00 | 1000.00 | USD | | UNMATCHED |
| DOC-INV-2703 | 1 | L-PIE-01 | | | 2027 | 3 | Rent | 1 | Month | | 267947.18 | USD | two periods | OK |
Also expected: Aug 2026 Rent 276,750.00 → NOT_INVOICED.

## Part B — bad fixture (separate workbook; one issue per row)
Supporting rows: Components EN20001–EN20004 (ENGINE, V2500, spare); Unit_Status (EN2000x, PRSV,
Driver FH, TSN 40000, CSN 36500, other columns blank unless stated); Leases L-GAP-99 (AIRCRAFT,
TS-GAP, A320ceo, "Fictional Lessor One", Leased, 2025-01-01, 2026-12-31, USD) and L-OVL-99 (same,
TS-OVL).

| # | Sheet | Row | Expected |
|---|---|---|---|
| B1 | Event_History + Unit_Status | (EN20001, PRSV, 2021-03-15, 30019, 28000); Unit_Status SLSV_FH 9950 | C01 warning, 9,981.00 used (EH Ex. 1) |
| B2 | Event_History | (EN20002, PRSV, 2024-02-10, 40250, 30000) | C02 error |
| B3 | Event_History | (EN20001, PRSV, 2026-11-02, 39990, 36490) | C03 error (counters below current, so no C02) |
| B4 | Event_History | (EN20003, PRSV, 2018-04-01, 21000, 15000) and (EN20003, PRSV, 2022-06-01, 20500, 16200) | C04 error |
| B5 | Event_History + Unit_Status | (EN20004, PRSV, 2023-05-05, blank, 20000); SLSV_FH blank | C05 error |
| B6 | Lease_Periods | L-GAP-99: (1, 2025-01-01, 2025-06-30, 200000) (2, 2025-08-01, 2026-12-31, 190000) | C06 warning (gap 2025-07; no rent/MR in July) |
| B7 | Lease_Periods | L-OVL-99: (1, 2025-01-01, 2025-06-30) (2, 2025-06-15, 2026-12-31) | C06 error |
| B8 | Rate_History | (L-APU-01, FH, APU2029, 2031-03-01, Rate 45.00) | C07 warning |
| B9 | Historic_Utilization | (TS-CBP, 11, 2026, FHs 230.00, FCs 150.00) | C08 info, ignored |
| B10 | Rate_History | (L-CBP-01, PRSV, EN10155, 2026-01-01, Rate 100.00) — BANDS, no true-up | warning, row ignored (RH 3d) |
| B11 | MR_Ledger | (L-CBP-01, 24MT, 2026-07-10, Claim, CLM-X, 90000.00) after Part A | C10 (proposed) warning, balance negative |
| B12 | MR_Opening_Balances | (L-APU-01, FH, APU2029, 2026-09-30, 1000, EUR) | C11 (proposed) error |
| B13 | upload vs DB | file Rate_History (L-APU-01, FH, APU2029, 2026-07-01) Rate 40.50 vs DB 40.00 | X01 conflict |
| B14 | upload vs DB | file Event_History without (EN10154, PRSV, 2016-09-12) | X02 info, row kept |
