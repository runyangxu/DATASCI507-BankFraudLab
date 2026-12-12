"""Define the prediction cohort and the causal transaction stream."""

WARMUP, TRAIN, VALIDATION, TEST_2018, TEST_2019 = range(5)
SPLITS = {"warmup": WARMUP, "train": TRAIN, "validation": VALIDATION,
          "test_2018": TEST_2018, "test_2019": TEST_2019}


def register_cohort(db):
    """Expose all observed events, with labels only for eligible prediction rows."""
    db.execute("""
        CREATE VIEW event_stream AS
        SELECT *,
            CASE project_split
                WHEN 'warmup' THEN 0 WHEN 'train' THEN 1 WHEN 'validation' THEN 2
                WHEN 'test_2018' THEN 3 WHEN 'test_2019' THEN 4
            END::UTINYINT AS split_id,
            CASE WHEN project_split != 'warmup'
                       AND label_source != 'ibm_original'
                       AND scenario != 'attempt on a blocked card'
                 THEN is_fraud END::TINYINT AS target,
            CASE WHEN label_source = 'ibm_original' THEN 'ibm_original_fraud'
                 WHEN scenario = 'attempt on a blocked card' THEN 'blocked_card_attempt'
                 ELSE 'eligible_label' END AS target_policy
        FROM transactions WHERE txn_year BETWEEN 1991 AND 2019
    """)
    db.execute("CREATE VIEW prediction_cohort AS SELECT * FROM event_stream WHERE target IS NOT NULL")
