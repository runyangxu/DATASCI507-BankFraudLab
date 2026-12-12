"""Logistic regression with an imputed, scaled and one-hot-encoded input."""

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def build(numeric_width, category_width, parameters, seed):
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scale", StandardScaler()),
    ])
    preprocess = ColumnTransformer([
        ("numeric", numeric, list(range(numeric_width))),
        ("category", OneHotEncoder(handle_unknown="ignore"),
         list(range(numeric_width, numeric_width + category_width))),
    ], sparse_threshold=1)
    model = LogisticRegression(solver="lbfgs", random_state=seed, **parameters)
    return Pipeline([("encode", preprocess), ("model", model)])
