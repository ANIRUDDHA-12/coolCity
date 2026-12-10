"""
Budget optimizer: K-Means clusters wards by typology (diversity pre-processing),
then PuLP solves an Integer Linear Program to select the budget-optimal set of
ward interventions.

K-Means does NOT decide the allocation — it only groups wards so the ILP can be
constrained to pick at least one ward per cluster, avoiding a lopsided plan.
"""


import os
os.environ["TMPDIR"] = "C:\\pulp_tmp"
os.environ["TEMP"] = "C:\\pulp_tmp"
os.environ["TMP"] = "C:\\pulp_tmp"


import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from pulp import LpProblem, LpMaximize, LpVariable, lpSum, LpBinary, PULP_CBC_CMD,LpStatus


def cluster_wards(wards_df: pd.DataFrame, k_range=range(3, 9)) -> pd.DataFrame:
    features = wards_df[["hvi_score", "cost_per_sqm", "greenery_deficit"]]
    scaled = StandardScaler().fit_transform(features)

    best_k, best_score, best_labels = None, -1, None
    for k in k_range:
        km = KMeans(n_clusters=k, n_init=10, random_state=42).fit(scaled)
        score = silhouette_score(scaled, km.labels_)
        if score > best_score:
            best_k, best_score, best_labels = k, score, km.labels_

    wards_df = wards_df.copy()
    wards_df["cluster"] = best_labels
    return wards_df


def optimize_budget(wards_df: pd.DataFrame, budget: float) -> list[dict]:
    """
    wards_df must contain: ward_id, predicted_cooling, population, cost, cluster
    Returns a ranked list of selected wards.
    """
    prob = LpProblem("BudgetOptimizer", LpMaximize)

    x = {row.ward_id: LpVariable(f"x_{row.ward_id}", cat=LpBinary)
         for row in wards_df.itertuples()}

    # Objective: maximize population-weighted cooling benefit
    prob += lpSum(
        row.predicted_cooling * row.population * x[row.ward_id]
        for row in wards_df.itertuples()
    )

    # Budget constraint
    prob += lpSum(row.cost * x[row.ward_id] for row in wards_df.itertuples()) <= budget

    # Diversity constraint — at least one ward per K-Means cluster, if budget allows
    for cluster_id in wards_df["cluster"].unique():
        cluster_wards = wards_df[wards_df["cluster"] == cluster_id]["ward_id"]
        prob += lpSum(x[w] for w in cluster_wards) >= 1

    prob.solve(PULP_CBC_CMD(msg=0))
    prob.solve(PULP_CBC_CMD(msg=0))

    status = LpStatus[prob.status]
    if status != "Optimal":
        min_cost_per_cluster = wards_df.groupby("cluster")["cost"].min()
        minimum_feasible_budget = min_cost_per_cluster.sum()
        raise ValueError(
            f"No feasible allocation exists for budget {budget:,.0f}. "
            f"Solver status: {status}. Minimum budget required to satisfy "
            f"the diversity constraint across all clusters: "
            f"{minimum_feasible_budget:,.0f}."
        )

    selected_ids = [w for w, var in x.items() if var.value() == 1]
    selected = wards_df[wards_df["ward_id"].isin(selected_ids)]
    selected = selected.sort_values("predicted_cooling", ascending=False)

    return selected.to_dict(orient="records")
