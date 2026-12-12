# Django risk decision demo

## Architecture and scoring flow

Django 5.2.8 provides templates, session authentication, static files, and the admin UI. Django REST Framework 3.16.1 serves the transaction and customer APIs. SQLite stores demo data. The process loads the model registry and benchmark CSV from the configured work directory and runs inference on CPU. Web forms and API creation use the same score_transaction service:

1. Validate transaction inputs and load the customer and policy in a database transaction. The current RiskPolicy row has primary key 1. Without an explicit model ID, the registry selects the completed, non-validation-only bundle with the highest (validation AP, ID) pair.
2. Retrieve customer history strictly earlier than the candidate timestamp. Apply the saved scope, cap at L, and restore chronological order. A past decline is available when declined is true and its observation timestamp strictly precedes the candidate.
3. FraudPredictor reads the bundle's model and feature contract. Predictors are cached in-process by registry path and bundle ID, up to four. Logistic loads a joblib artifact, XGBoost loads UBJ on a single CPU thread, and neural models are rebuilt from PyTorch weights and scored in CPU inference mode.
4. Convert events to Arrow, use the shared DuckDB feature definitions and stored encoders, and assemble model input via NumPy. For TabM, the score is the mean sigmoid probability across members.
5. Use admin thresholds when set, or load the validation quantiles from the bundle. With 0 ≤ review ≤ hold ≤ 1, a score at or above hold yields HOLD. Otherwise a score at or above review yields REVIEW, and lower scores yield APPROVE. The transaction and risk record are saved atomically. The risk record stores the score, model ID, and applied thresholds. Admin can mark an observed decline and set its observation time. HOLD is a local demo decision without a payment-network integration.

## Database schema

The schema files come from querying sqlite_master on an isolated database after applying the project migrations. [SQLite DDL](SQLITE_SCHEMA.md) · [Schema CSV](schema.csv)

| Table | Relationships and fields |
|---|---|
| transactions_customer | Primary key and display name |
| transactions_card | Customer foreign key and unique card reference |
| transactions_transaction | Card foreign key, unique reference, timestamp, Decimal(13,2) amount, payment method, MCC, merchant ID, city, state, decline flag, and nullable observed time. Indexed on (card_id, timestamp). |
| transactions_riskpolicy | Admin treats primary key 1 as current. Model ID, nullable review and hold thresholds, update time. |
| transactions_riskrecord | One-to-one transaction, model ID, score, decision, applied thresholds, and scoring time |

Business foreign keys use Django PROTECT. Django supplies the auth, permission, session, and migration tables. The app uses USE_TZ=False. The service calls select_for_update, and SQLite provides no row-level locking for it. The demo API requires authentication. Customer-level object permissions, production load, recovery, and concurrent authorization were outside the measured scope.

## Pages and API

| Method and path | Behavior |
|---|---|
| GET /accounts/login/, POST /accounts/login/ | Login form and session login |
| POST /accounts/logout/ | Sign out |
| GET /, POST / | Transaction form with redirect to the result on success |
| GET /transactions/<pk>/ | Risk score, decision, model, card, and amount |
| GET /customers/, GET /customers/<pk>/ | Customer directory and cross-card history. The page displays up to 500 transactions. |
| GET /performance/ | Saved benchmark results |
| GET /api/transactions/ | Up to 500 latest transactions and nested risk records |
| POST /api/transactions/ | Create and score; returns 201 with nested risk |
| GET /api/customers/<pk>/ | Customer, cards, and transactions with scores |
| /admin/ | Customers, cards, observed transaction outcomes, risk policies, and risk records |

The API accepts reference, card, timestamp, amount, payment_method, mcc, merchant_id, and optional blank merchant_city and merchant_state. MCC ranges from 0 to 9999. Payment methods are online, chip, and swipe. The id, declined, and risk fields are read-only. Nested risk includes model_id, score, decision, review_threshold, hold_threshold, and scored_at. Invalid fields return 400, database uniqueness races return 409, a missing bundle returns 503, and a missing object returns 404. A duplicate reference normally returns 400 at serializer validation, as tested. Anonymous API access returned 403.

## Tests and screenshots

The isolated SQLite test used a demo customer, two cards, and three example transactions. Scoring used the real toloka_transformer-c3446806763d checkpoint, and the Model Performance page used the saved benchmark results. The observed default review and hold thresholds were 0.0255144350 and 0.3655575812. A form submission scored approximately 0.0354 and received REVIEW. A threshold override separately demonstrated HOLD.

Django's system check reported zero issues. All 18 application checks and six browser captures passed. The 1440 × 1050 PNG files came from Chrome pointed at a local Django instance. [Test log](tests.csv) · [Example scoring output](system_test_example.yaml)

- [Sign in](screenshots/01-login.png)
- [Submit a transaction](screenshots/02-transaction.png)
- [Inspect a risk decision](screenshots/03-decision.png)
- [Browse cross-card history](screenshots/04-customer-history.png)
- [Review benchmark results](screenshots/05-performance.png)
- [Manage risk settings](screenshots/06-risk-administration.png)
