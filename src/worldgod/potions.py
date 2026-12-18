"""Buying a healing potion from a healer (docs/TOWN_AND_TIME.md: a counter transaction, T3a).

A player's character buys one potion at a time at an infirmary, from a healer who stands there. The price is a fixed figure of the designer's
(config `combat.potion_price`), shown on the button. The coin goes from the buyer to the healer: nothing is minted or burned.

Stock. A healer sells from the potions they carry (the ones they brewed, `brew_healing_potion`). A healer with none in hand makes one to order
from the herbs the region holds (the recipe's own inputs, taken from the region's stock as a brew would take them), so a shop is never silently
empty while the land has herbs. With no herbs left the infirmary still has a potion for a player (its own store), so a player is never
stranded without one; the region's herbs are only taken when the region has them. Nothing here draws a random
number, and the CPU never buys (the action is a player's: agents.available_actions), so a world with no player never touches any of it.
"""
from __future__ import annotations

from .money import coins, person_account, transfer
from .rules import coin_of

RECIPE = "brew_healing_potion"


def _cfg(content) -> dict:
    return content.config["combat"]


def sellers(content) -> list:
    """The classes that sell potions (the classes of the infirmary's staff: places.py checks the two lists match)."""
    return list(_cfg(content).get("potion_sellers") or [])


def can_sell(content, person) -> bool:
    return person.cls in sellers(content)


def price(content) -> float:
    return float(_cfg(content)["potion_price"])


def stock(content, healer) -> int:
    return int(healer.inventory.get(_cfg(content)["potion_item"], 0))


def _herbs_needed(content) -> dict:
    """What making one potion to order takes from the region: the recipe's inputs."""
    action = content.actions.get(RECIPE) or {}
    return dict((action.get("effects") or {}).get("region_consume") or {})


def _can_brew(world, content, healer) -> bool:
    inputs = _herbs_needed(content)
    region = world.regions.get(healer.region)
    return bool(inputs) and region is not None and all(region.stock.get(item, 0.0) >= qty for item, qty in inputs.items())


def available(world, content, healer) -> bool:
    """Whether this healer can hand over a potion now. Always: one in hand, herbs to make one, or the infirmary's own store."""
    return True


def refusal(world, content, buyer, healer) -> str:
    """Why this purchase cannot be made ("" if it can)."""
    if healer is None or not can_sell(content, healer):
        return "not a healer who sells potions"
    if coin_of(world, buyer) + 1e-9 < price(content):
        return "cannot afford it"
    return ""


def buy(world, content, buyer, healer) -> str:
    """Make the sale: the potion from the healer's hands (made to order if they had none) to the buyer's, the coin the other way. Returns what the
    log says, ", for 8 coin"."""
    item = _cfg(content)["potion_item"]
    if stock(content, healer) < 1:  # made to order: from the region's herbs if it has them, else from the infirmary's store
        if _can_brew(world, content, healer):
            region = world.regions[healer.region]
            for name, qty in _herbs_needed(content).items():
                region.stock[name] = region.stock.get(name, 0.0) - qty
        healer.inventory[item] = healer.inventory.get(item, 0) + 1
    healer.inventory[item] -= 1
    buyer.inventory[item] = buyer.inventory.get(item, 0) + 1
    paid = transfer(world, person_account(world, buyer), person_account(world, healer), price(content), f"{buyer.name} buys a healing potion from {healer.name}")
    return f", for {coins(paid)} coin"
