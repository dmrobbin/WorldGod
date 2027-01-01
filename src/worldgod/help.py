"""The Help window: a glossary in the System's voice, the keys, short guides, and a line for what every action does (docs/MENUS_G7.md, M7).

The words live in content/help.yaml and in `help:` on each action in actions.yaml, so they are written where the game is written and checked by
a content test. Reading changes nothing. A text may hold {name} placeholders for numbers the config owns (PLACEHOLDERS), filled when it is read.
"""
from __future__ import annotations

import re
from pathlib import Path

PLACEHOLDERS = ("clears_to_promote", "min_party", "base_party", "max_party", "enhance_cap", "potion_heal", "max_level", "stagger_pct", "fear_pct", "petrify_pct")
_DEFAULT = Path(__file__).resolve().parents[2] / "content" / "help.yaml"
_loaded: dict = {}


def data(content) -> dict:
    """help.yaml as loaded with the content; a world from an older save carries content without it, so the file beside the game is read instead."""
    found = getattr(content, "help", None)
    if found:
        return found
    if "default" not in _loaded:
        import yaml
        _loaded["default"] = yaml.safe_load(_DEFAULT.read_text(encoding="utf-8")) if _DEFAULT.exists() else {}
    return _loaded["default"] or {}


def numbers(content) -> dict:
    c = content.config
    return {"clears_to_promote": c["ranks"]["clears_to_promote"], "min_party": c["guild"]["min_party"], "base_party": c["party"]["base_size"], "max_party": c["party"]["max_size"],
            "enhance_cap": c["gear"]["enhancement"]["max"], "potion_heal": c["combat"]["potion_heal"], "max_level": c["character"]["max_level"],
            "stagger_pct": round(100 * c["combat"].get("stagger_damage", 0.25)), "fear_pct": round(100 * c["combat"].get("fear_damage", 0.15)), "petrify_pct": round(100 * c["combat"].get("petrify_taken", 0.30))}


def fill(content, text: str) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(numbers(content).get(m.group(1), m.group(0))), text or "")


def line(content, action_id: str) -> str:
    """What this action does, in a sentence: its own `help:`, else its group's line from help.yaml. '' when there is none (a content test forbids that
    for anything a player can choose)."""
    action = content.actions.get(action_id) or {}
    group = action.get("group", "other")
    return fill(content, action.get("help") or (data(content).get("groups") or {}).get(group, ""))


FIRST_HOUR = ("welcome", "begin", "midnight", "signed_on", "companion_on_way", "after_first_clear")


def first_hour_line(content, line_id: str) -> str:
    """One of the lines said once to a new player (help.yaml `first_hour`). '' while it is unwritten: nothing is said then."""
    row = next((r for r in data(content).get("first_hour") or [] if r.get("id") == line_id), None)
    return fill(content, (row or {}).get("text", "")).strip()


def intent_line(content, intent: str) -> str:
    return fill(content, (data(content).get("intents") or {}).get(intent, ""))


INTENT_VERBS = {"sleep_at_inn": "Sleep at the inn", "sleep_at_home": "Sleep at home", "log_off": "Stop playing here"}   # the verbs that are not actions


def commands(content) -> list:
    """Every command a player has, wherever they stand: [{id, kind ("action" | "intent"), verb, group, where, help, written}]. The adventure menu's
    own groups only (the realm's levers, crime, research and skill fights are not a player's adventure), then the three intents. `help` is the line
    the Help window shows (the action's own, else its group's, else ''), and `written` says whether it is the action's own."""
    from . import costs
    hidden = set((content.config.get("menu") or {}).get("adventure_hides") or [])
    out = []
    for action_id, action in content.actions.items():
        group = costs.group_of(content, action_id)
        if group in hidden:
            continue
        verb = str(action.get("verb") or action.get("label") or action_id).replace("{target}", "something")
        out.append({"id": action_id, "kind": "action", "verb": verb, "group": group, "where": costs.where_of(content, action_id),
                    "help": line(content, action_id), "written": bool(action.get("help"))})
    for intent, verb in INTENT_VERBS.items():
        text = intent_line(content, intent)
        out.append({"id": intent, "kind": "intent", "verb": verb, "group": "rest", "where": "anywhere", "help": text, "written": bool(text)})
    return out


def view(content, q: str = "", term: str = "") -> dict:
    """{"terms": [{id, label, text, see: [{id, label}]}], "keys", "howto", "term" (one expanded, when asked for), "count", "empty"}. `q` finds a word in a
    term's label or text, a key or what it does, or a guide's title or steps (each list is filtered); `term` is one term's id."""
    d = data(content)
    terms = d.get("terms") or []
    labels = {t["id"]: t["label"] for t in terms}
    rows = [{"id": t["id"], "label": t["label"], "text": fill(content, t["text"]), "see": [{"id": s, "label": labels.get(s, s)} for s in t.get("see") or []]} for t in terms]
    needle = q.strip().lower()
    keys = [k for k in d.get("keys") or [] if not needle or needle in (k["keys"] + " " + k["does"]).lower()]
    howto = [{"id": h["id"], "label": h["label"], "steps": [fill(content, s) for s in h["steps"]]} for h in d.get("howto") or []]
    howto = [h for h in howto if not needle or needle in (h["label"] + " " + " ".join(h["steps"])).lower()]
    every = commands(content)
    out = {"keys": keys, "howto": howto,
           "commands": [c for c in every if not needle or needle in (c["verb"] + " " + c["help"]).lower()]}
    if term:
        found = next((r for r in rows if r["id"] == term), None)
        if found is None:
            raise ValueError(f"there is no help on {term!r}")
        out["term"] = found
    chosen = [r for r in rows if not needle or needle in r["label"].lower() or needle in r["text"].lower()]
    out.update({"terms": chosen, "count": len(chosen), "total": len(rows),
                "empty": "Nothing in the glossary, the keys or the guides matches. Try one word, such as rank or party." if not (chosen or keys or howto or out["commands"]) else "", "commands_total": len(every)})
    return out


def help_problems(c) -> list[str]:
    """Content check: help.yaml is well formed, every `see` leads somewhere, every placeholder is known, every group named is real, and
    every service or pack action says what it does (the craft verbs are covered by the group line)."""
    from .content import MENU_GROUPS
    errors: list[str] = []
    d = c.help
    if d is None:
        return errors  # a folder without help.yaml has no Help window: nothing to check
    unknown = set(d) - {"groups", "intents", "keys", "terms", "howto", "first_hour"}
    if unknown:
        errors.append(f"help.yaml: unknown sections {sorted(unknown)}")
    ids = [t.get("id") for t in d.get("terms") or []]
    if len(ids) != len(set(ids)):
        errors.append("help.yaml: a term id is used twice")
    for t in d.get("terms") or []:
        if not {"id", "label", "text"} <= set(t) or not all(isinstance(t[k], str) and t[k].strip() for k in ("id", "label", "text")):
            errors.append(f"help.yaml: term {t.get('id')!r} needs an id, a label and a text")
            continue
        for s in t.get("see") or []:
            if s not in ids:
                errors.append(f"help.yaml: term {t['id']} points to {s!r}, which is not a term")
    texts = [t.get("text", "") for t in d.get("terms") or []] + list((d.get("groups") or {}).values()) + list((d.get("intents") or {}).values()) \
        + [a.get("help", "") for a in c.actions.values()] + [s for h in d.get("howto") or [] for s in h.get("steps", [])] \
        + [r.get("text", "") for r in d.get("first_hour") or []]
    for text in texts:
        for name in re.findall(r"\{(\w+)\}", text or ""):
            if name not in PLACEHOLDERS:
                errors.append(f"help text uses {{{name}}}, which is not one of {', '.join(PLACEHOLDERS)}: {text[:60]!r}")
    said = [r.get("id") for r in d.get("first_hour") or []]
    if d.get("first_hour") is not None and sorted(said, key=str) != sorted(FIRST_HOUR):
        errors.append(f"help.yaml: first_hour must hold exactly the lines {', '.join(FIRST_HOUR)} (it holds {said})")
    for r in d.get("first_hour") or []:
        if not isinstance(r.get("text", ""), str) or not str(r.get("where", "")).strip():
            errors.append(f"help.yaml: first_hour line {r.get('id')!r} needs a `where` and a text (the text may be empty until written)")
    for group in d.get("groups") or {}:
        if group not in MENU_GROUPS:
            errors.append(f"help.yaml: groups names {group!r}, which is not an action group")
    for intent in ("sleep_at_inn", "sleep_at_home", "log_off"):
        if not (d.get("intents") or {}).get(intent):
            errors.append(f"help.yaml: intents needs a line for {intent}")
    for aid, a in c.actions.items():
        if "help" in a and not (isinstance(a["help"], str) and a["help"].strip()):
            errors.append(f"action {aid}: help must be a sentence")
        if a.get("group") in ("service", "pack") and not a.get("help"):
            errors.append(f"action {aid}: a {a['group']} action needs a `help:` line saying what it does")
    return errors
