"""Reproducible regression analysis for mkd_gkh.csv (target: area).

Run from any directory: python analyze_area.py
Only pandas and numpy are required.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
SOURCE_URL = (
    "https://github.com/junaart/ForStudents/raw/refs/heads/main/"
    "Big_Data/Lesson_4/mkd_gkh.csv"
)
TARGET = "area"
NUMERIC = {"year", "apartments"}
SEED = 42
N_PERMUTATIONS = 4999
ALPHA = 0.05


def matrix(frame: pd.DataFrame, features: list[str], columns=None):
    parts = []
    for feature in features:
        if feature in NUMERIC:
            parts.append(frame[[feature]].astype(float))
        else:
            parts.append(pd.get_dummies(frame[feature], prefix=feature, drop_first=True, dtype=float))
    x = pd.concat(parts, axis=1) if parts else pd.DataFrame(index=frame.index)
    if columns is not None:
        x = x.reindex(columns=columns, fill_value=0.0)
    return np.column_stack((np.ones(len(frame)), x.to_numpy(dtype=float))), list(x.columns)


def predict(train: pd.DataFrame, other: pd.DataFrame, features: list[str]):
    x_train, columns = matrix(train, features)
    beta = np.linalg.lstsq(x_train, train[TARGET].to_numpy(dtype=float), rcond=None)[0]
    x_other, _ = matrix(other, features, columns)
    return x_other @ beta


def permutation_pvalue(train: pd.DataFrame, feature: str, seed: int):
    x, _ = matrix(train, [feature])
    # Projection on the factor after removing the intercept.
    x = x[:, 1:] - x[:, 1:].mean(axis=0)
    q, r = np.linalg.qr(x, mode="reduced")
    rank = int(np.linalg.matrix_rank(r))
    q = q[:, :rank]
    y = train[TARGET].to_numpy(dtype=float)
    y = y - y.mean()
    total = float(y @ y)
    observed_r2 = float(np.sum((q.T @ y) ** 2) / total)
    rng = np.random.default_rng(seed)
    exceed = 0
    for _ in range(N_PERMUTATIONS):
        shuffled = rng.permutation(y)
        r2 = float(np.sum((q.T @ shuffled) ** 2) / total)
        exceed += r2 >= observed_r2 - 1e-12
    return rank, observed_r2, (exceed + 1) / (N_PERMUTATIONS + 1)


def holm_adjust(pvalues: np.ndarray):
    order = np.argsort(pvalues)
    adjusted = np.empty(len(pvalues))
    running_max = 0.0
    for position, index in enumerate(order):
        running_max = max(running_max, (len(pvalues) - position) * pvalues[index])
        adjusted[index] = min(1.0, running_max)
    return adjusted


def cross_validation(train: pd.DataFrame, features: list[str], folds: list[np.ndarray]):
    y_true, y_pred = [], []
    all_positions = np.arange(len(train))
    for validation in folds:
        fit_positions = np.setdiff1d(all_positions, validation)
        fitted = train.iloc[fit_positions]
        held_out = train.iloc[validation]
        y_true.extend(held_out[TARGET].to_numpy(dtype=float))
        y_pred.extend(predict(fitted, held_out, features))
    return metrics(np.asarray(y_true), np.asarray(y_pred))


def metrics(y: np.ndarray, predictions: np.ndarray):
    error = y - predictions
    return {
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(np.sqrt(np.mean(error**2))),
        "r2": float(1 - np.sum(error**2) / np.sum((y - y.mean()) ** 2)),
    }


def main():
    data = pd.read_csv(HERE / "mkd_gkh.csv")
    assert data.shape == (400, 15), "Unexpected source dimensions"
    assert data.isna().sum().sum() == 0, "Missing values need explicit handling"
    assert data["id"].is_unique, "Duplicate identifiers"
    features = [name for name in data.columns if name not in {"id", TARGET}]

    shuffled = np.random.default_rng(SEED).permutation(len(data))
    train = data.iloc[shuffled[:320]].reset_index(drop=True)
    test = data.iloc[shuffled[320:]].reset_index(drop=True)

    rows = []
    for index, feature in enumerate(features):
        df, train_r2, p = permutation_pvalue(train, feature, SEED + 100 + index)
        rows.append({"feature": feature, "df": df, "train_r2": train_r2, "p": p})
    significance = pd.DataFrame(rows)
    significance["holm_p"] = holm_adjust(significance["p"].to_numpy())
    significance["significant"] = significance["holm_p"] < ALPHA
    significance = significance.sort_values("holm_p", kind="stable")

    selected = significance.loc[significance["significant"], "feature"].tolist()
    fold_positions = np.array_split(np.random.default_rng(SEED + 1).permutation(len(train)), 5)
    candidates = [("intercept_only", [])]
    candidates += [(f"single_{name}", [name]) for name in features]
    candidates += [("all_features", features)]
    if selected:
        candidates += [("significant_features", selected)]
    comparisons = []
    for name, columns in candidates:
        result = cross_validation(train, columns, fold_positions)
        comparisons.append({"model": name, "features": ", ".join(columns), **result})
    comparison = pd.DataFrame(comparisons).sort_values("mae")

    actual = test[TARGET].to_numpy(dtype=float)
    forecast = predict(train, test, selected)
    predictions = pd.DataFrame({
        "id": test["id"],
        "actual_area": actual,
        "predicted_area": forecast,
        "absolute_error": np.abs(actual - forecast),
    }).sort_values("id")

    report = {
        "source": SOURCE_URL,
        "rows": len(data),
        "train_rows": len(train),
        "test_rows": len(test),
        "split_seed": SEED,
        "alpha": ALPHA,
        "permutations_per_factor": N_PERMUTATIONS,
        "multiple_testing": "Holm",
        "selected_features": selected,
        "test": metrics(actual, forecast),
        "train_mean_area": float(train[TARGET].mean()),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("\nFactor tests:\n", significance.to_string(index=False))
    print("\nCV by MAE:\n", comparison[["model", "mae", "rmse", "r2"]].to_string(index=False))
    print("\nExample forecasts:\n", predictions.head(10).to_string(index=False))
    return significance, comparison, predictions, report


if __name__ == "__main__":
    main()
