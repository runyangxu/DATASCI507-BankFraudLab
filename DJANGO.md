# Django demo

## Screenshot walkthrough

Open these screenshots on GitHub to follow a transaction from entry to a risk decision and see how the system displays customer history and model results.

1. [Enter a transaction](report_materials/system/screenshots/02-transaction.png)
2. [Read the risk score and decision](report_materials/system/screenshots/03-decision.png)
3. [Browse one customer's history across two cards](report_materials/system/screenshots/04-customer-history.png)
4. [View benchmark results](report_materials/system/screenshots/05-performance.png)
5. [Open risk administration](report_materials/system/screenshots/06-risk-administration.png)

See the [system architecture, API, and tests](report_materials/system/SYSTEM.md) for implementation details.

## Run the Docker container

The container runs the trained CPU model and starts with a synthetic customer and two cards.
Visitors can score example transactions, browse the synthetic history, and view the T1–T4 benchmark results.
The container previews scores without retaining submitted transactions. Follow the Python setup below for sign-in, the REST API, and risk administration.

Run the same container locally from the repository root:

```bash
docker build -t bankfraudlab-demo .
docker run --rm -p 127.0.0.1:7860:7860 bankfraudlab-demo
```

After the container starts, open `http://127.0.0.1:7860/` on the same machine. The container prepares a fresh demo database on startup.

## Run locally

Run these commands from the repository root on Linux or WSL with Python 3.13.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-web.txt
python -m pip install torch==2.9.1+cpu \
  --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple
python -m zipfile -e bankfraudlab_demo_assets.zip .
export BANKFRAUD_WORK_DIR="$PWD/bankfraudlab_demo_assets"
export BANKFRAUD_DATABASE="$BANKFRAUD_WORK_DIR/demo.sqlite3"
python banking_system/manage.py migrate
python banking_system/manage.py loaddata "$BANKFRAUD_WORK_DIR/demo_fixture.json"
python banking_system/manage.py createsuperuser
BANKFRAUD_DEBUG=1 python banking_system/manage.py runserver 127.0.0.1:8000
```

After Django starts, open `http://127.0.0.1:8000/` on the same machine and sign in with the superuser you created. The demo archive contains the validation-selected Transformer, an XGBoost baseline, the benchmark table, and a synthetic customer with two cards. To use the original HiPerGator artifacts instead, set BANKFRAUD_WORK_DIR to the project directory on Blue and choose a separate writable SQLite path with BANKFRAUD_DATABASE.

## Use the local app

1. Open **Customer History**, then choose **Demo Customer** to view the transaction history across both cards.
2. Open **Transaction**, enter the sample below, and submit. The result shows the score, selected model, and Approve, Review, or Hold decision. The saved score and decision also appear in the customer's history.
3. Open **Risk Administration**, choose **Risk policies** in Django Admin, and select a model bundle. Enter both thresholds or leave both blank to use the bundle defaults. The review threshold must not exceed the hold threshold. To demonstrate an override, set both to zero and submit the same example with a new reference. The result will be Hold. Restore the defaults after the demo by clearing both thresholds.
4. Open **Model Performance** for the T1–T4 benchmark results. The transaction API supports GET and POST at `/api/transactions/`. Customer history is available at `/api/customers/<pk>/`. The UI and API require sign-in. [System architecture and API contract](report_materials/system/SYSTEM.md)

| Transaction field | Example value |
| --- | --- |
| Reference | DEMO-1001 (use a new reference each time) |
| Card | DEMO-CARD-A |
| Timestamp | 2019-06-10 10:15 |
| Amount | 41.00 |
| Payment method | Chip |
| MCC | 5411 |
| Merchant ID | 12345 |
| Merchant city | Gainesville |
| Merchant state | FL |
