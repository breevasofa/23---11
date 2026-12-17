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


def write_chart(actual: np.ndarray, predicted: np.ndarray, path: Path):
    width, height, margin = 700, 460, 55
    upper = float(max(actual.max(), predicted.max()) * 1.03)

    def sx(value):
        return margin + value / upper * (width - 2 * margin)

    def sy(value):
        return height - margin - value / upper * (height - 2 * margin)

    dots = "\n".join(
        f'<circle cx="{sx(a):.1f}" cy="{sy(p):.1f}" r="3.5" fill="#2563eb" opacity="0.65"/>'
        for a, p in zip(actual, predicted)
    )
    ticks = "\n".join(
        f'<text x="{sx(v):.1f}" y="{height-margin+22}" text-anchor="middle">{v:,.0f}</text>'
        f'<text x="{margin-10}" y="{sy(v)+4:.1f}" text-anchor="end">{v:,.0f}</text>'
        for v in np.linspace(0, upper, 5)
    )
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="white"/>
<g font-family="Arial,sans-serif" font-size="12" fill="#334155">
<line x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{height-margin}" stroke="#64748b"/>
<line x1="{margin}" y1="{margin}" x2="{margin}" y2="{height-margin}" stroke="#64748b"/>
<line x1="{sx(0)}" y1="{sy(0)}" x2="{sx(upper)}" y2="{sy(upper)}" stroke="#94a3b8" stroke-dasharray="5 5"/>
{ticks}
{dots}
<text x="{width/2}" y="{height-8}" text-anchor="middle">Actual area</text>
<text x="16" y="{height/2}" text-anchor="middle" transform="rotate(-90 16 {height/2})">Predicted area</text>
</g></svg>'''
    path.write_text(svg, encoding="utf-8")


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
    significance.to_csv(HERE / "feature_tests.csv", index=False, float_format="%.6f")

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
    comparison.to_csv(HERE / "cv_results.csv", index=False, float_format="%.6f")

    actual = test[TARGET].to_numpy(dtype=float)
    forecast = predict(train, test, selected)
    baseline = predict(train, test, [])
    predictions = pd.DataFrame({
        "id": test["id"],
        "actual_area": actual,
        "predicted_area": forecast,
        "absolute_error": np.abs(actual - forecast),
    }).sort_values("id")
    predictions.to_csv(HERE / "test_predictions.csv", index=False, float_format="%.3f")
    write_chart(actual, forecast, HERE / "actual_vs_predicted.svg")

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
        "test_intercept_only": metrics(actual, baseline),
        "train_mean_area": float(train[TARGET].mean()),
    }
    (HERE / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("\nFactor tests:\n", significance.to_string(index=False))
    print("\nCV by MAE:\n", comparison[["model", "mae", "rmse", "r2"]].to_string(index=False))
    print("\nExample forecasts:\n", predictions.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
