"""Aggregations: win-rates with Wilson confidence intervals.

All aggregators take a long-form DataFrame with one row per (run, item) and a
``win`` column, and return a per-item rollup.
"""
from __future__ import annotations

import math

import pandas as pd

Z_95 = 1.959963984540054  # 95% normal-dist quantile


def wilson_bounds(wins: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Return (lower, upper) Wilson score interval for a binomial proportion."""
    if n == 0:
        return 0.0, 0.0
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, centre - margin), min(1.0, centre + margin)


def aggregate(df: pd.DataFrame, group_col: str) -> pd.DataFrame:
    """Group by ``group_col`` and compute n, wins, win_rate, wilson_lower."""
    if df.empty:
        return pd.DataFrame(
            columns=[group_col, "n", "wins", "win_rate", "wilson_lower"]
        )
    grouped = (
        df.groupby(group_col)["win"]
        .agg(n="count", wins="sum")
        .reset_index()
    )
    grouped["wins"] = grouped["wins"].astype(int)
    grouped["win_rate"] = grouped["wins"] / grouped["n"]
    bounds = grouped.apply(
        lambda r: wilson_bounds(int(r["wins"]), int(r["n"])), axis=1
    )
    grouped["wilson_lower"] = [b[0] for b in bounds]
    grouped["wilson_upper"] = [b[1] for b in bounds]
    return grouped.sort_values("wilson_lower", ascending=False).reset_index(drop=True)


def card_pick_rate(card_choice_df: pd.DataFrame) -> pd.DataFrame:
    """Per card: how often offered, how often picked, pick-rate."""
    if card_choice_df.empty:
        return pd.DataFrame(
            columns=["card_id", "offered", "picked", "pick_rate"]
        )
    g = (
        card_choice_df.groupby("card_id")["was_picked"]
        .agg(offered="count", picked="sum")
        .reset_index()
    )
    g["picked"] = g["picked"].astype(int)
    g["pick_rate"] = g["picked"] / g["offered"]
    return g


def encounter_damage(encounter_df: pd.DataFrame) -> pd.DataFrame:
    """Per encounter: visits, avg/median/max damage, deaths-here."""
    if encounter_df.empty:
        return pd.DataFrame(
            columns=[
                "encounter_id",
                "room_type",
                "visits",
                "avg_damage",
                "median_damage",
                "max_damage",
                "deaths",
            ]
        )
    g = (
        encounter_df.groupby(["encounter_id", "room_type"])
        .agg(
            visits=("damage_taken", "count"),
            avg_damage=("damage_taken", "mean"),
            median_damage=("damage_taken", "median"),
            max_damage=("damage_taken", "max"),
            deaths=("is_death_room", "sum"),
        )
        .reset_index()
    )
    g["deaths"] = g["deaths"].astype(int)
    g["death_rate"] = g["deaths"] / g["visits"]
    return g.sort_values("avg_damage", ascending=False).reset_index(drop=True)


def death_summary(runs_df: pd.DataFrame) -> pd.DataFrame:
    """Top killers by killed_by_encounter (for losses only)."""
    if runs_df.empty:
        return pd.DataFrame(columns=["killed_by_encounter", "deaths"])
    losses = runs_df[~runs_df["win"]]
    if losses.empty:
        return pd.DataFrame(columns=["killed_by_encounter", "deaths"])
    g = (
        losses.groupby("killed_by_encounter")
        .size()
        .reset_index(name="deaths")
        .sort_values("deaths", ascending=False)
        .reset_index(drop=True)
    )
    return g
