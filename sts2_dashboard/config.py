"""Project paths and constants."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

DEFAULT_STEAM_HISTORY = (
    "/mnt/c/Program Files (x86)/Steam/userdata/398954173/2868840"
    "/remote/profile1/saves/history"
)
STEAM_HISTORY_PATH = Path(os.environ.get("STS2_STEAM_HISTORY", DEFAULT_STEAM_HISTORY))

CHARACTERS = [
    "CHARACTER.IRONCLAD",
    "CHARACTER.SILENT",
    "CHARACTER.DEFECT",
    "CHARACTER.REGENT",
    "CHARACTER.NECROBINDER",
]

STARTER_CARDS = frozenset({
    "CARD.STRIKE_IRONCLAD", "CARD.DEFEND_IRONCLAD",
    "CARD.STRIKE_SILENT", "CARD.DEFEND_SILENT",
    "CARD.STRIKE_DEFECT", "CARD.DEFEND_DEFECT",
    "CARD.STRIKE_REGENT", "CARD.DEFEND_REGENT",
    "CARD.STRIKE_NECROBINDER", "CARD.DEFEND_NECROBINDER",
})

CHARACTER_COLORS = {
    "CHARACTER.IRONCLAD": "#d62728",     # red
    "CHARACTER.SILENT": "#2ca02c",       # green
    "CHARACTER.REGENT": "#ff7f0e",       # orange
    "CHARACTER.NECROBINDER": "#9467bd",  # purple
    "CHARACTER.DEFECT": "#1f77b4",       # blue
}


def character_color_map() -> dict[str, str]:
    """Color map keyed by the *prettified* character name (chart-friendly)."""
    return {pretty(k): v for k, v in CHARACTER_COLORS.items()}


def pretty(token: str) -> str:
    """Turn 'CARD.SETUP_STRIKE' / 'ENCOUNTER.QUEEN_BOSS' into 'Setup Strike' / 'Queen Boss'."""
    if not token:
        return ""
    body = token.split(".", 1)[1] if "." in token else token
    return body.replace("_", " ").title()
