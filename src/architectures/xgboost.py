"""Histogram XGBoost with categorical fields and early stopping on validation AP."""

import numpy as np
from sklearn.metrics import average_precision_score
import xgboost as xgb


def types(numeric_width, category_width):
    return ["q"] * numeric_width + ["c"] * category_width


def fit(train, y_train, validation, y_validation, feature_names, feature_types, parameters, seed, threads, device):
    config = dict(parameters)
    rounds = config.pop("rounds", 250)
    patience = config.pop("patience", 20)
    max_bin = config.get("max_bin", 256)
    matrices = {"enable_categorical": True, "feature_names": list(feature_names),
                "feature_types": feature_types, "max_bin": max_bin, "nthread": threads}
    dtrain = xgb.QuantileDMatrix(train, label=y_train, **matrices)
    dval = xgb.QuantileDMatrix(validation, label=y_validation, ref=dtrain, **matrices)

    def ap(scores, matrix):
        return "ap", average_precision_score(matrix.get_label(), scores)

    config.update(objective="binary:logistic", tree_method="hist", nthread=threads,
                  seed=seed, device=device, disable_default_eval_metric=1)
    model = xgb.train(config, dtrain, num_boost_round=rounds, evals=[(dval, "validation")],
                      custom_metric=ap, maximize=True, early_stopping_rounds=patience, verbose_eval=10)
    return model[:model.best_iteration + 1]


def predict(model, values):
    return np.asarray(model.inplace_predict(values))
