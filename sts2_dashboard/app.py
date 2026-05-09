"""Streamlit dashboard for Slay the Spire 2 run analysis."""
from __future__ import annotations

import sys
import time
from pathlib import Path

# Streamlit runs this file as a script, so the project root isn't on sys.path.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import pandas as pd
import plotly.express as px
import streamlit as st

from sts2_dashboard.config import (
    CHARACTERS,
    DATA_DIR,
    STARTER_CARDS,
    STEAM_HISTORY_PATH,
    character_color_map,
    pretty,
)
from sts2_dashboard.parser import (
    card_choice_df,
    deck_df,
    encounter_df,
    event_df,
    parse_directory,
    relic_df,
    runs_df,
)
from sts2_dashboard.stats import aggregate, card_pick_rate, death_summary, encounter_damage
from sts2_dashboard.sync import sync_runs


# --- Cached loaders --------------------------------------------------------

def _data_signature(data_dir: Path) -> tuple:
    """Cache key built from filenames + mtimes — invalidates on any change."""
    return tuple(
        sorted((p.name, int(p.stat().st_mtime), p.stat().st_size)
               for p in data_dir.glob("*.run"))
    )


@st.cache_data(show_spinner=False)
def load_data(_signature: tuple):
    records = parse_directory(DATA_DIR)
    return dict(
        records=records,
        runs=runs_df(records),
        decks=deck_df(records),
        choices=card_choice_df(records),
        relics=relic_df(records),
        events=event_df(records),
        encounters=encounter_df(records),
    )


# --- Helpers ---------------------------------------------------------------

def fmt_table(df: pd.DataFrame, name_col: str) -> pd.DataFrame:
    out = df.copy()
    out[name_col] = out[name_col].map(pretty)
    if "win_rate" in out.columns:
        out["win_rate"] = (out["win_rate"] * 100).round(1)
    if "wilson_lower" in out.columns:
        out["wilson_lower"] = (out["wilson_lower"] * 100).round(1)
    if "wilson_upper" in out.columns:
        out = out.drop(columns=["wilson_upper"])
    if "pick_rate" in out.columns:
        out["pick_rate"] = (out["pick_rate"] * 100).round(1)
    if "death_rate" in out.columns:
        out["death_rate"] = (out["death_rate"] * 100).round(1)
    if "avg_damage" in out.columns:
        out["avg_damage"] = out["avg_damage"].round(1)
    if "median_damage" in out.columns:
        out["median_damage"] = out["median_damage"].round(1)
    return out


def filter_by_character(d: dict, character: str | None) -> dict:
    if not character or character == "All":
        return d
    out = {}
    for k, v in d.items():
        if k == "records":
            out[k] = [r for r in v if r.character == character]
        elif isinstance(v, pd.DataFrame) and "character" in v.columns:
            out[k] = v[v["character"] == character].copy()
        else:
            out[k] = v
    return out


def metric_row(runs: pd.DataFrame) -> None:
    total = len(runs)
    wins = int(runs["win"].sum()) if total else 0
    win_rate = (wins / total * 100) if total else 0
    avg_floor = runs["final_floor"].mean() if total else 0
    play_time_h = runs["run_time"].sum() / 3600 if total else 0
    cols = st.columns(4)
    cols[0].metric("Runs", total)
    cols[1].metric("Wins", f"{wins} ({win_rate:.1f}%)")
    cols[2].metric("Avg final floor", f"{avg_floor:.1f}")
    cols[3].metric("Total play time", f"{play_time_h:.1f} h")


# --- Tabs ------------------------------------------------------------------

def tab_overview(d: dict) -> None:
    runs = d["runs"]
    metric_row(runs)

    with st.expander("ℹ️ What does *Wilson lower* mean?"):
        st.markdown(
            """
A naive win-rate (`wins / picks`) is misleading on small samples — pick a card
once, win → 100%. Pick it twice, lose both → 0%. Neither is real evidence.

The **Wilson lower bound** is the lower edge of a 95% confidence interval
around the true win rate, accounting for sample size:

- **Small n** → wide interval, lower bound shrinks toward 0
- **Large n** → tight interval, lower bound ≈ raw win rate

Sort tables by **Wilson lower** to surface cards/relics/events that have both
a high win rate **and** enough samples to back it up. A 100%-on-1-pick card
ranks below a 70%-on-50-picks card, where it belongs.

The raw `n`, `wins`, and `win rate %` columns are always shown alongside —
sort by whichever fits the question.
            """
        )

    if runs.empty:
        st.info("No runs found yet.")
        return

    st.subheader("Win rate by character")
    by_char = (
        runs.groupby("character")["win"]
        .agg(runs="count", wins="sum")
        .reset_index()
    )
    by_char["win_rate_%"] = (by_char["wins"] / by_char["runs"] * 100).round(1)
    by_char["character"] = by_char["character"].map(pretty)
    fig = px.bar(
        by_char, x="character", y="win_rate_%", text="wins",
        hover_data=["runs"], color="character",
        color_discrete_map=character_color_map(),
    )
    fig.update_layout(yaxis_title="Win rate %", xaxis_title="", showlegend=False)
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Recent runs")
    recent = runs.sort_values("start_time", ascending=False).head(20).copy()
    recent["character"] = recent["character"].map(pretty)
    recent["killed_by"] = recent["killed_by_encounter"].map(pretty)
    st.dataframe(
        recent[["start_time", "character", "win", "ascension",
                "final_floor", "killed_by", "run_time"]],
        use_container_width=True,
        hide_index=True,
    )


def _card_table(decks: pd.DataFrame, choices: pd.DataFrame) -> pd.DataFrame:
    agg = aggregate(decks, "card_id")
    pick = card_pick_rate(choices)
    merged = agg.merge(pick, on="card_id", how="left")
    table = fmt_table(merged, "card_id")
    return table.rename(columns={
        "card_id": "Card", "n": "n (runs)", "win_rate": "win rate %",
        "wilson_lower": "Wilson lower %", "offered": "offered (times)",
        "picked": "picked (times)", "pick_rate": "pick rate %",
    })


def tab_cards(d: dict) -> None:
    decks = d["decks"]
    choices = d["choices"]
    if decks.empty:
        st.info("No card data.")
        return

    decks = decks[~decks["card_id"].isin(STARTER_CARDS)]
    if not choices.empty:
        choices = choices[~choices["card_id"].isin(STARTER_CARDS)]

    st.subheader("Cards in your final deck — win rate")
    st.caption(
        "Each row = a card that ended up in your deck at the run's end. "
        "**n** = runs containing the card, **wins** = runs where you won with it. "
        "Sort by **Wilson lower** to balance win-rate against sample size. "
        "Basic Strike / Defend starter cards are excluded."
    )

    chars_present = sorted(decks["character"].unique().tolist())
    if len(chars_present) <= 1:
        st.dataframe(_card_table(decks, choices),
                     use_container_width=True, hide_index=True)
        return

    sub_tabs = st.tabs([pretty(c) for c in chars_present])
    for tab, char in zip(sub_tabs, chars_present):
        with tab:
            char_decks = decks[decks["character"] == char]
            char_choices = (
                choices[choices["character"] == char] if not choices.empty else choices
            )
            st.dataframe(_card_table(char_decks, char_choices),
                         use_container_width=True, hide_index=True)


def tab_relics(d: dict) -> None:
    relics = d["relics"]
    if relics.empty:
        st.info("No relic data.")
        return
    st.subheader("Relics — win rate when held at run end")
    st.caption("Sort by Wilson lower bound to balance win-rate against sample size.")
    agg = aggregate(relics, "relic_id")
    table = fmt_table(agg, "relic_id").rename(columns={
        "relic_id": "Relic", "n": "n (runs)", "wins": "wins",
        "win_rate": "win rate %", "wilson_lower": "Wilson lower %",
    })
    st.dataframe(table, use_container_width=True, hide_index=True)


def tab_events(d: dict) -> None:
    events = d["events"]
    if events.empty:
        st.info("No event data.")
        return

    st.subheader("Events — by event")
    by_event = aggregate(events.drop_duplicates(["file", "event_id"]), "event_id")
    table = fmt_table(by_event, "event_id").rename(columns={
        "event_id": "Event", "n": "n (runs)", "win_rate": "win rate %",
        "wilson_lower": "Wilson lower %",
    })
    st.dataframe(table, use_container_width=True, hide_index=True)

    st.subheader("Event choices — by individual choice")
    st.caption("Choice keys come from the game's localization table.")
    by_choice = aggregate(events, "choice_key")
    by_choice["choice_key"] = by_choice["choice_key"].fillna("?")
    st.dataframe(
        fmt_table(by_choice, "choice_key").rename(columns={
            "choice_key": "Choice", "n": "n (picks)",
            "win_rate": "win rate %", "wilson_lower": "Wilson lower %",
        }),
        use_container_width=True, hide_index=True,
    )


def tab_enemies(d: dict) -> None:
    runs = d["runs"]
    encs = d["encounters"]
    if runs.empty:
        st.info("No data.")
        return

    st.subheader("Top killers")
    st.caption("Encounters that ended your run, ranked by death count.")
    deaths = death_summary(runs)
    if not deaths.empty:
        deaths["killer"] = deaths["killed_by_encounter"].map(pretty)
        fig = px.bar(deaths.head(15), x="killer", y="deaths",
                     color="deaths", color_continuous_scale="Reds")
        fig.update_layout(xaxis_title="", yaxis_title="Deaths caused")
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Avg damage taken per encounter")
    st.caption(
        "How much damage each encounter typically deals you. Filter by room type. "
        "Multi-monster encounters are aggregated as a single fight."
    )
    rt_filter = st.multiselect(
        "Room type", ["monster", "elite", "boss"],
        default=["elite", "boss"],
    )
    enc = encounter_damage(encs[encs["room_type"].isin(rt_filter)])
    enc_table = fmt_table(enc, "encounter_id").rename(columns={
        "encounter_id": "Encounter", "room_type": "Type",
        "visits": "visits", "avg_damage": "avg dmg",
        "median_damage": "median dmg", "max_damage": "max dmg",
        "deaths": "deaths", "death_rate": "death rate %",
    })
    st.dataframe(enc_table, use_container_width=True, hide_index=True)

    st.subheader("Death floor distribution")
    losses = runs[~runs["win"]].copy()
    if not losses.empty:
        losses["character"] = losses["character"].map(pretty)
        fig = px.histogram(
            losses, x="final_floor", nbins=30,
            color="character", barmode="stack",
            color_discrete_map=character_color_map(),
        )
        fig.update_layout(xaxis_title="Floor", yaxis_title="Deaths")
        st.plotly_chart(fig, use_container_width=True)


# --- Main ------------------------------------------------------------------

def main() -> None:
    st.set_page_config(page_title="STS2 Run Stats", layout="wide")
    st.title("Slay the Spire 2 — Run Analysis")

    with st.sidebar:
        st.markdown("### Data source")
        st.code(str(STEAM_HISTORY_PATH), language=None)
        if st.button("🔄 Sync now", use_container_width=True):
            copied, skipped = sync_runs()
            st.success(f"Synced: {copied} new, {skipped} unchanged")
            st.cache_data.clear()
        auto_sync = st.checkbox("Auto-sync on every refresh", value=True)
        if auto_sync:
            sync_runs()

        st.markdown("---")
        st.markdown("### Filters")
        char_options = ["All", *CHARACTERS]
        character = st.selectbox(
            "Character",
            char_options,
            format_func=lambda c: "All" if c == "All" else pretty(c),
        )

        st.markdown("---")
        if st.checkbox("Auto-refresh every 30s", value=False):
            time.sleep(30)
            st.rerun()

    sig = _data_signature(DATA_DIR)
    data = load_data(sig)

    if not data["runs"].empty:
        runs_full = data["runs"]
        ascensions = sorted(runs_full["ascension"].unique().tolist())
        with st.sidebar:
            asc_pick = st.multiselect("Ascension", ascensions, default=ascensions)
        if asc_pick:
            keep_files = set(runs_full[runs_full["ascension"].isin(asc_pick)]["file"])
            data = {
                k: (
                    [r for r in v if r.file in keep_files]
                    if k == "records"
                    else (v[v["file"].isin(keep_files)] if isinstance(v, pd.DataFrame) else v)
                )
                for k, v in data.items()
            }

    data = filter_by_character(data, character)

    tabs = st.tabs(["Overview", "Cards", "Relics", "Events", "Enemies & Deaths"])
    with tabs[0]:
        tab_overview(data)
    with tabs[1]:
        tab_cards(data)
    with tabs[2]:
        tab_relics(data)
    with tabs[3]:
        tab_events(data)
    with tabs[4]:
        tab_enemies(data)


if __name__ == "__main__":
    main()
