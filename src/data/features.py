"""Shared transaction feature definitions for the behavioral and full cohorts."""

CURRENT_NUMERIC = (
    "amount", "log_amount", "refund", "amount_cents", "round_10", "round_100",
    "micro_amount", "hour", "minute", "weekday", "month", "weekend",
    "clock_sin", "clock_cos", "weekday_sin", "weekday_cos", "month_sin", "month_cos",
)
STRICT_CATEGORIES = ("payment_method", "grouped_mcc")
FULL_CATEGORIES = STRICT_CATEGORIES + ("raw_mcc", "merchant_id", "merchant_city", "merchant_state")

# ISO hierarchy and its special cases follow the ICAIF 2026 benchmark's IBM CCF
# feature implementation in src/fraud_benchmark/experiments/features/ibm_ccf.py.
MCC_MERGES = {
    5169: 5169, 5172: 5169, 5192: 5192, 5122: 5122, 5139: 5139, 5137: 5139,
    5111: 5111, 5044: 5111, 5021: 5111, 5099: 5099, 5085: 5099, 5039: 5099,
    5074: 5099, 5094: 5094, 5047: 5047, 5013: 5013, 5051: 5051, 5046: 5046,
    5045: 5045, 5065: 5045, 5072: 5045,
}


def mcc_group(value: int) -> int:
    if value <= 0:
        return 0
    if 3000 <= value < 4000:
        return 3000 if value < 3300 else 3300 if value < 3500 else 3500
    if 5815 <= value <= 5818:
        return 5815
    if 5700 <= value < 8000:
        return value // 10
    if value == 1499 or value >= 10000:
        return value
    return MCC_MERGES.get(value, int(str(value)[:2]))


def register_features(db):
    db.create_function("group_mcc", mcc_group, ["INTEGER"], "INTEGER")
    db.execute("""
        CREATE TEMP TABLE mcc_groups AS
        SELECT mcc, group_mcc(mcc) AS grouped_mcc FROM (SELECT DISTINCT mcc FROM event_stream)
    """)
    db.execute("""
        CREATE VIEW feature_rows AS
        WITH events AS (
            SELECT events.*,
                   abs(amount) AS magnitude,
                   hour(timestamp) AS local_hour,
                   minute(timestamp) AS local_minute,
                   isodow(timestamp) - 1 AS local_weekday,
                   month(timestamp) AS local_month,
                   nullif(upper(trim(merchant_city)), '') AS city,
                   nullif(upper(trim(merchant_state)), '') AS state
            FROM event_stream AS events
        )
        SELECT row_id, "user"::INTEGER AS user_key, card::INTEGER AS card_key,
            epoch_ms(timestamp) AS time_ms, merchant_id AS merchant_key,
            CASE WHEN city IS NOT NULL AND state IS NOT NULL THEN hash(state, city) ELSE 0 END AS city_key,
            CASE WHEN state IS NOT NULL THEN hash(state) ELSE 0 END AS state_key,
            split_id, coalesce(target, -1)::TINYINT AS target,
            coalesce(upper(trim(errors)) NOT IN ('', 'NA', 'N/A', 'NULL', 'NONE'), false)
                AS prior_decline_observation,
            amount, sign(amount) * ln(1 + magnitude) AS log_amount,
            (amount < 0)::INTEGER AS refund,
            round(magnitude * 100)::BIGINT % 100 AS amount_cents,
            (magnitude > 0 AND magnitude % 10 = 0)::INTEGER AS round_10,
            (magnitude > 0 AND magnitude % 100 = 0)::INTEGER AS round_100,
            (magnitude > 0 AND magnitude < 0.10)::INTEGER AS micro_amount,
            local_hour AS hour, local_minute AS minute, local_weekday AS weekday,
            local_month AS month, (local_weekday >= 5)::INTEGER AS weekend,
            sin((60 * local_hour + local_minute) * pi() / 720) AS clock_sin,
            cos((60 * local_hour + local_minute) * pi() / 720) AS clock_cos,
            sin(local_weekday * 2 * pi() / 7) AS weekday_sin,
            cos(local_weekday * 2 * pi() / 7) AS weekday_cos,
            sin((local_month - 1) * pi() / 6) AS month_sin,
            cos((local_month - 1) * pi() / 6) AS month_cos,
            CASE lower(trim(use_chip))
                WHEN 'online transaction' THEN 'online'
                WHEN 'chip transaction' THEN 'chip'
                WHEN 'swipe transaction' THEN 'swipe'
            END AS payment_method,
            grouped_mcc::VARCHAR AS grouped_mcc, mcc::VARCHAR AS raw_mcc,
            merchant_id::VARCHAR AS merchant_id, city AS merchant_city, state AS merchant_state
        FROM events LEFT JOIN mcc_groups USING (mcc)
    """)
