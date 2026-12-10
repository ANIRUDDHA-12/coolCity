import os
import pandas as pd
import numpy as np
import joblib
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold, cross_validate
from sklearn.preprocessing import StandardScaler
import statsmodels.api as sm

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    # data/processed is up 3 levels from backend/app/ml
    data_path = os.path.join(script_dir, '../../../data/processed/training_table.csv')
    df = pd.read_csv(data_path)

    features = [
        'delta_ndvi_anom', 
        'impervious_fraction', 
        'population_density', 
        'distance_to_coast', 
        'ward_area'
    ]
    target = 'delta_lst_anom'
    group_col = 'ward_id'

    X_raw = df[features]
    y = df[target]
    groups = df[group_col]

    # Standardize features to fix multicollinearity
    scaler = StandardScaler()
    X = pd.DataFrame(scaler.fit_transform(X_raw), columns=X_raw.columns, index=X_raw.index)

    # --- Random Forest ---
    gkf = GroupKFold(n_splits=5)
    
    # 1. Unconstrained Model
    unconstrained_rf = RandomForestRegressor(random_state=42)
    cv_unconstrained = cross_validate(
        unconstrained_rf, X, y, groups=groups, cv=gkf, 
        scoring=('r2', 'neg_root_mean_squared_error'),
        return_train_score=False
    )
    unconst_r2 = np.mean(cv_unconstrained['test_r2'])
    unconst_rmse = -np.mean(cv_unconstrained['test_neg_root_mean_squared_error'])
    
    # 2. Constrained Model
    monotonic_cst = [-1, 0, 0, 0, 0]
    constrained_rf = RandomForestRegressor(random_state=42, monotonic_cst=monotonic_cst)
    cv_constrained = cross_validate(
        constrained_rf, X, y, groups=groups, cv=gkf, 
        scoring=('r2', 'neg_root_mean_squared_error'),
        return_train_score=False
    )
    const_r2 = np.mean(cv_constrained['test_r2'])
    const_rmse = -np.mean(cv_constrained['test_neg_root_mean_squared_error'])
    
    # Fit final constrained model and save
    constrained_rf.fit(X, y)
    model_path = os.path.join(script_dir, 'rf_model_anom.pkl')
    joblib.dump(constrained_rf, model_path)
    
    # Save the feature scaler for identical transformations in predict/simulate
    scaler_path = os.path.join(script_dir, 'feature_scaler_anom.pkl')
    joblib.dump(scaler, scaler_path)
    
    # --- OLS Regression ---
    X_sm = sm.add_constant(X)
    ols_model = sm.OLS(y, X_sm)
    # Fit with clustered standard errors
    ols_results = ols_model.fit(cov_type='cluster', cov_kwds={'groups': groups})
    
    coef = ols_results.params['delta_ndvi_anom']
    p_val = ols_results.pvalues['delta_ndvi_anom']
    conf_int = ols_results.conf_int().loc['delta_ndvi_anom']
    ci_lower, ci_upper = conf_int[0], conf_int[1]
    
    summary_str = ols_results.summary().as_text()
    
    # --- Generate Markdown Report ---
    report_path = os.path.join(script_dir, '../../../data/processed/model_anom_results.md')
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    report_content = f"""# Model Training Results (Anomaly Target)

## Random Forest Cross-Validation Results
| Metric | Unconstrained | Constrained (`delta_ndvi_anom` <= 0) |
|---|---|---|
| **CV R²** | {unconst_r2:.4f} | {const_r2:.4f} |
| **CV RMSE** | {unconst_rmse:.4f} | {const_rmse:.4f} |

## OLS Regression (Clustered Standard Errors by ward_id)
- **Condition Number**: {ols_results.condition_number:.2e}
- **`delta_ndvi_anom` Coefficient**: {coef:.4f}
- **`delta_ndvi_anom` 95% CI**: [{ci_lower:.4f}, {ci_upper:.4f}]
- **`delta_ndvi_anom` p-value**: {p_val:.4e}

### Full OLS Summary
```text
{summary_str}
```
"""
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report_content)
        
    print("Successfully trained models and generated report at data/processed/model_anom_results.md.")

if __name__ == "__main__":
    main()
