# Model Training Results (Anomaly Target)

## Random Forest Cross-Validation Results
| Metric | Unconstrained | Constrained (`delta_ndvi_anom` <= 0) |
|---|---|---|
| **CV R²** | -0.0990 | -0.0524 |
| **CV RMSE** | 0.6717 | 0.6553 |

## OLS Regression (Clustered Standard Errors by ward_id)
- **Condition Number**: 4.90e+00
- **`delta_ndvi_anom` Coefficient**: -0.0082
- **`delta_ndvi_anom` 95% CI**: [-0.1419, 0.1256]
- **`delta_ndvi_anom` p-value**: 9.0474e-01

### Full OLS Summary
```text
                            OLS Regression Results                            
==============================================================================
Dep. Variable:         delta_lst_anom   R-squared:                       0.008
Model:                            OLS   Adj. R-squared:                 -0.015
Method:                 Least Squares   F-statistic:                     3.227
Date:                Tue, 06 Oct 2026   Prob (F-statistic):             0.0237
Time:                        17:03:01   Log-Likelihood:                -212.03
No. Observations:                 216   AIC:                             436.1
Df Residuals:                     210   BIC:                             456.3
Df Model:                           5                                         
Covariance Type:              cluster                                         
=======================================================================================
                          coef    std err          z      P>|z|      [0.025      0.975]
---------------------------------------------------------------------------------------
const                9.021e-17      0.014   6.23e-15      1.000      -0.028       0.028
delta_ndvi_anom        -0.0082      0.068     -0.120      0.905      -0.142       0.126
impervious_fraction     0.1270      0.035      3.614      0.000       0.058       0.196
population_density      0.0042      0.019      0.225      0.822      -0.032       0.040
distance_to_coast       0.0333      0.018      1.894      0.058      -0.001       0.068
ward_area               0.0930      0.026      3.640      0.000       0.043       0.143
==============================================================================
Omnibus:                        2.921   Durbin-Watson:                   2.706
Prob(Omnibus):                  0.232   Jarque-Bera (JB):                2.545
Skew:                          -0.210   Prob(JB):                        0.280
Kurtosis:                       3.325   Cond. No.                         4.90
==============================================================================

Notes:
[1] Standard Errors are robust to cluster correlation (CRV1)
```
