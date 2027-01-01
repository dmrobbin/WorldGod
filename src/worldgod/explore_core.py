"""What Explore is made of, apart from who explores: the monster's Explore in the Depths (explore.py) and the adventurer's in the Proving Halls (halls_explore.py) both build their
results from these. A card is what a result with a choice is kept as; a done card is what a result with no choice tells; an effect is what a result leaves on the explorer for the next
fight (a status, or some extra damage). Nothing here knows who the explorer is: the callers pass the words (`texts`) and where the effects are kept (`state`, a mapping)."""
from __future__ import annotations


def say(variants, rng) -> str:
    """One line: a list is variants (one is drawn), anything else is the line."""
    return str(rng.choice(variants)) if isinstance(variants, list) and variants else str(variants or "")


def a_word(word: str) -> str:
    """The word with its article: "a chicken", "an ant"."""
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def status_text(s: dict) -> str:
    return {"bleed": "bleeding", "burn": "burning", "poison": "poisoned", "slow": "slowed", "weaken": "weakened", "vulnerable": "exposed", "stagger": "staggered", "petrify": "petrified", "asleep": "asleep", "fear": "afraid", "haste": "quickened",
            "shield": "shielded", "regenerate": "mending"}.get(s["status"], s["status"])


def put_status(c, s: dict) -> None:
    """A status lands on a fighter at the start: `amount`, or for damage over time and a shield a `share` of its best hit points."""
    from .combat import _apply_status
    amount = float(s["amount"]) if "amount" in s else float(s.get("share", 0.0)) * c.max_hp
    _apply_status(c, {"stun": "asleep"}.get(s["status"], s["status"]), int(s.get("turns", 3)), amount)   # (a den saved before the control rework holds "stun": its sleepers)


def weighted(table: dict, rng) -> str:
    """One key of a table of weights, drawn in sorted order (so the same stream gives the same result)."""
    ids = sorted(table)
    return rng.choices(ids, [table[i] for i in ids])[0]


def choice(texts: dict, cid: str, **fill) -> dict:
    """One choice of a card: its id, its label and its hint, from `texts[cid]`."""
    spec = texts.get(cid) or {}
    return {"id": cid, "label": str(spec.get("label", cid)).format(**fill), "hint": str(spec.get("hint", "")).format(**fill)}


def card(texts: dict, rng, rid: str, began: int, choices: list, data: dict, **fill) -> dict:
    """A result that waits on a choice: what was found (`texts` is that result's own words: title, intro), the choices and what the choices need (`data`)."""
    return {"id": rid, "title": str(texts.get("title", rid)), "text": say(texts.get("intro"), rng).format(**fill), "choices": choices, "data": data, "beat": began}


def done(title: str, text: str, beat: int, xp: float = 0.0, biomass: float = 0.0, lines: list | None = None, foe: str = "", **extra) -> dict:
    """The short card of a result that needed no fight (or that ends in one): shown with Go on."""
    return {"foe": foe, "line_label": "", "rank": "", "level": 0, "outcome": "done", "title": title, "text": text, "lines": list(lines or []), "xp": round(xp, 2), "biomass": round(biomass, 2),
            "beat": beat, "told": False, **extra}


# --- carried effects ----------------------------------------------------------------------------------------------------------------------------

def add_effect(state: dict, eff: dict) -> None:
    state.setdefault("effects", []).append(eff)


def take_effects(state: dict | None, whens) -> list:
    """The effects waiting for a fight of this kind, removed from `state`: `whens` is the kinds the fight is ("fight", and "warden" for a warden's hall)."""
    if not state or not state.get("effects"):
        return []
    kept, taken = [], []
    for e in state["effects"]:
        (taken if e.get("when", "fight") in whens else kept).append(e)
    state["effects"] = kept
    return taken


def apply_effect(c, eff: dict) -> None:
    """A carried effect lands on a fighter: some extra damage, and/or a status."""
    if eff.get("damage"):
        c.attack *= 1 + float(eff["damage"])
        c.might *= 1 + float(eff["damage"])
    if eff.get("status"):
        put_status(c, eff)
