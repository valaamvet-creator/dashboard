# Seasonal forecast trial — 2027-01-01

Applies to p1 (Paaso), w1 (Waterfalls), v1 (Vashun) and their combined forecast.

## Formula
- Start with prior calendar-year daily seasonality, rolled into months.
- Trend uses matched complete days in the last 56 CLOSED days versus 364 days earlier. Require at least 28 pairs and positive denominator; otherwise trend = 1 with a visible note.
- Current open day NEVER enters trend. Its observed sales remain actual; its unobserved part is included in the monthly baseline estimate.
- Month offset h has weight 2**(-h/2); month factor = 1 + (recent_ratio - 1)*weight. This half-life is an explicit heuristic, not a statistically estimated parameter.
- Closed current-year revenue remains actual; only the remaining months/day are estimated.
- Missing/incomplete remaining prior-year baseline suppresses forecast instead of treating gaps as zero. Incomplete past current-year facts are explicitly noted.
- Scenarios bracket the seasonal estimate and unchanged prior-year baseline. They are NOT confidence intervals.
- Combined forecast requires every object; never silently sums only available objects.

## Limitations
Completeness flags are supplied upstream and cannot independently prove source completeness. Paaso's new cashbox 0010848211012379 is not loaded yet; the warning is deliberately visible in Paaso and combined forecasts. Remove that warning only after actual integration and reconciliation. This trial does not solve the upstream incident. Cashbox-perimeter effects are not decomposed automatically; no like-for-like growth claim is made. Historical comparison is descriptive on today's frozen reconstructed series, not an audited as-of backtest. The new formula did not beat the legacy formula on every historical cut. Treat the result as a trial, not an approved budget.

## Verification
python3 -m unittest server.test_seasonal_forecast -v
Snapshot, pre-change files, commit and comparison:
/root/.openclaw/workspace/output/forecast_trial_20270101/

## Rollback
Do not reset the repository or restore old revenue data. Restore ONLY original code/UI from the snapshot, regenerate data using current inputs, commit restored files, then use the existing server/publish.sh workflow. New module/tests may remain inert; old metrics does not import them. This preserves incoming sales and unrelated changes.
