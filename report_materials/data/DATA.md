# Dataset version, cohorts, and data dictionary

BankFraudLab uses Toloka CardHistory-Fraud at revision **71136b34bbb14fc7b6e96de86f3a8dc9c6d9ef2a**. The release contains 13 transaction Parquet shards and episode and reissue metadata. The original audit verified the publisher's fingerprint and checksums. Experiments use transaction years to define project splits. The publisher's split column is retained as source metadata. [Download manifest](../configs/dataset_release.yaml) · [Pinned dataset release](https://huggingface.co/datasets/toloka/CardHistory-Fraud/tree/71136b34bbb14fc7b6e96de86f3a8dc9c6d9ef2a)

| Project split | Years | Raw transactions | Raw positives | Observable events | Supervised rows | Supervised frauds | Supervised fraud rate |
|---|---|---:|---:|---:|---:|---:|---:|
| Warm-up | 1991–2011 | 10,732,066 | 46,755 | 10,732,066 | 0 | 0 | — |
| Train | 2012–2016 | 8,556,609 | 39,221 | 8,556,609 | 8,531,799 | 14,411 | 0.16891% |
| Validation | 2017 | 1,768,906 | 4,133 | 1,768,906 | 1,767,237 | 2,464 | 0.13943% |
| Test 2018 | 2018 | 1,766,932 | 7,556 | 1,766,932 | 1,762,116 | 2,740 | 0.15549% |
| Test 2019 | 2019 | 1,767,960 | 7,371 | 1,767,960 | 1,763,589 | 3,000 | 0.17011% |
| Outside the event stream | 2020 | 344,827 | 704 | 0 | 0 | 0 | — |
| Total | 1991–2020 | 24,937,300 | 105,740 | 24,592,473 | 13,824,741 | 22,615 | 0.16358% |

The source covers 2,000 users and 6,139 cards. The observable event stream spans 1991–2019. Within 2012–2019, 15,959 original IBM frauds and 19,707 blocked-card attempts are removed from supervised examples. All 1991–2011 records are reserved for historical warm-up. Events with excluded labels remain available to subsequent transactions as observable history. History may cross years and splits and contains only strictly earlier events. Fraud labels from earlier events are excluded from features.

- Raw and supervised transaction counts, fraud counts, and rates are aligned by year. [Filtering by year](filter_by_year.csv) · [Raw years](raw_txn_year.csv) · [Final years](txn_year.csv) · [Raw splits](raw_project_split.csv) · [Final splits](project_split.csv) · [Fraud scenarios](scenario_by_year.csv)
- Missingness counts include NULL and values that are empty after trimming. Merchant ZIP is absent in this release and marked as unavailable. Particular feature and audit code can additionally normalize sentinel strings. An empty errors field usually indicates no recorded error. [Overall missingness](missingness.csv) · [Missingness by split](missingness_by_split.csv) · [Raw missingness](raw_missingness.csv)
- The supervised amount summary gives minimum, mean, sample standard deviation, approximate DuckDB quantiles, maximum, and negative-amount counts by split and final label. The histogram separates positive, negative, and zero amounts. For a nonzero amount a, bin b = floor(10 log10(|a|)) covers magnitudes from 10^(b/10), inclusive, to 10^((b+1)/10), exclusive. Amounts retain the source units and precision. [Supervised amount summary](amount_distribution.csv) · [Raw amount summary](raw_amount_summary.csv) · [Histogram coordinates](amount_histogram_by_split.csv)
- Merchant and row IDs are identifiers. Merchant IDs can be signed 64-bit integers. Import identifier columns as text in spreadsheet software to preserve their digits.
