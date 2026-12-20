"""Spell books and scrolls (docs/EQUIPMENT_G11.md, 3.7).

Both are carried in the pack like a traveller's map (`person.inventory`), one pack key for every spell: `book_<spell>` and `scroll_<spell>`.

  A book    teaches its spell to whoever reads it, whatever their class (the class's lists limit only the picks its own Spell book skill grants). It is
            used up. Reading does not need the Spell book skill; casting does (spells.castable).
  A scroll  is cast once in a fight, from the Items group, at no mana. It needs neither the skill nor the knowledge and teaches nothing. It is used up.

The price of each follows the spell's tier (config spells.book_price, scroll_price). A dungeon holds some in chests of their own (chests.py, loot.py), and the
market board buys them (counter.py).
"""
from __future__ import annotations

BOOK, SCROLL = "book_", "scroll_"


def book_id(spell_id: str) -> str:
    return BOOK + spell_id


def scroll_id(spell_id: str) -> str:
    return SCROLL + spell_id


def parse(content, item_id: str) -> tuple[str, str] | None:
    """("book" or "scroll", the spell's id) for a pack key that is one, else None."""
    for prefix, kind in ((BOOK, "book"), (SCROLL, "scroll")):
        if item_id.startswith(prefix) and item_id[len(prefix):] in content.spells:
            return kind, item_id[len(prefix):]
    return None


def label(content, item_id: str) -> str | None:
    found = parse(content, item_id)
    if found is None:
        return None
    kind, spell = found
    return f"{'Book' if kind == 'book' else 'Scroll'} of {content.spells[spell]['label']}"


def price(content, item_id: str) -> float:
    kind, spell = parse(content, item_id)
    table = content.config["spells"]["book_price" if kind == "book" else "scroll_price"]
    return float(table[content.spells[spell]["tier"]])


def sale_price(content, item_id: str) -> float:
    """What the market board pays for one."""
    return price(content, item_id) * float(content.config["spells"]["sell_share"])


def carried(content, person, kind: str | None = None) -> list[str]:
    """The pack keys of the books (and scrolls, if `kind` is None) the person carries, sorted."""
    pack = person.inventory or {}
    out = []
    for item_id, qty in pack.items():
        found = parse(content, item_id)
        if found is not None and qty >= 1 and (kind is None or found[0] == kind):
            out.append(item_id)
    return sorted(out)


def scrolls_of(content, person) -> dict[str, int]:
    """The scrolls carried, as {spell id: how many}."""
    return {parse(content, i)[1]: int(person.inventory[i]) for i in carried(content, person, "scroll")}


def read_refusal(content, reader, item_id: str) -> str:
    found = parse(content, item_id)
    if found is None or (reader.inventory or {}).get(item_id, 0) < 1:
        return "you do not carry that"
    kind, spell = found
    if kind == "scroll":
        return "a scroll is cast in a fight, not read"
    if spell in reader.known_spells:
        return f"you already know {content.spells[spell]['label']}"
    return ""


def read(content, reader, item_id: str) -> str:
    """Use a book up and learn its spell. Returns the line for the log."""
    kind, spell = parse(content, item_id)
    reader.inventory[item_id] -= 1
    if reader.inventory[item_id] <= 0:
        del reader.inventory[item_id]
    reader.known_spells.append(spell)
    return f"it teaches {content.spells[spell]['label']}"


def give(person, item_id: str, count: int = 1) -> None:
    person.inventory[item_id] = person.inventory.get(item_id, 0) + count


def spend(content, person, used: dict[str, int]) -> None:
    """Use up the scrolls a fight read: `used` is {spell id: how many}."""
    for spell, n in (used or {}).items():
        item_id = scroll_id(spell)
        left = (person.inventory or {}).get(item_id, 0) - n
        if left > 0:
            person.inventory[item_id] = left
        else:
            (person.inventory or {}).pop(item_id, None)
