from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from json import JSONDecodeError
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class DatasetLayout:
    dataset_root: Path
    data_root: Path
    competitions_file: Path
    matches_dir: Path
    events_dir: Path
    lineups_dir: Path
    three_sixty_dir: Path | None

    def summary(self) -> dict[str, int | str | bool]:
        return {
            "dataset_root": str(self.dataset_root),
            "competitions_rows": len(load_json(self.competitions_file)),
            "match_files": sum(1 for _ in self.matches_dir.glob("*/*.json")),
            "event_files": sum(1 for _ in self.events_dir.glob("*.json")),
            "lineup_files": sum(1 for _ in self.lineups_dir.glob("*.json")),
            "three_sixty_files": sum(1 for _ in self.three_sixty_dir.glob("*.json"))
            if self.three_sixty_dir
            else 0,
            "has_three_sixty": self.three_sixty_dir is not None,
        }


def load_json(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8", errors="replace") as file_handle:
        raw_text = file_handle.read()
    try:
        data = json.loads(raw_text)
    except JSONDecodeError:
        cleaned_text = raw_text.replace("\x00", "")
        data, recovered = _load_json_array_prefix(cleaned_text)
        if not recovered:
            raise
        logger.warning(
            "Recovered partial JSON array from %s; imported %s records before malformed tail.",
            path,
            len(data),
        )
    if not isinstance(data, list):
        raise ValueError(f"Expected list JSON payload in {path}")
    return data


def _load_json_array_prefix(raw_text: str) -> tuple[list[dict], bool]:
    decoder = json.JSONDecoder()
    cursor = 0
    length = len(raw_text)

    while cursor < length and raw_text[cursor].isspace():
        cursor += 1
    if cursor >= length or raw_text[cursor] != "[":
        return [], False
    cursor += 1

    items: list[dict] = []
    while True:
        while cursor < length and raw_text[cursor].isspace():
            cursor += 1
        if cursor >= length:
            break
        if raw_text[cursor] == "]":
            return items, True
        try:
            item, cursor = decoder.raw_decode(raw_text, cursor)
        except JSONDecodeError:
            break
        if not isinstance(item, dict):
            break
        items.append(item)
        while cursor < length and raw_text[cursor].isspace():
            cursor += 1
        if cursor < length and raw_text[cursor] == ",":
            cursor += 1
            continue
        if cursor < length and raw_text[cursor] == "]":
            return items, True
        break

    return items, bool(items)


def discover_dataset_layout(search_root: Path, preferred_root: Path | None = None) -> DatasetLayout:
    candidates: list[Path] = []
    if preferred_root:
        candidates.append(preferred_root)
    candidates.extend(path.parent.parent for path in search_root.rglob("competitions.json"))

    checked: set[Path] = set()
    for candidate in candidates:
        candidate = candidate.resolve()
        if candidate in checked:
            continue
        checked.add(candidate)

        data_root = candidate / "data"
        competitions_file = data_root / "competitions.json"
        matches_dir = data_root / "matches"
        events_dir = data_root / "events"
        lineups_dir = data_root / "lineups"
        three_sixty_dir = data_root / "three-sixty"

        if not competitions_file.exists():
            continue
        if not matches_dir.exists() or not events_dir.exists() or not lineups_dir.exists():
            continue

        return DatasetLayout(
            dataset_root=candidate,
            data_root=data_root,
            competitions_file=competitions_file,
            matches_dir=matches_dir,
            events_dir=events_dir,
            lineups_dir=lineups_dir,
            three_sixty_dir=three_sixty_dir if three_sixty_dir.exists() else None,
        )

    raise FileNotFoundError(
        "StatsBomb dataset root not found. Expected competitions.json under a data/ directory."
    )
