"""Export the content as the JSON the skill and spell editor reads (skills.json next to the editor page).

The editor only proposes changes; they are implemented afterwards. This file is a read-only snapshot of content/ as it
is now. Run it again after the content changes (run.cmd export), then publish the new file to the editor.

Every entry carries every field its content entry has, so a new field in the YAML shows up here without a code change.
On top of those, each entry gets the fields the editor needs, with defaults where the content leaves them out:

  classes   tier, caste, family, prerequisites, description, spell_lines, label (from the id if the content has none),
            and skills: every skill the class can learn (its own, plus the core skills of its families), in learning
            order. A skill row also carries shared (a family core skill), role (core or specialty), section (the
            class that owns it), and the upgrade, choice and requirement fields.
  monsters  monster families, each with its lines; each line has its stages, each stage its skills.
  spells    every spell, with its line, tier, kind, type, stat, scale, target, mp and effects.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .content import Content, load_content

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "reports" / "designer" / "skills.json"

SKILL_DEFAULTS = {
    "label": None, "level": 1, "kind": "", "mp": 0, "ability": "", "action": "", "gear": "", "family": "",
    "choice": "", "upgrade_of": "", "spell_picks": 0, "focus_picks": 0, "requires": {}, "requires_skills": [],
    "effect": {}, "description": "", "core_passive": False,
}
CLASS_DEFAULTS = {
    "label": None, "tier": "basic", "caste": "", "family": "", "prerequisites": {}, "description": "", "spell_lines": [],
}
SPELL_DEFAULTS = {
    "label": None, "line": "", "tier": "", "kind": "", "type": "", "stat": "", "scale": 0, "target": "", "mp": 0,
    "effects": {}, "description": "",
}
STAGE_DEFAULTS = {"label": None, "rating": "", "essence": 0, "cost": 0, "requires": {}, "skills": []}
LINE_DEFAULTS = {"label": None, "family": "", "description": "", "stages": []}
MONSTER_SKILL_DEFAULTS = {"label": None, "kind": "", "mp": 0, "ability": "", "action": "", "gear": "", "effect": {},
                          "description": ""}


def _with_defaults(key: str, raw: dict, defaults: dict) -> dict:
    """Every field of the content entry, with the editor's defaults filled in for any the entry leaves out."""
    row = dict(raw)
    for field, value in defaults.items():
        if row.get(field) is None:
            row[field] = value if field != "label" else key.replace("_", " ").title()
    row["id"] = key
    return row


def _skill_row(sid: str, spec: dict, listed_under: str, shared: bool) -> dict:
    row = _with_defaults(sid, spec, SKILL_DEFAULTS)
    row["shared"] = shared
    row["role"] = spec.get("role") or ("core" if not spec.get("class") else "specialty")
    row["section"] = spec.get("class") or listed_under
    return row


def _classes(content: Content) -> list[dict]:
    out = []
    for cid, c in content.classes.items():
        row = _with_defaults(cid, c, CLASS_DEFAULTS)
        families = set(c.get("families", []) or ([c["family"]] if c.get("family") else []))
        skills = []
        for sid, s in content.skills.items():
            if s.get("class") == cid:
                skills.append(_skill_row(sid, s, cid, shared=False))
            elif s.get("family") and s["family"] in families and not s.get("class"):
                skills.append(_skill_row(sid, s, cid, shared=True))  # core skills, shared across the family
        skills.sort(key=lambda r: (r["level"] or 0, r["id"]))
        row["skills"] = skills
        out.append(row)
    return out


def _stage(line_id: str, stage: dict) -> dict:
    row = _with_defaults(stage.get("id", ""), stage, STAGE_DEFAULTS)
    row["skills"] = [_with_defaults(k.get("id", ""), k, MONSTER_SKILL_DEFAULTS) for k in stage.get("skills", []) or []]
    row["line"] = line_id
    return row


def _monsters(content: Content) -> list[dict]:
    families: dict[str, dict] = {}
    for lid, line in content.monsters.items():
        fam = line.get("family") or "other"
        family = families.setdefault(fam, {"id": fam, "label": fam.replace("_", " ").title(), "lines": []})
        row = _with_defaults(lid, line, LINE_DEFAULTS)
        row["stages"] = [_stage(lid, st) for st in line.get("stages", []) or []]
        family["lines"].append(row)
    return sorted(families.values(), key=lambda f: f["id"])


def _spells(content: Content) -> list[dict]:
    return [_with_defaults(spid, sp, SPELL_DEFAULTS) for spid, sp in content.spells.items()]


def export(content: Content) -> dict:
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "classes": _classes(content),
        "monsters": _monsters(content),
        "spells": _spells(content),
    }


def write(content_dir: Path, out_path: Path = DEFAULT_OUT) -> Path:
    content = load_content(content_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(export(content), ensure_ascii=False, indent=1), encoding="utf-8")
    return out_path


def main() -> None:
    from .interpreter import require_pypy
    require_pypy()
    path = write(ROOT / "content")
    print(f"Wrote {path}")
    print("Publish this file to the skill and spell editor as skills.json.")


if __name__ == "__main__":
    main()
