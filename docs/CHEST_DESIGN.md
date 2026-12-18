# Treasure chests in dungeons

Status: decided with Daryl; content settings in config.yaml; engine part with Yanagi.

## Decisions

1. **Power is worth more on treasure.** The dungeon god's power is worth 4 times as much coin when it pays out treasure. That is `dungeons.power_per_coin` = 0.25 (one power point pays four coin). Other uses of power are unchanged.
2. **Coin ledger.** Extra coin comes out of the god's power at that rate. Nothing else creates coin.
3. **Chests as items.** Chests fill the existing rooms. A room can hold a chest alongside its normal contents (a monster, a trap, a camp). A chest in a monster room is opened after the monster is beaten.
4. **How many, and what.** Chests are rolled first, using the extra gold the dungeon can afford. The roll picks the highest-value mix that fits, then that many chests are placed, each with one item, at random rooms.
5. **Rarity.** An item's rarity is any rarity the god can afford; no level gate. Gear and enchantment tiers follow the price.
6. **Epic chests.** The rarest chest is an epic chest. It always pays out the top value of its kind (a +9 enchanted mythril piece, or the matching amount of gold). Epic chances by dungeon rank: F 1%, E 5%, D 8%, C 12%, B 16%, A 20%.
7. **Epic gold.** An epic chest is filled with gold worth the same as the item, 10% of the time, instead of the item.
8. **Party outcomes.**
   - Cleared: loot is paid as normal.
   - Wiped: the chests return to the rooms they came from, and the dungeon keeps them.
   - Retreated: the party keeps what it has looted.
9. **Unclosed dungeons.** If a dungeon is still open when chests are due, the god is taxed for the extra gold needed to fill them.
10. **Debt.** If the god cannot pay the tax, it goes into debt. While in debt it cannot make new dungeons until it has built up enough power to clear the debt. Farming a dungeon for gold is therefore possible, at the cost of slowing dungeon generation. This is intended.
11. **Selling.** Chest items (materials, gear, enhanced and enchanted gear) become sellable. Each has a market price.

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
