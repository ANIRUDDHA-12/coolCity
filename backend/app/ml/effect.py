"""
OLS-derived effect coefficients for urban heat mitigation.
Source: data/processed/model_anom_results.md

Validated OLS (ward-clustered SE, n=216, target = delta_lst_anom in degC) gives:
- impervious_fraction coefficient: 2.48 degC per unit (95% CI: 1.14 to 3.83)
- delta_ndvi_anom is not statistically significant (p = 0.905)
"""

EFFECT_COEF: float = 2.48
EFFECT_CI: tuple[float, float] = (1.14, 3.83)
