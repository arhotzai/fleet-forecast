# Fleet Forecast — finance mechanism specs

Shared contract: [FINANCIAL_PLAN.md](FINANCIAL_PLAN.md) (sheet/column names used by all specs).
Each spec = description, inputs (form fields), formula, edge cases, worked examples (acceptance
tests) and CONFIRM points. All numbers are fictional.

| File | Kind | Registry id | Summary |
|---|---|---|---|
| [rate_FLAT.md](rate_FLAT.md) | RATE | `FLAT` | fixed rate per FH / FC / month / APU hr |
| [rate_RATIO_CURVE.md](rate_RATIO_CURVE.md) | RATE | `RATIO_CURVE` | 1-D interpolation on monthly FH:FC, clamp |
| [rate_RATIO_DERATE_BANDS.md](rate_RATIO_DERATE_BANDS.md) | RATE | `RATIO_DERATE_BANDS` | pick derate band, interpolate on ratio, clamp |
| [rate_RATIO_DERATE_POINTS.md](rate_RATIO_DERATE_POINTS.md) | RATE | `RATIO_DERATE_POINTS` | bilinear ratio × derate, clamp both axes |
| [escalation.md](escalation.md) | helper | — | compounding yearly escalation from Rate_Start_Date |
| [mr_accrual_and_claims.md](mr_accrual_and_claims.md) | payment MR | — | accrual, reserve balance, claims at shop visit |
| [eol_compensation.md](eol_compensation.md) | payment EOL | — | delivery vs return condition, MIRROR / ONE_WAY |
| [adjustment_ANNUAL_TRUE_UP.md](adjustment_ANNUAL_TRUE_UP.md) | ADJUSTMENT | `ANNUAL_TRUE_UP` | provisional vs actual year ratio/derate |
| [historical_vs_projected.md](historical_vs_projected.md) | data rule | — | actual vs projected FH/FC and derate around As_Of_Date |

## Common conventions
- Monthly; cash-flow line dated the first day of the month.
- Tables interpolate only inside their range; outside → nearest edge (clamp). Never extrapolate.
- Rates kept at full precision; each cash-flow amount rounded to 2 dp (half-up).
- Sign: + = lessee pays lessor, − = lessor pays / returns to lessee (MR_CLAIM, negative EOL_COMP,
  ADJ_CREDIT).
- Order inside a month: rate → accrual → adjustment (if its date) → claim (if a shop visit) →
  end-of-month balance.
