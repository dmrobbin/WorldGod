# The worker pipeline: gathering and making for a player (T47, labour rework, phase 4 pulled forward)

Daryl's decisions (2026-12-30): a player's haul is **on top of** the region's share; rare finds are **higher for the matching trade**, with a small flat chance for a villager; the **1 coin is dropped for players only** (a computer worker keeps it); the maker's mark is **only a name** on the piece (no price premium); there is **no partial make**.

## 1. Gathering (`gathering.py`)

- The four gathering actions (`farm_fields`, `mine_ore`, `hunt_game`, `fish_river`) carry `effects.gather: {item: amount}`: grain 2; iron 1 and coal 1; game 2 and lumber 1; fish 2 (halved on Daryl's decision after the bar in section 5, which was run at 4, 2 and 1, 3 and 2, 4). A computer worker never applies it (`rules.apply_effects` reads it for a controlled person only), so a computer worker's shift, its pay and the region's stock are as before.
- Every player can work every kind of gathering whatever their class (they are on the player's list of services, `agents.available_actions`). The trade's classes are better at it by their skills and their finds, not by access.
- A shift **holds the player** for `work.shift_beats` (20 beats, two hours; `costs.time_of`. It is not in `time.durations`: that table also sets how long a computer person commits to an action, `commitments.duration`, and putting the four there changed the computer workers' pace and moved two pins) and is done when it ends (`cycle._apply_action` begins a `labour` shift, `activities.finish` resumes the action). Before T47 a timed action's length was only a label: it took one beat.
- The haul is the amounts above times `1 + the worker's own yield passives` (the same numbers the region adds up, capped by `work.yield_cap`), rounded to whole units by a draw from the shift's stream.
- A rare find (`work.finds`): a chance for each row, times the worker's share: all of it in their own trade (`work.trade`: farmer for the fields, blacksmith for ore, hunter for woods and rivers; the epics of the trade count), a quarter of it for a villager (`work.generalist`), none for anyone else. Rows: herbs from the fields, gems and mythril from ore, wool from the woods, salt from the river.
- The region's share (`region_produce`) is still added, but only while the realm is short of the goods (`realm_below`), as for a computer worker. A full realm does not stop a player, who is filling their own pack, and no customer pays them.
- The card says what went in the pack, which skills added how much, and any find: "put 5 grain in the pack (+5% from Old Hands, +2% from Honest Work). A rare find: 2 herbs".

## 2. Making (`making.py`)

- A recipe a player's class works (`shop.recipes`: the blacksmith's, the tailor's, the artificer's, the healer's and the innkeeper's) draws its inputs from the **pack first**, **buys the rest** from the realm's stock at the region's market price (`money.price`, paid to the region's purse), and puts the piece in the **stash** (stowed, owned by the maker, `Gear.maker` = the maker). A computer maker is unchanged: it draws on the region's stock and the piece lies on the ground (`gear.forge(..., to=None)`).
- The materials are taken, and the shortfall paid for, **when the work begins**; the piece comes when the bench's time is up (`make.beats`, 20, two hours). The price on the window is the price paid.
- **No partial make.** If the realm has none of what is missing, or the purse cannot pay for it, the recipe is refused whole and says which ("you lack 1 iron, 1 coal and the 5.5 coin it would cost to buy it here", "the realm has no coal to sell you"). Nothing is taken.
- No customer pays a player maker: the piece is the reward (a computer maker's `earn` stays).
- The **maker's mark**: `equipment.piece` carries `made_by` (the maker's name) for any piece someone made; the Equipment screen shows "Made by <name>" with the trait line. No price premium.
- **The Make window** (`screen_make.js`, `session.make_view`): opened by the place's "Make things" row (`workbench`, at a smithy, workshop, infirmary or inn, for a character whose class works a craft). Left: the recipes by what they make, each with its needs and what it would cost to buy the rest. Right: the pieces it could make (pieces with the same numbers share a line) with their numbers at the worst and the best grade, the odds of each grade (`gear.quality_spread` from the maker's own best grade, and a smith's masterwork chance), a table of inputs (need, in the pack, buy), the coin for the rest, the time and where it goes. Make it is the recipe's own action, run as a timed action.

## 3. Saves

Format 20: `saves._adopt_workers` gives a carried content config `work` and `make`, the `gather` effect of the four actions and the `workbench` action.

## 4. Tests

`tests/test_workers.py`.

## 5. The levelling and coin bar (T47 part C, 2026-12-30)

Bots on the starter seed through the game's own player path, 30 days (240 beats a day), 50 coin to start, sales at the market board (`counter.sell`: the region's treasury pays, less the 5% board tax; price and stock move). The scripts are scratch work, not in the repository.

| Bot | XP | Level | XP/day | Coin/day |
|---|---|---|---|---|
| Worker (villager, fish_river, 12 shifts a day, 5.2 XP a shift) | 1783.6 | 17 | 59.5 | 43 |
| Fighter, dungeons only (6 runs, 40-65 XP each) | 334 | 5 | 11 | 7 |
| Fighter, dungeons and wild hunts (273 hunts, 101 falls revived free) | 2940 | 22 | 98 | 22 |

- The full fighter is flattered: its fall choice (continue or fade) is not modelled, and it is a plain-attack bot with no gear that wins about one hunt in thirteen (a win pays 80-300 XP).
- The worker's 4 fish a shift sold for 0.83 coin a fish on average. The fish price fell from factor 0.58 to the 0.40 floor in about ten days and then moved between 0.40 and 1.04 with the other producers; dumping 49 a day pins it low but does not crash it.
- At base prices a shift is worth about 4 (fish or grain), 5.2 (game and lumber) or 5.5 (iron and coal) coin before tax; the old reward was 1 coin a shift (12 a day).
- A guild-board quest bot was not written (goals differ per template).

### Dungeon supply

A rank F then E fighter who only runs dungeons found no open dungeon of their rank or lower at all on 675 of 687 idle ten-beat ticks (98%), and one that was already taken on 6 more; they made 6 runs in 30 days. Config: `dungeons.max_open` 3, `build_interval` 5, `expires_after` 2400 beats, and computer parties clear what is open. Noted for Daryl; not changed.

### Decision (Daryl, 2026-12-30)

The haul was above a fighter's, so the base haul is halved (fish 2, grain 2, game 2 and lumber 1, iron 1 and coal 1; the worker's skills still multiply it). That is about 21 coin a day for a fishing villager at base prices, against the full fighter's 22. XP for work stays as it is (5.2 a villager shift, about 60% of the full fighter's pace). The bar table above was measured at the old haul (43 coin a day).

## 6. Follow-ups

- **T50 (2026-12-31): first steps for non-fighters** (`journal.goals`, config `first_steps`). The Next banner no longer says "Sign on with the adventurers' guild" to a worker.
  - **Labourer:** the first action of their trade that they can take, or walk to: the villager farm, fish, hunt or mine (whichever the place allows: the capital has the fields, the river and the woods); the farmer the fields, the hunter the woods then the river; the blacksmith, tailor and healer the bench at their own place (smithy, workshop, infirmary; the row's `at`), the innkeeper odd jobs at the inn (the class has no recipe yet). A shut place becomes "Wait until 07:00" as elsewhere. Then the goals are: head back to town (in the open), sell what you carry, and the trade again. No dungeon, potion or hunt goal.
  - **Noble:** a noble has no trade of their own in the game yet (no action reads a noble class). What they can do is what anyone can: lead a party into a dungeon (T45, T46), gather, pray, ask rumours. So the nobles of the faith family (priest, shrine keeper, acolyte, preacher, missionary, cantor, evangelist) start with "Pray at the temple" until the day's gift is taken, and then go on to the guild; the other nobles keep the guild's sign-on, which is the way to lead a party. Nothing was invented for them.
  - **Create screen:** only the basic classes are offered (`new_game.start_tier`), so the villager is the one labourer, and the farmer, hunter, blacksmith, tailor, healer and innkeeper are reached later by class change (the tests make them directly).
  - **Help:** the start line (`help.yaml` first_hour `begin`) no longer names the guild hall, which the banner does by class.
  - **Save format 23:** `saves._adopt_first_steps` gives the carried content config `first_steps` and the new start line. Tests: `tests/test_first_steps.py`.
- Dungeon supply for rank F and E players (T48) and the place_index KeyError on a dead hatchling (`locations.note_met`, T49) are separate items.
