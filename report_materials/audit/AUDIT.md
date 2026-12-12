# Synthetic Artifact Audit

The final supervised cohort was audited using five single-field baselines: geography, merchant ID, raw MCC (mcc), grouped MCC, and payment method (use_chip). For each category c, the score estimated from 2012–2016 was p(c) = (fraud_c + 20π)/(n_c + 20), with π = 14411/8531799. Unseen values receive π. AP and ROC AUC were computed separately for 2017, 2018, and 2019, grouping equal scores. [Saved single-field baseline results](shortcut_baselines.csv)

| Single field | AP 2017 | AP 2018 | AP 2019 | ROC AUC 2017 | ROC AUC 2018 | ROC AUC 2019 |
|---|---:|---:|---:|---:|---:|---:|
| Geography | 0.00452 | 0.00527 | 0.00624 | 0.74107 | 0.74996 | 0.76552 |
| Merchant ID | 0.18389 | 0.23190 | 0.19531 | 0.87002 | 0.87236 | 0.87585 |
| Raw MCC | 0.13760 | 0.17322 | 0.14441 | 0.89019 | 0.88687 | 0.89871 |
| Grouped MCC | 0.13178 | 0.16616 | 0.12142 | 0.86263 | 0.86297 | 0.87227 |
| Payment method | 0.00491 | 0.00582 | 0.00679 | 0.78184 | 0.80285 | 0.81310 |

- The audit classifies online transactions first. Among other transactions, missing or sentinel state values are unknown, U.S. state and DC codes are domestic, and the remaining values are foreign. The final 2017, 2018, and 2019 cohorts contain 30,281, 29,405, and 30,349 foreign transactions, respectively, with zero supervised fraud in each. The 2018 and 2019 online fraud rates are 0.75250% and 0.86364%, compared with domestic rates of 0.06902% and 0.06930%. [Final geography counts](geography_by_year.csv) · [Raw geography counts](raw_geography_by_year.csv)
- The supervised tables list transaction counts, fraud counts, and fraud rates for each value by split. Grouped MCC rates use counts summed from raw MCC within each split. [Merchant ID](merchant_id_bias.csv) · [Raw MCC](mcc_bias.csv) · [Grouped MCC](grouped_mcc_bias.csv) · [Payment method](use_chip_bias.csv) · [Observed MCC map](mcc_grouping_map.csv)
- Grouped MCC retains substantial predictive signal. Strict includes it, payment method, and repeated-merchant behavior. Full adds explicit merchant identity, raw MCC, and categorical location. Interpret these associations in the context of the dataset's synthetic labels and changing annual prevalence.
- The earlier table documents the raw-cohort audit. Use the final table above for the paper's supervised-cohort results. [Earlier audit](earlier_shortcut_baselines.csv)
