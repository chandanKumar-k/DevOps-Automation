from fastapi import APIRouter
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
import numpy as np


router = APIRouter(prefix="/api/ml", tags=["machine-learning"])


@router.get("/demand")
async def demand_forecast():
    rng = np.random.default_rng(42)
    n = 600
    historical_activity = rng.integers(10, 500, n)
    total_seats = rng.integers(20, 300, n)
    day_of_week = rng.integers(0, 7, n)
    category_popularity = rng.uniform(0.4, 1.0, n)
    days_until_start = rng.integers(1, 90, n)
    demand = (
        historical_activity * 0.42
        + total_seats * 0.18
        + category_popularity * 80
        + np.where(day_of_week >= 4, 30, 0)
        - days_until_start * 0.22
        + rng.normal(0, 18, n)
    )
    features = np.column_stack(
        [historical_activity, total_seats, day_of_week, category_popularity, days_until_start]
    )
    x_train, x_test, y_train, y_test = train_test_split(features, demand, test_size=0.25, random_state=42)
    model = RandomForestRegressor(n_estimators=80, max_depth=8, random_state=42)
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    baseline = np.full_like(y_test, y_train.mean())
    return {
        "data_source": "synthetic",
        "synthetic": True,
        "training_rows": len(x_train),
        "test_rows": len(x_test),
        "model": "RandomForestRegressor",
        "baseline": "Mean demand",
        "metrics": {
            "model_mae": round(float(mean_absolute_error(y_test, predictions)), 2),
            "model_rmse": round(float(mean_squared_error(y_test, predictions) ** 0.5), 2),
            "model_r2": round(float(r2_score(y_test, predictions)), 3),
            "baseline_mae": round(float(mean_absolute_error(y_test, baseline)), 2),
            "baseline_rmse": round(float(mean_squared_error(y_test, baseline) ** 0.5), 2),
            "baseline_r2": round(float(r2_score(y_test, baseline)), 3),
        },
        "feature_importance": {
            name: round(float(value), 3)
            for name, value in zip(
                ["historical_activity", "total_seats", "day_of_week", "category_popularity", "days_until_start"],
                model.feature_importances_,
            )
        },
        "limitations": [
            "Training data is synthetic and not university-specific.",
            "The model predicts demand from a limited feature set.",
            "No seasonality, prerequisites, timetable collisions, or student cohorts are modelled.",
        ],
    }
