# Strict Behavioral and Full model inputs

This specification follows src/data/features.py, src/data/history.py, src/data/dataset.py, src/architectures/data.py, and the saved bundles. The configuration files contain the actual feature order, vocabulary sizes, scaler values, and bin edges. [Per-run configuration](run_configurations.yaml) · [Numeric encoders](numeric_encoders.yaml)

## Current transaction

The feature store holds continuous and indicator fields as float32. Let a be the signed amount, m = abs(a), h the source hour, i the minute, w = ISO weekday − 1 (Monday = 0), and M the month in 1–12. The pipeline uses the timestamp as supplied.

| Order and field | Formula or value |
|---|---|
| 1 amount | Signed amount a |
| 2 log_amount | sign(a) ln(1 + m) |
| 3 refund | 1[a < 0] |
| 4 amount_cents | round(100m) mod 100, using DuckDB ROUND |
| 5 round_10 | 1[m > 0 and m mod 10 = 0] |
| 6 round_100 | 1[m > 0 and m mod 100 = 0] |
| 7 micro_amount | 1[0 < m < 0.10] |
| 8 hour | h |
| 9 minute | i |
| 10 weekday | w |
| 11 month | M |
| 12 weekend | 1[w ≥ 5] |
| 13–14 clock_sin, clock_cos | sin/cos(π(60h + i)/720) |
| 15–16 weekday_sin, weekday_cos | sin/cos(2πw/7) |
| 17–18 month_sin, month_cos | sin/cos(π(M − 1)/6) |

Strict categorical fields are payment_method (trim and lowercase, then map to online, chip, or swipe) and grouped_mcc (the project's implementation of the ICAIF IBM CCF grouping). Full appends raw_mcc, merchant_id, merchant_city, and merchant_state. City and state are trimmed and uppercased, with empty strings marked missing. The feature store uses int32 dictionary codes. Nonempty training values are sorted as strings and assigned codes starting at 2. Code 0 is padding, and 1 is missing or unseen. Neural inputs use int64 categories and tokens. XGBoost and Logistic Regression receive a common float32 matrix and handle fields according to their own preprocessing.

Grouped MCC rules apply in order. Nonpositive codes return 0. Codes 3000–3999 map to 3000, 3300, or 3500 at the 3300 and 3500 boundaries. Codes 5815–5818 map to 5815. Remaining codes in 5700–7999 are divided by 10 using integer division. Code 1499 and codes at least 10000 remain unchanged. Otherwise, the special map is used before falling back to the first two decimal digits. Special mappings are 5172→5169, 5137→5139, 5044/5021→5111, 5085/5039/5074→5099, and 5065/5072→5045. The special cases that keep their code are 5169, 5192, 5122, 5139, 5111, 5099, 5094, 5047, 5013, 5051, 5046, and 5045. [Observed MCC map](../audit/mcc_grouping_map.csv)

## History and aggregate fields

The history index groups by card or user and sorts by time. A binary search finds records with t_i < t, excluding the current transaction and any events with the same timestamp. The most recent L records in the chosen scope are returned in chronological order. Same-card uses the original card key. Other-card filters to the same user's different cards before applying the cap. All-user includes all of the user's cards. Current has no history or aggregate columns. Validation and test records can use past events from earlier splits.

Let H be the capped history, v_i = abs(a_i), and d_i indicate an observed historical error. After trimming and uppercasing errors, d_i is one for a non-NULL value outside the empty-string, NA, N/A, NULL, and NONE sentinels. The current decline code is excluded from the input. All aggregate fields are float32. Classical models receive NaN for undefined values.

| Field or group | Calculation |
|---|---|
| count, sum, mean, std | History size, sum of magnitudes, arithmetic mean, and population standard deviation. Empty history gives count and sum zero, and mean and std NaN. |
| amount_zscore | (abs(a) − mean)/std when std > 0 |
| gap_seconds | Seconds since the latest historical event, or NaN if empty |
| merchant_first, merchant_visits, merchant_gap_seconds | Exact match on the original merchant key. The fields give no-match indicator, match count, and seconds since the latest match. Without matches, the values are 1, 0, and NaN. |
| declines | Sum of d_i |
| count_1h, sum_1h, mean_1h, declines_1h | Corresponding statistics over capped records with t − 3,600 seconds ≤ t_i < t |
| count_24h, sum_24h, mean_24h, declines_24h | Same statistics using 86,400 seconds |
| count_7d, sum_7d, mean_7d, declines_7d | Same statistics using 604,800 seconds |
| count_30d, sum_30d, mean_30d, declines_30d | Same statistics using 2,592,000 seconds |

Full tabular inputs append six fields in the following order. Valid state and city keys are hash(state) and hash(state, city). Zero represents an unavailable location key. A missing current location yields NaN for the associated visit count and interval.

| Field | Calculation |
|---|---|
| same_state_as_previous | State matches the latest event, or NaN when either state is unavailable |
| same_city_as_previous | City-state pair matches the latest event, or NaN when either location is unavailable |
| state_visits, city_visits | Counts of matching historical keys, with zero for a valid current key with no matches |
| state_gap_seconds, city_gap_seconds | Seconds since latest match, or NaN when there is no match |

## Shapes and model preprocessing

| Representation | Strict | Full |
|---|---|---|
| Tabular, current | 18 float32 + 2 categorical | 18 float32 + 6 categorical |
| Tabular, with history | 44 float32 + 2 categorical | 50 float32 + 6 categorical |
| Sequential | [B,L+1,18] float32, [B,L+1,2] int64, [B,L+1] bool | Categorical width 6 |
| TabBERT tokenized | [B,L+1,20] int64, [B,L+1] bool | Token width 24 |

- Tabular MLP and TabM standardize the 18 current numeric features with (x−μ)/σ, map nonfinite values to zero, and apply signed log1p to aggregate numeric features. They use 8-dimensional categorical embeddings. XGBoost uses the aggregates and float32 matrix with categorical type annotations. Logistic Regression fits median imputation, scaling, and one-hot encoding on training data.
- Sequences are padded on the left and end with the current transaction. A Boolean mask identifies real events. The 18 numeric fields are standardized with the fitted encoder and NaNs become zero. Prior and current events use the same field schema. Aggregate columns and historical decline indicators are available to the tabular representation. Sequence lengths are 11, 33, 65, or 129, including the current event.
- TabBERT assigns numeric token searchsorted(edges,x,side=right)+2, or 1 for a nonfinite value, and retains category codes. Edges estimate equally spaced quantiles from 6.25% to 93.75% on eligible training rows with hash(row_id)%16=0, with duplicates removed. The same sample supplies the mean and population standard deviation. A zero scale becomes one.
- User and card IDs index history. Strict uses merchant key equality for relative behavior. Year, explicit geography flags, scenario, publisher split, and past fraud labels are excluded from model inputs.
