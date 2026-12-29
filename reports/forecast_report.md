# Forecast test report

*Written by the pipeline (`canteen report`). Generated data.*

## Result

The forecast won. On 26 weeks it had not seen, it missed by 10.6% of meals, compared with 14.7% for "same day last week". The ridge regression forecast is the one used.

The improvement is 4.1 percentage
points, with a 95% range of 2.6 to
5.6 points (whole weeks resampled 5,000 times).

## Error by method

Error is the total number of meals missed, over or under, divided by total meals wanted (WAPE).

| Method | Validation weeks | Test weeks |
|---|---:|---:|
| Same day last week | 16.8% | 14.7% |
| Four-week average | 13.9% | 12.1% |
| Gradient boosting | 12.3% | 10.7% |
| Ridge regression **(used)** | 11.5% | 10.6% |

The method was picked on the validation weeks (29 Dec 2025 to
28 Jun 2026). The test weeks
(29 Jun 2026 to 27 Dec 2026) played no part in that choice.

## Test error by session

| Session | Same day last week | Ridge regression | Bias |
|---|---:|---:|---:|
| Breakfast | 15.8% | 10.9% | +0.7% |
| Lunch | 13.4% | 9.9% | +1.0% |
| Dinner | 18.1% | 12.9% | +0.7% |
| All sessions | 14.7% | 10.6% | +0.9% |

Smaller sittings are harder to predict in percentage terms. Bias shows whether the forecast runs
high (+) or low (-) overall.

## Range

The 80% range contained the real number on 84% of test sittings.

![Forecast error](figures/forecast_error.png)
![Forecast by week](figures/forecast_weeks.png)
![Buffer trade-off](figures/buffer_tradeoff.png)
