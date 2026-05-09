"""Parse Slay the Spire 2 .run save files into structured records.

Single-player runs only. Returns a list of ``RunRecord`` dataclasses, plus
flattened DataFrames for analysis.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import pandas as pd


@dataclass
class CardChoice:
    floor: int
    card_id: str
    was_picked: bool


@dataclass
class EventChoice:
    floor: int
    event_id: str
    choice_key: str  # title.key, e.g. "BYRDONIS_NEST.pages.INITIAL.options.TAKE.title"


@dataclass
class EncounterVisit:
    floor: int
    encounter_id: str
    room_type: str  # monster | elite | boss
    monster_ids: tuple[str, ...]
    damage_taken: int
    turns_taken: int
    is_death_room: bool


@dataclass
class RunRecord:
    file: str
    character: str
    ascension: int
    win: bool
    abandoned: bool
    build_id: str
    seed: str
    start_time: int
    run_time: int
    killed_by_encounter: str
    killed_by_event: str
    final_floor: int
    final_hp: int
    final_max_hp: int
    final_deck: list[str]
    final_relics: list[str]
    card_choices: list[CardChoice] = field(default_factory=list)
    event_choices: list[EventChoice] = field(default_factory=list)
    encounters: list[EncounterVisit] = field(default_factory=list)


def _is_single_player(data: dict[str, Any]) -> bool:
    return len(data.get("players", [])) == 1


def _final_floor(data: dict[str, Any]) -> int:
    history = data.get("map_point_history", [])
    if not history:
        return 0
    floor = 0
    for act in history:
        floor += len(act)
    return floor


def parse_file(path: Path) -> RunRecord | None:
    """Return a RunRecord or None if not a single-player run / parse error."""
    try:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    if not _is_single_player(data):
        return None

    player = data["players"][0]
    character = player.get("character", "UNKNOWN")
    final_deck = [c.get("id", "?") for c in player.get("deck", [])]
    final_relics = [r.get("id", "?") for r in player.get("relics", [])]

    card_choices: list[CardChoice] = []
    event_choices: list[EventChoice] = []
    encounters: list[EncounterVisit] = []
    final_hp = final_max_hp = 0

    floor = 0
    history = data.get("map_point_history", [])
    death_floor = _final_floor(data) if not data.get("win") else -1

    for act in history:
        for mp in act:
            floor += 1
            stats_list = mp.get("player_stats", [])
            stats = stats_list[0] if stats_list else {}
            final_hp = stats.get("current_hp", final_hp)
            final_max_hp = stats.get("max_hp", final_max_hp)

            for cc in stats.get("card_choices", []):
                card = cc.get("card", {})
                card_choices.append(
                    CardChoice(
                        floor=floor,
                        card_id=card.get("id", "?"),
                        was_picked=bool(cc.get("was_picked")),
                    )
                )
            for ec in stats.get("event_choices", []):
                title = ec.get("title", {}) or {}
                key = title.get("key", "")
                event_id = key.split(".", 1)[0] if key else "?"
                event_choices.append(
                    EventChoice(floor=floor, event_id=event_id, choice_key=key)
                )

            for room in mp.get("rooms", []):
                rt = room.get("room_type", "")
                if rt in ("monster", "elite", "boss"):
                    encounters.append(
                        EncounterVisit(
                            floor=floor,
                            encounter_id=room.get("model_id", "?"),
                            room_type=rt,
                            monster_ids=tuple(room.get("monster_ids", [])),
                            damage_taken=int(stats.get("damage_taken", 0)),
                            turns_taken=int(room.get("turns_taken", 0)),
                            is_death_room=(floor == death_floor),
                        )
                    )

    return RunRecord(
        file=path.name,
        character=character,
        ascension=int(data.get("ascension", 0)),
        win=bool(data.get("win")),
        abandoned=bool(data.get("was_abandoned")),
        build_id=data.get("build_id", ""),
        seed=data.get("seed", ""),
        start_time=int(data.get("start_time", 0)),
        run_time=int(data.get("run_time", 0)),
        killed_by_encounter=data.get("killed_by_encounter", "NONE.NONE"),
        killed_by_event=data.get("killed_by_event", "NONE.NONE"),
        final_floor=_final_floor(data),
        final_hp=final_hp,
        final_max_hp=final_max_hp,
        final_deck=final_deck,
        final_relics=final_relics,
        card_choices=card_choices,
        event_choices=event_choices,
        encounters=encounters,
    )


def parse_directory(dir_path: Path) -> list[RunRecord]:
    records: list[RunRecord] = []
    for p in sorted(dir_path.glob("*.run")):
        rec = parse_file(p)
        if rec is not None and not rec.abandoned:
            records.append(rec)
    return records


# ---- DataFrame builders ---------------------------------------------------

def runs_df(records: Iterable[RunRecord]) -> pd.DataFrame:
    rows = []
    for r in records:
        rows.append(
            dict(
                file=r.file,
                character=r.character,
                ascension=r.ascension,
                win=r.win,
                build_id=r.build_id,
                seed=r.seed,
                start_time=pd.to_datetime(r.start_time, unit="s"),
                run_time=r.run_time,
                killed_by_encounter=r.killed_by_encounter,
                killed_by_event=r.killed_by_event,
                final_floor=r.final_floor,
                final_hp=r.final_hp,
                final_max_hp=r.final_max_hp,
            )
        )
    return pd.DataFrame(rows)


def deck_df(records: Iterable[RunRecord]) -> pd.DataFrame:
    """One row per (run, card-in-final-deck). Includes win flag for aggregation."""
    rows = []
    for r in records:
        for card in r.final_deck:
            rows.append(
                dict(file=r.file, character=r.character, card_id=card, win=r.win)
            )
    return pd.DataFrame(rows)


def card_choice_df(records: Iterable[RunRecord]) -> pd.DataFrame:
    rows = []
    for r in records:
        for cc in r.card_choices:
            rows.append(
                dict(
                    file=r.file,
                    character=r.character,
                    floor=cc.floor,
                    card_id=cc.card_id,
                    was_picked=cc.was_picked,
                    win=r.win,
                )
            )
    return pd.DataFrame(rows)


def relic_df(records: Iterable[RunRecord]) -> pd.DataFrame:
    rows = []
    for r in records:
        for relic in r.final_relics:
            rows.append(
                dict(file=r.file, character=r.character, relic_id=relic, win=r.win)
            )
    return pd.DataFrame(rows)


def event_df(records: Iterable[RunRecord]) -> pd.DataFrame:
    rows = []
    for r in records:
        for ec in r.event_choices:
            rows.append(
                dict(
                    file=r.file,
                    character=r.character,
                    event_id=ec.event_id,
                    choice_key=ec.choice_key,
                    win=r.win,
                )
            )
    return pd.DataFrame(rows)


def encounter_df(records: Iterable[RunRecord]) -> pd.DataFrame:
    rows = []
    for r in records:
        for e in r.encounters:
            rows.append(
                dict(
                    file=r.file,
                    character=r.character,
                    floor=e.floor,
                    encounter_id=e.encounter_id,
                    room_type=e.room_type,
                    damage_taken=e.damage_taken,
                    turns_taken=e.turns_taken,
                    is_death_room=e.is_death_room,
                    win=r.win,
                )
            )
    return pd.DataFrame(rows)
