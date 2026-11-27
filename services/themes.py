"""Theme registry and deterministic keyword matching."""

import json
import re
from pathlib import Path

THEMES_DIR = Path(__file__).resolve().parent.parent / "themes"
REQUIRED = {"id", "name", "keywords", "templates", "brochure_tokens", "certificate_tokens"}


def load_registry() -> dict[str, dict]:
    registry = {}
    for path in sorted(THEMES_DIR.glob("*/theme.json")):
        if path.parent.name == "_base":
            continue
        theme = json.loads(path.read_text(encoding="utf-8"))
        missing = REQUIRED - theme.keys()
        if missing:
            raise ValueError(f"{path}: missing {', '.join(sorted(missing))}")
        registry[theme["id"]] = theme
    return registry


def _normalize(value):
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", str(value or "").lower()).split())


def score_theme(theme, title, etype, desc) -> tuple[int, list[str]]:
    fields = ((_normalize(title), 3), (_normalize(etype), 1), (_normalize(desc), 1))
    total, hits = 0, []
    for keyword in theme["keywords"]:
        kw = _normalize(keyword)
        if not kw:
            continue
        count = 0
        for field, weight in fields:
            if " " in kw:
                count += (" " + field + " ").count(" " + kw + " ") * weight
            else:
                count += len(re.findall(r"\b" + re.escape(kw) + r"\b", field)) * weight
        if count:
            hits.append(keyword)
            total += count
    return total, hits


def match_theme(title, etype, desc, registry) -> tuple[dict, int, list[str]]:
    ranked = []
    for theme in registry.values():
        score, hits = score_theme(theme, title, etype, desc)
        ranked.append((theme, score, hits))
    ranked.sort(key=lambda item: (-item[1], -item[0].get("priority", 0), item[0]["id"]))
    if not ranked or ranked[0][1] == 0:
        return registry["academic"], 0, []
    theme, score, hits = ranked[0]
    if theme["id"] == "academic":
        return theme, 0, []
    return theme, score, hits
