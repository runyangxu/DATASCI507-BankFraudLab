# SQLite migration output

Tables present after migrations.

- `auth_group`
- `auth_group_permissions`
- `auth_permission`
- `auth_user`
- `auth_user_groups`
- `auth_user_user_permissions`
- `django_admin_log`
- `django_content_type`
- `django_migrations`
- `django_session`
- `sqlite_sequence`
- `transactions_card`
- `transactions_customer`
- `transactions_riskpolicy`
- `transactions_riskrecord`
- `transactions_transaction`

Application DDL

```sql
CREATE TABLE "transactions_card" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "reference" varchar(60) NOT NULL UNIQUE, "customer_id" bigint NOT NULL REFERENCES "transactions_customer" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE "transactions_customer" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "name" varchar(160) NOT NULL);
CREATE TABLE "transactions_riskpolicy" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "model_id" varchar(96) NOT NULL, "review_threshold" real NULL, "hold_threshold" real NULL, "updated" datetime NOT NULL);
CREATE TABLE "transactions_riskrecord" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "model_id" varchar(96) NOT NULL, "score" real NOT NULL, "decision" varchar(7) NOT NULL, "review_threshold" real NOT NULL, "hold_threshold" real NOT NULL, "scored_at" datetime NOT NULL, "transaction_id" bigint NOT NULL UNIQUE REFERENCES "transactions_transaction" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE "transactions_transaction" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "reference" varchar(80) NOT NULL UNIQUE, "timestamp" datetime NOT NULL, "amount" decimal NOT NULL, "payment_method" varchar(6) NOT NULL, "mcc" smallint unsigned NOT NULL CHECK ("mcc" >= 0), "merchant_id" bigint NOT NULL, "merchant_city" varchar(100) NOT NULL, "merchant_state" varchar(100) NOT NULL, "declined" bool NOT NULL, "card_id" bigint NOT NULL REFERENCES "transactions_card" ("id") DEFERRABLE INITIALLY DEFERRED, "decline_observed_at" datetime NULL);
CREATE INDEX "transaction_card_id_3010c9_idx" ON "transactions_transaction" ("card_id", "timestamp");
CREATE INDEX "transactions_card_customer_id_b6c30da8" ON "transactions_card" ("customer_id");
CREATE INDEX "transactions_transaction_card_id_b6891695" ON "transactions_transaction" ("card_id");
```
