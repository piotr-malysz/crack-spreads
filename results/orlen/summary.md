# ORLEN refining margin nowcast

## Accuracy, quarterly (USD/bbl; DM t > 0: nowcast more accurate)

| Cracks | Period | n | RMSE nowcast | RMSE last published | ratio | DM t | direction right |
|---|---:|---:|---:|---:|---:|---:|---:|
| USGC | 2014-2021 | 32 | 1.20 | 1.67 | 0.72 | 3.04 | 68.8% |
| USGC | 2022-2025 | 16 | 2.17 | 7.02 | 0.31 | 1.82 | 93.8% |
| USGC | 2014-2025 | 48 | 1.59 | 4.28 | 0.37 | 1.67 | 77.1% |
| NYH | 2014-2021 | 32 | 1.28 | 1.67 | 0.76 | 1.91 | 71.9% |
| NYH | 2022-2025 | 16 | 2.69 | 7.02 | 0.38 | 1.62 | 75.0% |
| NYH | 2014-2025 | 48 | 1.87 | 4.28 | 0.44 | 1.52 | 72.9% |

## Accuracy, monthly (USD/bbl; DM t > 0: nowcast more accurate)

| Cracks | Period | n | RMSE nowcast | RMSE last published | ratio | DM t | direction right |
|---|---:|---:|---:|---:|---:|---:|---:|
| USGC | 2014-2021 | 96 | 1.00 | 1.61 | 0.62 | 4.06 | 77.2% |
| USGC | 2022-2025 | 48 | 2.63 | 5.51 | 0.48 | 2.75 | 87.5% |
| USGC | 2014-2025 | 144 | 1.72 | 3.44 | 0.50 | 2.60 | 80.7% |
| NYH | 2014-2021 | 96 | 1.05 | 1.61 | 0.65 | 3.55 | 77.2% |
| NYH | 2022-2025 | 48 | 3.88 | 5.51 | 0.70 | 2.43 | 77.1% |
| NYH | 2014-2025 | 144 | 2.40 | 3.44 | 0.70 | 2.52 | 77.1% |

## Mean residual of one static level regression, by year (formula changes show as jumps)

| Year | Mean residual |
|---|---:|
| 2008 | -1.90 |
| 2009 | 0.91 |
| 2010 | 0.61 |
| 2011 | -0.12 |
| 2012 | 1.74 |
| 2013 | -0.07 |
| 2014 | -0.17 |
| 2015 | 1.29 |
| 2016 | -0.89 |
| 2017 | -0.47 |
| 2018 | -0.13 |
| 2019 | -0.19 |
| 2020 | -1.24 |
| 2021 | -4.33 |
| 2022 | -2.30 |
| 2023 | 1.93 |
| 2024 | 3.25 |
| 2025 | 2.09 |

## CEE refining indicator, 2026 (betas from the 2008-2025 model margin)

| Cracks | Quarter | Previous quarter | Nowcast | Published |
|---|---:|---:|---:|---:|
| USGC | 2026Q2 | 12.90 | 22.72 | 14.50 |
| USGC | 2026Q3 | 14.50 | 32.75 | 35.90 |
| USGC | 2026Q4 | 35.90 | 21.91 |  |
| NYH | 2026Q2 | 12.90 | 21.19 | 14.50 |
| NYH | 2026Q3 | 14.50 | 25.72 | 35.90 |
| NYH | 2026Q4 | 35.90 | 20.25 |  |

Prices run to 2026-12-01; the last quarter in the table averages the 44 trading days so far.

## Quarterly average prices and cracks (USD/bbl)

| quarter | brent | gasoline_crack_usgc | diesel_crack_usgc | gasoline_crack_nyh | diesel_crack_nyh |
|---|---:|---:|---:|---:|---:|
| 2025Q1 | 75.87 | 11.03 | 21.11 | 11.54 | 24.80 |
| 2025Q2 | 68.07 | 17.31 | 19.96 | 15.45 | 22.77 |
| 2025Q3 | 69.03 | 18.94 | 26.70 | 19.28 | 31.37 |
| 2025Q4 | 63.65 | 14.93 | 29.00 | 14.60 | 35.64 |
| 2026Q1 | 80.72 | 16.79 | 36.50 | 19.64 | 43.00 |
| 2026Q2 | 102.63 | 33.62 | 53.15 | 35.56 | 56.27 |
| 2026Q3 | 96.30 | 48.24 | 84.95 | 41.82 | 87.10 |
| 2026Q4 | 109.85 | 14.30 | 75.10 | 4.40 | 81.98 |

## ORLEN excess return over MSCI Poland (PLN) and the margin, monthly, Newey-West t

| Test | Period | % per USD/bbl | t | R2 | n |
|---|---:|---:|---:|---:|---:|
| same month, published change | 2011-2025 | 0.04 | 0.24 | 0.000 | 180 |
| same month, published change | 2011-2015 | 0.86 | 2.23 | 0.074 | 60 |
| same month, published change | 2016-2021 | 1.16 | 2.60 | 0.065 | 72 |
| same month, published change | 2022-2025 | -0.21 | -1.62 | 0.039 | 48 |
| same month, nowcast surprise | 2011-2025 | 0.10 | 0.38 | 0.001 | 180 |
| same month, nowcast surprise | 2011-2015 | 1.20 | 2.18 | 0.048 | 60 |
| same month, nowcast surprise | 2016-2021 | 2.11 | 3.81 | 0.096 | 72 |
| same month, nowcast surprise | 2022-2025 | -0.19 | -0.74 | 0.017 | 48 |
| next month, nowcast surprise | 2011-2025 | 0.55 | 3.84 | 0.040 | 180 |
| next month, nowcast surprise | 2011-2015 | -0.09 | -0.19 | 0.000 | 60 |
| next month, nowcast surprise | 2016-2021 | 1.71 | 3.21 | 0.064 | 72 |
| next month, nowcast surprise | 2022-2025 | 0.50 | 3.55 | 0.121 | 48 |
| next month, surprise with Brent change as control | 2011-2025 | 0.54 | 3.91 | 0.042 | 180 |
| next month, surprise with Brent change as control | 2011-2015 | -0.08 | -0.16 | 0.000 | 60 |
| next month, surprise with Brent change as control | 2016-2021 | 1.64 | 2.33 | 0.064 | 72 |
| next month, surprise with Brent change as control | 2022-2025 | 0.46 | 2.95 | 0.136 | 48 |
| next month, first 6 trading days | 2011-2025 | 0.39 | 5.58 | 0.063 | 180 |
| next month, first 6 trading days | 2011-2015 | 0.64 | 2.78 | 0.040 | 60 |
| next month, first 6 trading days | 2016-2021 | 1.34 | 4.06 | 0.132 | 72 |
| next month, first 6 trading days | 2022-2025 | 0.28 | 5.13 | 0.107 | 48 |
| next month, remaining days | 2011-2025 | 0.16 | 1.24 | 0.004 | 180 |
| next month, remaining days | 2011-2015 | -0.72 | -1.57 | 0.021 | 60 |
| next month, remaining days | 2016-2021 | 0.37 | 0.75 | 0.004 | 72 |
| next month, remaining days | 2022-2025 | 0.22 | 1.55 | 0.026 | 48 |

## Long ORLEN / short MSCI Poland for one month after a positive surprise (short after a negative one), 20 bp per switch

| Period | Return | Volatility | Sharpe | Months up | n |
|---|---:|---:|---:|---:|---:|
| 2011-2025 | 11.6% | 22.2% | 0.52 | 56.1% | 180 |
| 2011-2018 | 0.1% | 21.8% | 0.01 | 49.0% | 96 |
| 2019-2025 | 24.7% | 22.1% | 1.12 | 64.3% | 84 |
