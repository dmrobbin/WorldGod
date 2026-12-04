"""A chronicle of one age: the most important events told as a short story.

Every sentence is built from something that really happened in the run, so the story can be
trusted as a summary. Phrasing varies, but it is seeded, so the same run always reads the same.
This is a designer tool. It is not part of the live game.
"""
from __future__ import annotations

import random

# How much each kind of event matters to the story. Bigger means more likely to be told.
WEIGHTS = {
    "turn": 8, "goddess": 9, "diplomacy": 3, "balance": 4, "commission": 4,
    "crime": 3, "echo": 3, "order": 1, "action": 1, "failed": 0, "invariant": 0,
}
HUNTS = {"holy_hunt", "inquisition"}

PREFIX = {
    "diplomacy": ["Behind closed doors, ", "Envoys rode out, and "],
    "goddess": ["From beyond the veil, ", "The goddesses stirred, and "],
    "crime": ["Under cover of night, ", "Thieves did not sleep: "],
    "turn": ["Then came the worst of it: ", "A dark change took hold: "],
    "balance": ["The scales trembled. ", "The balance of the realm shifted. "],
    "commission": ["A promise was tested: ", ""],
    "echo": ["Rumour grew: ", ""],
    "order": ["", "Meanwhile, "],
    "action": ["", "Meanwhile, ", "Elsewhere, "],
}
CHAPTER_TITLES = [
    "The Gathering Storm", "Iron and Ash", "Whispers in the Dark", "Blood on the Marrow",
    "The Scales Tip", "Thorns and Gold", "The Long Night", "A Crown Uncertain",
]


def _score(event) -> float:
    score = WEIGHTS.get(event.kind, 1)
    if "changed hands" in event.text:
        score += 10
    if "turned" in event.text:
        score += 4
    if event.action in HUNTS:
        score += 3
    return score


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


MOODS = {
    "order": ["Order held the upper hand.", "The law stood firm across the land.", "Banners of order flew high."],
    "chaos": ["Chaos crept over the land.", "The old rules were breaking.", "Lawlessness walked the roads."],
    "even": ["The realm wavered between law and ruin.", "Neither law nor ruin had the upper hand.",
             "The scales hung level, and everyone watched them."],
}


def _mood(order: float, rng: random.Random) -> str:
    key = "order" if order >= 20 else "chaos" if order <= -20 else "even"
    return rng.choice(MOODS[key])


def _desire(faction) -> str:
    if faction.desired_score >= 80:
        return "wanted order above all else"
    if faction.desired_score >= 10:
        return "wanted order to hold"
    if faction.desired_score > -10:
        return "wanted the scales to rest"
    if faction.desired_score > -46:
        return "wanted chaos to grow"
    return "wanted chaos to reign"


def chronicle(world, content, chapter_cycles: int | None = None) -> list[dict]:
    """Return a list of sections: {"title": ..., "paragraphs": [...]}. Empty if nothing happened."""
    length = chapter_cycles or content.config.get("report", {}).get("chapter_cycles", 10)
    if world.cycle == 0:
        return []
    sections: list[dict] = []

    names = [f.name for f in world.factions.values()]
    prologue = [f"In the age of {world.seed}, the realm was shared among {len(names)} powers."]
    for faction in world.factions.values():
        prologue.append(f"{faction.name} {_desire(faction)}.")  # names already carry their own "The"
    if world.goddesses:
        words = {1: "One goddess", 2: "Two goddesses", 3: "Three goddesses"}.get(len(world.goddesses), "Several goddesses")
        prologue.append(f"{words} watched from beyond the veil, and each had a side.")
    sections.append({"title": "Prologue", "paragraphs": [" ".join(prologue)]})

    chapters = (world.cycle + length - 1) // length
    for index in range(chapters):
        start, end = index * length + 1, min((index + 1) * length, world.cycle)
        rng = random.Random(f"{world.seed}:chronicle:{index}")
        snap = world.snapshots[end - 1] if end - 1 < len(world.snapshots) else None
        in_range = [e for e in world.events if start <= e.cycle <= end and e.kind != "invariant"]
        seen: set[str] = set()
        unique = []
        for event in sorted(in_range, key=_score, reverse=True):
            if event.text not in seen:  # the same declined offer shouldn't be told twice
                seen.add(event.text)
                unique.append(event)
        chosen = sorted(unique[:4], key=lambda e: (e.cycle, e.text))

        paragraph_parts = [_mood(snap.score, rng) if snap else ""]
        if not chosen:
            paragraph_parts.append("The factions tended their own affairs, and the realm held its breath.")
        for event in chosen:
            lead = rng.choice(PREFIX.get(event.kind, [""]))
            paragraph_parts.append(lead + _sentence(event.text))
        if snap:
            leader = max(world.factions.values(), key=lambda f: snap.faction_power.get(f.id, 0))
            paragraph_parts.append(f"By the close of this stretch, {leader.name} held the most power.")
        title = f"Chapter {index + 1}: {rng.choice(CHAPTER_TITLES)}"
        sections.append({"title": f"{title} (cycles {start} to {end})", "paragraphs": [" ".join(paragraph_parts)]})

    if not world.snapshots:  # snapshots are taken on the slow tick, so a short age may have none yet
        sections.append({"title": "Epilogue", "paragraphs": ["The age has not yet reached its first slow tick."]})
        return sections
    final = world.snapshots[-1]
    ranked = sorted(world.factions.values(), key=lambda f: final.faction_power.get(f.id, 0), reverse=True)
    epilogue = [
        f"When the age ended, {ranked[0].name} stood tallest, with {final.faction_power[ranked[0].id]:.0f} power.",
        f"{ranked[1].name} followed with {final.faction_power[ranked[1].id]:.0f}.",
        f"The order and chaos score stood at {final.score:+.0f}, where -100 is full chaos and +100 is full order.",
    ]
    for goddess in world.goddesses.values():
        epilogue.append(f"{goddess.name} kept {goddess.power:.0f} power in reserve.")
    sections.append({"title": "Epilogue", "paragraphs": [" ".join(epilogue)]})
    return sections


def chronicle_markdown(world, content) -> str:
    """The chronicle as plain Markdown, for reading outside the report."""
    if world.cycle == 0:
        return f"# The {world.seed} Age\n\nNothing has happened yet.\n"
    lines = [f"# The Chronicle of the {world.seed} Age", ""]
    for section in chronicle(world, content):
        lines += [f"## {section['title']}", ""]
        lines += section["paragraphs"]
        lines.append("")
    return "\n".join(lines)
