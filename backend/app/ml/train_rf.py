"""
Offline training script for the Random Forest cooling-prediction model.
Expects a CSV at data/processed/training_table.csv with columns:
    ward_id, delta_ndvi, impervious_fraction, population_density,
    distance_to_coast, ward_area, delta_lst

Usage:
    python -m app.ml.train_rf
"""
import pickle
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold, cross_validate
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(SCRIPT_DIR, "..", "..", "..", "data", "processed", "training_table.csv")
MODEL_PATH = os.path.join(SCRIPT_DIR, "rf_model.pkl")


FEATURES = ["delta_ndvi", "impervious_fraction", "population_density",
            "distance_to_coast", "ward_area"]
TARGET = "delta_lst"


def train():
    print("looking for data")
    if not os.path.exists(CSV_PATH):
        print("No csv file found at the desired location")
        return

    df = pd.read_csv(CSV_PATH)
    X = df[FEATURES]
    y = df[TARGET]
    groups = df["ward_id"]

    rf = RandomForestRegressor(
        n_estimators=200,
        max_depth=8,
        min_samples_leaf=5,
        random_state=42,
    )

    gkf = GroupKFold(n_splits=5)
    scoring = {"r2": "r2", "rmse": "neg_root_mean_squared_error"}
    cv_results = cross_validate(rf, X, y, groups=groups, cv=gkf, scoring=scoring)
    
    r2 = cv_results["test_r2"]
    rmse = -cv_results["test_rmse"]

    print(f"Cross-validated R²:   {r2.mean():.3f} ± {r2.std():.3f}")
    print(f"Cross-validated RMSE: {rmse.mean():.3f}°C")

    rf.fit(X, y)

    print("\nFeature importances:")
    for name, imp in sorted(zip(FEATURES, rf.feature_importances_), key=lambda x: -x[1]):
        print(f"  {name}: {imp:.3f}")

    with open(MODEL_PATH, "wb") as f:
        pickle.dump(rf, f)
    print(f"\nModel successfully saved to {os.path.abspath(MODEL_PATH)}")

if __name__ == "__main__":
    train()
