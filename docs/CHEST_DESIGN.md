# Treasure chests in dungeons

Status: decided with Daryl; content settings in config.yaml; engine part with Yanagi.

## Decisions

1. **Power is worth more on treasure.** The dungeon god's power is worth 4 times as much coin when it pays out treasure. That is `dungeons.power_per_coin` = 0.25 (one power point pays four coin). Other uses of power are unchanged.
2. **Coin ledger.** Extra coin comes out of the god's power at that rate. Nothing else creates coin.
3. **Chests as items.** Chests fill the existing rooms. A room can hold a chest alongside its normal contents (a monster, a trap, a camp). A chest in a monster room is opened after the monster is beaten.
4. **How many, and what (the even draw, T41).** Chests are rolled first, using the extra gold the dungeon can afford, one chest for each room that can hold one (not the start room) while the budget lasts. Each ordinary chest draws its **type** evenly (config `dungeons.chests.types`, all weight 1) from the types that can still fill it: weapon, armour, focus, trinket, gold or supplies. A gear chest draws its **category** evenly from the categories of that type the dungeon's rank can make (`chests.gear_pool`: `halls.prize_pool` for the rank's tier and the tier below, so F has F only; a material worked into a type that fits a slot), then a **material** evenly from those that make it, so a type with many materials does not win more often. The grade is the rank's letter. The **enhancement** is drawn evenly from 0 to the rank's cap (config `enhancement_cap`: F 2, E 3, D 4, C 5, B 6, A 7); a piece that does not fit what is left has its enhancement lowered, then is drawn again. A gold chest is a random share of what is left for the rooms still to fill (0.5 to 1.5 times what is left over the rooms still to fill, at least 1 coin). The last room is gold if no other chest was, and what is left once the rooms are filled goes into a gold chest, so a dungeon pays out about its budget and the god is charged the same. This replaced a greedy roll that gave every chest the most valuable piece the budget allowed (a +8 or +9 piece of the top material, nearly every time). Spell chests stay on a stream of their own.
5. **Rarity.** An item's rarity is any rarity the god can afford; no level gate. Gear tiers follow the rank and the tier below; enhancement follows the cap in decision 4. A rank's gear may be made of what a hunt leaves (config `allow_drops`), because the Halls' prize pool counts it and a rank such as B has no other gear.
6. **Epic chests.** The rarest chest is an epic chest. A dungeon has at most one, rolled once for the dungeon (never one per room) at the rank's chance: F 1%, E 5%, D 8%, C 12%, B 16%, A 20%. Its type is drawn evenly (weapon, armour, focus, trinket) and its category evenly from every category of that type with a slot that a non-drop, non-relic material can make. The material is the best one that makes it (highest tier), the grade is A, and the enhancement is the highest of 9 down to the rank's cap plus 1 that fits what the budget has left; if none fits, the dungeon has no epic. So epics are varied pieces, not one top piece.
7. **Epic gold.** An epic chest is filled with gold worth the same as the item, 10% of the time, instead of the item.
8. **Party outcomes.**
   - Cleared: loot is paid as normal.
   - Wiped: the chests return to the rooms they came from, and the dungeon keeps them.
   - Retreated: the party keeps what it has looted.
9. **Unclosed dungeons.** If a dungeon is still open when chests are due, the god is taxed for the extra gold needed to fill them.
10. **Debt.** If the god cannot pay the tax, it goes into debt. While in debt it cannot make new dungeons until it has built up enough power to clear the debt. Farming a dungeon for gold is therefore possible, at the cost of slowing dungeon generation. This is intended.
11. **Selling.** Chest items (materials, gear, enhanced and enchanted gear) become sellable. Each has a market price.

## Supplies (T41)

18. **Supplies are a chest type.** A supplies chest holds a count of one pack item: healing potions (1 to config `potion_max`, 3, each at the potion price), a camp kit (the guild's price) or a brood essence of the rank's grade (`gear.essence_price`; at F it costs 50, so it only fits a larger budget). The item is drawn evenly from those that fit what is left, then the count evenly from those that fit. Its value is the count times the unit price, so it is paid from the budget like a piece of gear.
19. **Sharing supplies.** Supplies are rolled for like an item (Need, Greed, Pass, a d100, any Need beats any Greed). A computer member Greeds them, except that a party of computer members only Needs healing potions. The winner gets the count in their pack, as buying it would. No coin moves: the dungeon's treasury keeps the value, as it does for an item. If everyone passes, the chest goes back to its room.
20. **The pop-up names them plainly:** "3 Healing potions", "Camp kit", "Brood essence (F)".

## Engine (Yanagi)

- Chest rooms are not a new room kind: chests are attached to existing rooms.
- Rolling and placing chests from the extra gold budget (decision 4).
- Paying out gold from an epic chest (decision 7), and the 4x power rate (decision 1) on treasure.
- Chests returning to their rooms on wipe, and keeping loot on retreat (decision 8).
- The god's tax and debt (decisions 9 and 10), including blocking dungeon creation while in debt.
- Selling gear and enchanted gear through the market (decision 11).

## Content (Miyabi)

- config.yaml `dungeons.chests`: the epic chances by rank and the epic gold chance.
- Prices for gear and enchanted gear, derived from the existing gear values and enhancement and enchantment costs.

## Sharing a chest (P7, loot.py)

12. **Gold** is split in whole coins among the members standing when the chest opens. What does not divide (the remainder, and any fraction of a coin) goes to the opener: the party's player if it has one, else its first member standing.
13. **Items are rolled for**, Need, Greed or Pass. Everyone who does not pass rolls a d100; any Need beats any Greed; the highest roll wins; a tie is rolled again among those tied. The roll is seeded from the world seed, the dungeon, the party, the cycle, the room and the chest.
14. **The winner is given the piece** as a piece of gear (stowed, theirs to put on). It is no longer sold: the dungeon's treasury keeps the item's value and returns it to the god when the dungeon closes.
15. **If everyone passes** the item is left behind: its chest goes back to its room and the dungeon keeps it (it is not given to the opener, because a pass means "I do not want it").
16. **Who chooses what.** The player chooses in the loot pop-up, and the run waits. With a player in the party a computer member never chooses Need: Greed for a piece that beats what they wear in its slot and their class may use, else Pass. In a party of computer members only: Need for such an upgrade, Greed for a piece their class may use but that is no upgrade, Pass for a piece their class may not use.
17. **A wipe** loses the shares: the chests go back to their rooms, as before. The pop-up says winners keep their shares if the party gets out.
