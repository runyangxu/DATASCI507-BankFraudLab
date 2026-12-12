# BankFraudLab

A STATS 507 project on credit card fraud detection. We compare how transaction history affects fraud detection and use a trained model to score transactions in Django.

**[Read the paper](BankFraudLabPaper/BankFraudLab.pdf)** · **[Browse the Django screenshots](DJANGO.md#screenshot-walkthrough)** · **[See the results](report_materials/SUMMARY.md)**

## Django demo

This example shows the risk score, decision, and model for one transaction.

![Django transaction decision with a risk score and the selected model](report_materials/system/screenshots/03-decision.png)

## Project workflow

![BankFraudLab workflow from the paper](BankFraudLabPaper/BankFraudLab_Pipeline.png)

1. Audit and filter the synthetic CardHistory-Fraud data, then build features using prior transactions.
2. Train on 2012–2016, select models on 2017, and test separately on 2018 and 2019.
3. Compare 10 model families across four tasks covering history scope, feature sets, history length, and training label budget.
4. Serve the selected model through Django to score transactions and return Approve, Review, or Hold.

Across 110 unique runs, same-card history improved average precision for all 10 models in both test years. The validation-selected Transformer achieved average precision of **0.691** in 2018 and **0.660** in 2019. [Benchmark summary](report_materials/SUMMARY.md)

## Run the code

- [Start and use Django](DJANGO.md#run-locally) with the included model weights and synthetic demo data.
- [Reproduce the experiments](REPRODUCE.md#quick-start) with the data pipeline, Python commands, and Slurm examples.
