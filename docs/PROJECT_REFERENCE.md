# WorldGod: project reference

A deterministic, text-based world simulator. Factions, goddesses, monsters, individuals, an economy and a map
run cycle by cycle. The same seed and the same content always produce the same history.

Status: about 544 tests pass. Balance is still being tuned. See "Open problems" at the end.
Design for the gods, dungeons, combat, parties and guilds: `docs/DESIGN_DUNGEONS.md`.

## Running it

| Task | Command |
|---|---|
| Run the tests | With the project's PyPy 3.12 interpreter: `python -m pytest -q`. About 26 minutes; the long runs are skipped unless `RUN_SLOW=1` is set. The local interpreter path is set up per machine. |
| Simulate and write an HTML report and a chronicle | `python simulate.py --cycles 100 --seed demo` |
| Open the studio (tweak values, run, advance a live session) | `python studio.py` (serves on 127.0.0.1:8765) |
| Look at dungeons alone (layouts, strength, treasure) | `python simulate.py dungeon --theme undead --spend 30 --count 2` |
| Send a party through dungeons, many times (outcomes, rates) | `python simulate.py dungeon --party 4 --level 6 --runs 50 --potions 1 --camp` |
| The class and skill reference, as clickable pages | `python simulate.py codex` (opens `reports/codex/index.html`) |
| Draft classes, skills and abilities for review, in a page that exports YAML | `python simulate.py designer` (opens `reports/designer/index.html`) |
| One party retries a dungeon until it clears or dies (the retreat-and-retry loop) | `python simulate.py dungeon --theme undead --campaign 12 --party 4 --level 3 --rank E` |

CLI flags (`src/worldgod/cli.py`): `--cycles` (default 100), `--seed` (default `demo`), `--scenario`,
`--content`, `--report`, `--no-open`. Reports are written to `reports/` (gitignored).

PyPy 3.12 (one interpreter for everyone; CPython gives different last digits on sum() of floats, so don't mix them), PyYAML. Tests use `pythonpath = ["src"]`.

## Inspirations

The skills, abilities and dungeon design draw on LitRPG and game systems. Titles are listed from memory and have not
been checked against sources.

- **Dungeon Crawler Carl** (Matt Dinniman): dungeon floors as the unit of progress, sponsors, and an audience that
  watches the crawl. Inspires dungeon ranks, sponsor-like rewards, and the boss at the end of each lair.
- **The Primal Hunter** (Zogarth): classes that grow through skills, and skills that combine into new ones.
- **He Who Fights with Monsters** (Shirtaloon): a party that grows through roles and specialised builds.
- **Mother of Learning** (nobody103): repeated loops with carried-over knowledge. Inspires the retry-and-campaign loop.
- **Cradle** (Will Wight): arts that are learned in families and refined by use.
- **The Wandering Inn** (pirateaba): an inn as the place of rest, news, and recruits. Inspires the rest and guild rules.
- **Dungeons & Dragons and Pathfinder**: the stat-driven rules, the armour and hit point model, and the classic classes.

## Layout

- `content/`: all tunable data, as YAML. Loaded and validated by `src/worldgod/content.py`.
  - `config.yaml`: every number the rules read (balance, economy, combat, mana, market, and so on).
  - `world.yaml`: factions, regions, settlements, people, goddesses, temples, starting relations.
  - `actions.yaml`: everything a person can do, with its requirements and effects.
  - `archetypes.yaml`: what each kind of person wants (drives), how much risk they accept, and which actions they may take.
  - `classes.yaml`: classes, their growth grades, gear proficiencies, families, sides, mana, prerequisites, training costs.
  - `skills.yaml`: skills, grouped by class. Core skills are grouped under `core:` and belong to a family.
  - `recipes.yaml`: every craftable item. Each recipe becomes an action for its maker.
- `src/worldgod/`: the rules, one concern per module (listed below).
  - `dungeons.yaml`: dungeon themes (a boss and a monster pool) and the monsters, with their stats.
- `tests/`: one file per area. Run the whole suite before and after any change.
- `reports/`: generated output (gitignored).

## Core concepts

**Realm score.** One number from -100 (full chaos) to +100 (full order). Factions push it toward their own
desired score. When it passes ±40, the counter-pressure (rebellion or crackdown) pushes it back.

**Factions.** A faction has members, a leader, a desired score, a treasury, and a set of actions its members may
take. Power is the sum of its members' power. A leader who dies is replaced by their named heir, or the
strongest member. A faction with no one left falls, and its land passes to its strongest neighbour.

**Regions and the map.** The map is a grid of zones, each with a terrain. Each region owns the zones nearest
its centre. Zones yield resources each cycle, by terrain. Regions hold stock (food, materials). Settlements
(cities and villages) sit on zones and add defence and housing.

**People.** Each person has a class, level, stats (STR, DEX, CON, INT, WIS, CHA), power, coin, gear, mana, skills.
Power comes from level and stats. Stats are a replay of growth per level, using the class each level belongs to.
Each person also has a faith (a goddess they follow).

**Cycle.** `cycle.run_cycle` runs in this order each cycle:
1. resolve deaths; regenerate mana; update passive skills;
2. raids spawn and expire; population grows; the brood queen may lay a clutch;
3. payroll (employees paid, or they refuse to work); produce and eat (food bought on the market);
   living costs (rent and tax); governors remit; public spending;
4. goddesses assess; leaders set orders; diplomacy;
5. each person chooses an action (scored by drives, orders, faith, risk, noise);
6. actions apply in timestamp order (battles, crimes, work, trades, class changes);
7. deaths; experience is granted; balance (score, power drift); relations decay; invariants; snapshot.

Determinism: every random draw uses `random.Random(f"{seed}:...")` keyed by cycle and purpose.

## Rules by area

### Actions and requirements
- An action has `label`, `tags`, `gains` (drives it satisfies), `risk`, `requires`, `effects`, and optionally
  `target` (a target kind).
- Target kinds: `npc_in_region`, `commoner_in_region`, `human_in_region`, `hostile_in_region`,
  `adjacent_enemy_region`, `adjacent_region`, `rival_temple`, `trainer_in_region`.
- Requirements (`rules.requirements_met`): gold (`wealth_min`), knowledge, stability, stock (`region`, `realm_above`,
  `realm_below`), `terrain`, `equipped`, `skill`, `mp`, `ground_gear`, `ground_gear_below`, `gear_to_take_up`,
  `smith_level_min`, `settlement_purse`, `faction_need`, `faction_power_min`, `food_min`, `room`, `earn`
  (customers must have the coin), `trade_buy`, `trade_sell`, `travel` (must be next door and profitable).
- Effects: `wealth` (a cost; burned), `target_wealth` (robbery), `earn` (paid by the region's people),
  `levy` (taxes into the settlement purse), `loot` (taken from the region's people), `trade_buy`, `trade_sell`,
  `travel`, `region_produce`, `region_consume`, `power`, `order`, `chaos`, `stability`, `defense`, `contest`
  (battle), `target_power`, `convert_target`, `recruit_commoner`, `hatch`, `forge`, `equip`, `sell_gear`,
  `spend_mp`, `change_class`, `improve`, `build_temple`, `temple_damage`, `lay_low`.
- A positive `wealth` effect is rejected by the validator. Every coin must come from someone.

### Economy and the ledger (`money.py`, `treasury.py`)
- Coin lives in three kinds of account: a person's purse, a faction treasury (a leader spends from it), and a
  settlement purse. The only coin ever created is the endowment at the start (`world.coin_minted`). Coin
  leaves only through `burn` (`world.coin_burned`). Every other movement is a recorded transfer.
- Each cycle: food is bought (4 coin a unit at base; the owner's treasury receives it); rent (0.2) and tax (5%
  of holdings) go to the settlement purse; wages are paid from the treasury first (guard 2, enforcer 2,
  militia 0.6); the governor's salary (2) comes from the purse; the purse above 20 is remitted at 50% to the
  king's treasury; the treasury above 300 pays 10% of the surplus out to its people (public spending).
- Employees who go unpaid refuse to work. After 3 unpaid cycles they defect to a neighbouring faction, or go
  independent.
- Prices (`money.price`): base price times a factor from scarcity (the factor is (50 / (stock+1))^0.5, bounded
  0.4 to 3.0).
- Market tax: 10% of every sale and purchase, paid to the owner of the region. A caravan pays a toll of 1 to the
  destination's owner when it crosses into another region.
- The conservation check: `total_coin(world) == coin_minted - coin_burned`. The tests run it over 100 cycles.

### Subsidies for specialists (`treasury.py`)
- Each cycle, after payroll, each realm sets a budget: `budget_share` (5%) of its treasury above `treasury_floor` (100).
- A specialist (blacksmith, artificer, tailor, innkeeper, farmer, miner, hunter, healer) whose purse is below
  `need_below` (1.0) is topped up to buy their food. The coin comes from the treasury of the faction that owns their
  land, within the budget. It is a transfer, so the ledger still holds.
- `subsidy.work` (off by default) also pays the shortfall of a specialist's earnings when their customers have no
  coin. Tested, but it did not reduce hunger once the food top-up was on.

### Famine
- Famine takes hold of a region only when at least 15% of its people are hungry (`famine_threshold`). Only the
  hungry in that region take damage. A person is hungry if they could not buy their food this cycle.

### Combat (`battle.py`)
- Battles are fought between the people on each side of a region, one duel at a time.
- A fighter's strength is their power, times (1 + 0.1 × the value of the weapon they hold, scaled by their
  proficiency), times their passives and their leader's rally.
- Each round, the strongest unwounded attacker meets the strongest unwounded defender. The winner is random,
  weighted by strength. The loser loses 50% of their power, reduced by armour, and is wounded for the rest of
  the battle (one loss per fighter per battle).
- The defenders' strength is multiplied by 1 + (fortification + terrain + settlements) / 60.
- An attack is only made when the attackers' total strength is at least the defenders' (attack_margin 1.0).
- The fallen drop their gear where they fell. Kills credit the victor by the weapon category they held.

### Gear (`gear.py`)
- 11 slots: head, torso, arms, waist, legs, boots, cape, left hand, right hand, two accessories.
- Each item has a category (martial_weapon, light_weapon, staff, orb, shield, heavy_armour, light_armour, robe,
  helmet, gauntlets, belt, greaves, boots, cloak, ring, bracelet), a material (iron, mythril, brood_parts, gems,
  wool), and a grade (F to A). Value = material base × category scale × (1 + grade modifier).
- Classes have proficiencies and forbidden categories. Unskilled use counts at 70% (weapons) or 50% (armour).
- Rings and bracelets give a small stat bonus (INT and CHA respectively) to the effective stats that mana and
  skill requirements use.
- Smiths can only make grades their level allows. Some recipes need a level of 10 or 14.
- Worn gear that is taken off goes to the owner's stash (`stowed`).

### Skills (`skills.py`)
- Skills unlock at level-up by class and level alone (no stat is ever needed), once any prerequisite skill
  (`requires_skills`) is known. A skill is open to its class, or to a class in its family (core skills).
- Passives switch on when their gear condition holds. A passive with a mana toggle holds that mana while it's switched on.
  Passives with no mp are free.
- Actives are actions. Using one spends its mp.
- A class change keeps core skills and forgets specialty skills.

### Mana (`mana.py`)
- Pool = (base 4 + 0.4 × the class's mana stat, WIS by default, INT for casters) × the class's multiplier (mages 3).
- Regenerates 2 per cycle up to the pool, minus anything held by passive mana toggles.

### Classes and progression (`progression.py`)
- One class per person. Changing class requires:
  - the new class's prerequisites (one level reached in the class below it: a basic class for an advanced class, an advanced class for an epic one; never a stat and never a separate character level);
  - a trainer of that class in the same region (the learner uses the `train_with` action);
  - the training cost, paid to the trainer (default 20; assassin 40);
  - not being protected.
- A class change lowers the level to 5 (or leaves a lower level alone), replays stats from the class history,
  stows worn gear, forgets specialty skills, and switches the person to the new class's archetype.
- A champion keeps their blessing only if the new class's side suits the goddess. A discord goddess accepts any side.
- Villagers: the villager class learns from every action it takes part in (`any_action`) at 2×, and from being
  the target of one at half that. Growth grades are D to F. Service classes (blacksmith, artificer, tailor,
  innkeeper, farmer, miner, hunter, healer) need level 5 and have a trainer in the world. Guards and enforcers
  need level 5 and STR above 11.
- The class tree (`class_tree`, with `class_children` and `class_root`): a class's basic root, the advanced classes that name it and the epic classes each names, built from the content's prerequisites (no second gate; royal classes are nobody's branch). Given a person each node says `current`, `qualifies`, `gaps`. The creation cards and `preview` carry it; every class is shown to everyone (see Step D in COMBAT_FEEL.md).

### Charisma (`charisma.py`)
- Measured against an average of 10 (effective CHA, with accessories). Above it, a person does better at:
  recruiting (base 50%), trade (1% per point), persuasion (2% per point), rally (a leader lifts their side by
  1% per point above 15), and diplomacy (alliance bar lowered 2 points per point).

### Settlements and governors
- Each settlement has a governor, a noble in the region's faction. The governor spends the purse on
  improvements (`improve_settlement`, defence +2, capacity +1, costs 10).
- Only the governor may spend the purse. The king takes the surplus through remittance.

### Brood and monsters (`brood.py`, `vampires.py`)
- Brood creatures eat meat and fungus first, then food. Fungus grows in marshes and spoils like food.
- Queen Maw lays a clutch with 10% chance per cycle, at no food cost, if there is room. Hatchlings still need food.
- Each brood death leaves brood parts (1; the queen leaves 6), used for brood-chitin gear.
- The vampires' lord Sevrin is hidden. Knight Corvin is a vampire elite. Warden Skarn and Warden Vael are brood elites.

### Goddesses (`goddess.py`)
- Three goddesses: order, chaos, discord. Each gains power from base income and temples, and spends it on
  champions (blessings, minor/herald/avatar tiers), proxies, favours, trials (for uncooperative champions) and
  temples. Discord switches sides, pushing until ±80, then relenting.

### Population (`population.py`)
- Births happen where there is room. Room is shared with everyone in the region (brood included).
  Newborns start at level 3. Commoners are villagers of faction None; recruits become militia.

### Gods and divine power (`power.py`, `gods.py`)
- A god is not a person and does not act on people. It has a finite `power` pool and a fixed `income` each cycle.
  The dungeon god (`dungeon_god` in `world.yaml`) is the only one so far.
- Power has its own ledger: `total power == power_minted - power_burned`, checked every cycle. Power committed to a
  dungeon sits in `power_reserves` until the dungeon ends.
- On each strategic tick (every 720 beats; `dungeons.build_interval` 5 divides it) the dungeon god makes up to `dungeons.builds_per_tick` (5) dungeons, while fewer than `dungeons.max_open` (20) are open (T48; it was one, with 3 open; T48b raised the cap from 10). Each has a rank drawn from
  `dungeons.rank_weights` (F 35 down to A 5), and a rank not built for `dungeons.rank_every_days` (15) days is built first (T48b; `world.rank_built`). It goes in a free zone within 3 zones of a settlement that a
  combat-caste person could reach: the lowest rank takes the nearest zones, the highest the farthest. The spend is the middle of the rank's band (`gods.rank_spend`), never capped to a lower rank.
- Word of an open dungeon spreads one region per cycle to neighbouring regions (`dungeon.known`).

### Dungeons (`dungeon.py`, `dungeon_ops.py`, `ranks.py`)
- Generated from a seed, so the same spend and seed give the same layout. Strength = (spend / 30)^0.7.
- Rank comes from strength: F below 1.0, E from 1.0, D from 2.1, C from 3.25, B from 4.75, A from 6.6 (`ranks`
  in config.yaml). A theme may set its own rank (the brood lair is A).
- The ladder is set from measured clear rates (about half the parties of each level clear it):
  F, rookies (level 1 to 3, bare hands), strength about 0.5. E, level 5 with bare hands, about 1.5.
  D, level 12 with iron, about 2.8. C, level 22 with iron, about 3.7. B, level 35 with mythril, about 5.8.
  A, a well-built level 50 party (mythril, grade A armour), about 7.2: it clears an undead A dungeon about
  two times in three, and an insect one about two times in five. Gear matters more than level: a level 50 with
  bare hands is far weaker than the same level with mythril.
- Rooms: encounters, treasure, traps and safe rooms, then the boss. The middle room before the boss is a
  safe room. Monsters and the boss gain hit points and attack with strength; armour does not.
- Layout rules (`dungeons.min_fights`, `max_camps`; `dungeon._keep_the_rules`): no safe room before the first fight, at most 2 safe rooms, and at least 3 fights
  (the boss and a castle's guard rooms count). A layout that breaks one has rooms turned into encounters (or, for surplus safe rooms, treasure) from its own random
  stream, so a layout that already kept them is unchanged. A dungeon has at least `min_fights` rooms.
- A safe room is not offered to a party that is all at full hit points and mana ("Everyone is fresh"): no question, no camp kit spent (`expedition.party_is_fresh`). The CPU path skips it too.
- Every boss grows 2 or 3 body-part mutations (`dungeons.boss_mutations`, the same `content/mutations.yaml` parts monsters grow), one to a body slot, drawn from the
  families its theme names (`mutation_families` in `dungeons.yaml`). `combat.mutate` gives a boss's passive parts to its armour, dodge, critical chance, attack,
  hit points and speed as a grown monster has them, and carries the triggered ones (poison, slow, haste at the start, regeneration when hurt). The line-up event sends
  each as `marks` ({id, label, text}) for the VS screen, the foe box and the hover.
- Every monster and the boss gives experience when it falls: its `xp` in `dungeons.yaml`, times the strength.
- Making a dungeon reserves the god's power. Paying out loot burns power from the reserve and mints the same coin
  for the party. Collapsing returns the rest of the reserve to the god. Treasure never paid out is never minted.
- A dungeon collapses when its boss is defeated, or after 10 cycles without a clear. Permanent dungeons never do.
- The brood lair (`dungeon_ops.create_lair`) is made when the world is made: rank A, strength 12 (well beyond the
  top of the ladder, so almost no party can dare it), in Marrow Wood,
  guarded by brood spawn and guardians, and ending in Queen Maw (stat block, not the NPC). It holds no coin. The god
  never makes it.

### Combat (`combat.py`)
- Turn-based, for people and monsters meeting in person. Hit points, attack, armour and speed come from stats, level
  and gear (people) or the room (monsters). Order by speed. A turn is an attack, a drink from a healing potion (on
  an ally below half), a brace (when badly hurt), or a retreat (when the party is losing badly).
- Hit points carry between fights. In a dungeon's safe room, one camp kit carried by someone in the party heals everyone
  there by `combat.camp_rest` of their maximum, and the kit is used up. Without a kit, no one is healed. Mana comes back
  for everyone regardless.
  Each cycle a person recovers a tenth of their maximum hit points (`combat.recover_share`), as mana regenerates.
  A healing potion restores 15 anywhere in a fight. Both are made by recipes.
- `battle.py` is unchanged: it still resolves faction wars for a whole region at once.

### Parties and expeditions (`expedition.py`)
- A party is 1 to its leader's limit of combat-caste people from one region: `party.base_size` (4) plus the leader's leadership (`leadership.py`), never above `party.max_size` (10). Its rank is the lowest rank among its members. Above 4, the foes of a room are tougher (`party_scaling.py`, docs/LEADERSHIP.md).
  It may not enter a dungeon ranked above it.
- Rooms are taken in order. A trap hurts everyone standing. A safe room lets those with a kit recover. The boss
  ends the run if the party wins.
- Experience: every monster that falls gives its experience to the fighters still standing. A retreat keeps what
  was earned. Experience is paid out at the end of the run, to survivors only.
- A downed fighter who is not finished off is carried out with 1 hit point. A downed fighter may die at the end
  of the run (`death_chance`, 0.3).
- Promotion: a survivor of a cleared run whose rank equals the dungeon's gains one clear. Three clears move them up
  one rank (`ranks.clears_to_promote`). Their clears reset on promotion.
- Castes (`classes.yaml`): `laborer`, `noble`, `combat`. Monsters have no caste.

### Guilds and adventurers (`adventuring.py`)
- Each city has an adventurers' guild with a purse. The realm funds it from its treasury (1 coin a cycle, above a floor).
- Each cycle a guild signs up to one villager of level 3 or more. It pays them a signing purse of 20. They become
  rank F adventurers (independent, combat caste).
- Adventurers below 60% hit points pay the guild 1 coin for a full rest.
- Parties are formed per rank. The highest rank with enough fit members and an open dungeon of exactly that rank
  goes first. An adventurer never enters a lower-ranked dungeon, which leaves those for rookies.
- After a run the guild buys the loot at market price, as far as its purse allows, and pays the survivors.
- Survivors with enough coin train into `enforcer` or `mercenary` (the guild's list). The fee is 5, paid to the
  guild. Each person trains once. A class change lowers the level to 5, as always.

### Adventurers entering the realm (`recruitment.py`)
- The realm starts with about one adventurer for every five villagers (`adventurers.ratio`). They are tagged
  `adventurer`. When there are fewer than that, up to one new adventurer enters each cycle. No one comes while there
  is a surplus.
- New adventurers take a combat class from a weighted list (adventurer, mercenary, militia, thief), start at a level
  between 3 and 5, carry basic gear (an iron weapon and wool light armour, grade E), and start at rank F.
- Four in ten are loyal to a major faction (crown, iron, tower or lantern). Their faction's wars include them, as they
  include any member of the faction. The rest are independent, and the guilds recruit from them.
- Battle strength gets a rank bonus for combat-caste people: 5% at E up to 30% at A (`battle.rank_bonus`).

### Castles (`dungeon.py`)
- A dungeon of rank C or higher ends in a castle: 2 sealed guard rooms (carrying twice the loot), then the vault, then
  the boss. All of these are locked. Once a party enters the first of them, it cannot retreat (`fight(can_flee=False)`).
- The vault holds at least 40% of the treasure (`castle.vault_share`), and always more than the boss. The brood lair is
  a castle.
- Castle rooms come on top of the normal room count.

### Class tiers, legacy and retirees (`legacy.py`, `retirees.py`, `progression.py`)
- Each class has a `tier`: basic (anyone who meets the generic requirements), advanced (needs a skill from a specific
  class, and a trainer of its family), epic and hybrid (the top tiers). Validation checks that advanced classes name
  a skill, and hybrids name at least two. The assassin is advanced (it needs the thief's Shadowstep).
- Reclassing: 5% of the stats a person had before the change are kept, on top of the replay of their new class
  history (`progression.retained_stats`).
- Legacy: each reclass into a class adds one legacy level to each family the class names itself (classes.yaml `family`; the Sacred Armsman names two, a
  family only inherited from a required class does not count). A person's bonus is their legacy levels in the families of the class they are in now, added up,
  times `legacy.per_level` (10%). It adds to attack in combat and to strength in battle.
  Two reclasses in one family give legacy 2. One reclass in each of two families gives two level-1 bonuses. Legacy is
  kept on later changes of class.
- Retirees: one per family, at level 50, in the first city, protected. They pay no rent, tax or food, so the guild
  keeps them at no cost. The guild purse is unchanged. Advanced classes can only be taught where a living trainer of
  their family exists in the realm (the check is realm-wide, not per city).

### Advanced classes and their skills (`classes.yaml`, `skills.yaml`)
- The skill split: a class learns about two thirds of its skills from its family (family core skills, which every
  class in the family can learn), and one third from its own list. Every advanced class has a core passive: one of its
  own skills, level 1, free, always on, that aids its main job. The codex marks it.
- Wave 1 (advanced): Knight (martial; needs Power Strike; core passive Oath of the Shield), Spellblade (arcane; needs
  Arcane Bolt; Spellbound Edge), Herald (social; needs Silver Tongue; Herald's Voice, which adds to the recruit chance),
  Master Smith (commoner; needs Forge Sense; Master's Hand, which raises the grade of what they make).
- Family core skills added: martial (Drilled, Hardened Blows, Shield Discipline), arcane (Focused Mind, Keen Insight,
  Arcane Ward), social (Pleasant Company, Quick Wit, Sway), commoner (Steady Hands, Tough Living). Each family now has four.
- Passives reach the fights and the forge: attack and strength add to attack in combat, defence adds to armour (and,
  with no armour worn, adds 10 armour points per 100% of its share, `combat.defence_base`), craft raises the grade of
  what a smith makes, and recruit adds to the chance of recruiting.
- Advanced classes are taught by the guild only where their family's trainer lives in the realm. The guild's training
  list (`guild.training`) now includes the four classes above. Its fee is the guild's training fee, not each class's cost.
- Not done yet: the assassin still has no shared family skills (it predates the 2/3 rule). Active skills are not yet
  used in fights, and epic and hybrid classes are not written.

### Skill authoring rules
- A skill's name, description and effect must describe the same thing. Charisma skills affect recruiting (`recruit`),
  persuasion (`persuade`) or trade. Dodging is defence, and blows are attack.
- Only effect keys the engine reads may be used: strength, attack, defence, per_ally, rally, craft, recruit, persuade,
  ward, and the damage types (fire, ice, lightning, arcane, force, radiant, necrotic, and the rest). A damage type
  raises the damage of that type's abilities only. A new key needs an engine hook and a line in the codex glossary.
- Attack bonuses are for the martial classes, and for spellblades, who fight with a blade and a spell. Everyone else's
  damage bonus is to their own element, or it is a defence, craft, persuade, recruit or ward bonus that matches the name.
- Mage actives are chains: a base spell, an upgrade, and a greater form (Firebolt, Firebolt II, Greater Firebolt). Each
  upgrade hits harder and costs more mana, so the spell grows with level. The archmage's epic spell is Meteor Storm.
- The 2/3 rule: a class learns two thirds of its skills from its family and one third from its own list.
- `tests/test_skill_fit.py` checks the effect keys and the fixed skills. Add a test for each new skill whose name implies
  an effect.

### Families, adventurers and the arcane family
- Families are now martial, arcane, faith, labor and social. `commoner` is renamed `labor`. `stealth` is gone: thief and
  assassin are martial, and evasion (the core skill that was stealth's) is martial too.
- An adventurer is a status (the `adventurer` tag), not a class. New adventurers and enlisted villagers start as a basic
  martial, arcane or faith class (`adventurers.classes`). One in ten new adventurers is a noble (`adventurers.noble_chance`),
  who starts with a purse paid from the realm's treasury (`noble_purse`), so no coin is made.
- The parties and the guild's roster take adventurers by their tag, so a basic arcane caster can go into a dungeon.
- The arcane family: basic apprentice (laborer), conjurer (combat) and scholar (noble); advanced warlock (needs Firebolt)
  and spellblade (needs Arcane Bolt); epic archmage (noble, level 25, INT 18, needs Battle Channel from a spellblade).
  Battle Channel is a unique core skill, so it is kept across a reclass and opens the archmage.
- Shared arcane skills: core Attunement (1), Mana Well (11), Spell Mastery (21) and Arcane Wisdom (31), and the passives
  Focused Mind, Keen Insight, Arcane Ward, Steady Casting, Spell Shield and Arcane Weave, with upgrades to five of them.
  Each arcane class learns about 15 of these and about 6 to 8 of its own (about two thirds shared).
- Deviation: the advanced skill at level 20 is an active only where the class has an active skill. The scholar's and the
  spellblade's are passives (Archive Recall and Arcane Edge Mastery), since neither has one to upgrade.

### Upgrades and choices (`skills.py`)
- An upgrade names its base (`upgrade_of`). Once learned, the upgrade replaces the base: its passive effect and its
  action count, and the base no longer applies. An upgrade needs its base (`requires_skills`).
- A choice (`choice`) is one of several skills in a slot. A person learns one of them, picked from the options they qualify
  for, and the rest of the slot is closed to them. Choices are offered from level 20 (the validator enforces this), so
  the early skills are fixed and the later ones vary.
- The seed for a choice is the world's seed and the person's id, so the same person always makes the same choice.
- Still open: a player will choose their own option, rather than the seed.

### Combat rules (`combat.py`, `expedition.py`, `mana.py`)
- Design: `docs/COMBAT_DESIGN.md`. The turn fight is HP-based, with abilities from `content/abilities.yaml`. Wars are a
  bracket of small hit-point fights, with healing between rounds (`battle.py`).
- Speed is a blend of DEX and WIS (`combat.speed_stats`, 0.7 and 0.3).
- Death: a downed fighter dies with a 1 in 3 chance if they have never reclassed, and 1 / (4 + reclasses) after. Each
  change of class adds one reclass (`person.reclasses`).
- Mana: mana that is not held returns on a paid rest at the guild, and in a dungeon's safe room (everyone standing there).
  Held mana (passives switched on) is not returned. Mana still regenerates each cycle (open question, see the design).
- A faction leader's account is the realm's treasury, which is no longer taxed by the realm (this was draining the
  Ashen Tower).

### Reports (`report.py`)
- Tabs: Overview, Realm, Factions, Land and food, Gods and dungeons, Parties and combat (guilds and runs), People,
  Event log, Config. Each section sits in exactly one tab. Dungeons and runs show their ranks.

## Content conventions

- YAML is loaded with `yaml.safe_load` and validated by `validate_content`. Errors are reported together.
- Skill tree: each skill names a `class` (specialty) or a `family` (core), `requires` (stats), `requires_skills`
  (prerequisite skills), `level`, `kind` (passive or active), `gear`, `mp`, `effect` (passive multipliers), and
  `action` (actives).
- Action drives must be one of: `order`, `wealth`, `power`, `knowledge`, `territory`, `security`.
- Tags must be in `content.TAGS`. Requirement keys must be in `content.REQUIREMENT_KEYS`.
- Effect keys must be known (see `content._known_effect`).

## Open problems (as of the last run)

0a. **Villagers die in large numbers in every run** (about 130 in 60 cycles). Most of them are drained by vampires or
   starve in famine, which means the recruits die before they can adventure. Adventuring does not add deaths.
0b. **Undead dungeons are too easy for their rank.** A party of level 1 clears an E dungeon on the first attempt.
0c. **Insect dungeons are too hard for their rank.** Parties of level 1 to 3 are wiped in the D and B dungeons
   sampled (`campaign` sandbox). Level 5 clears D about 80% of the time. Retreat-and-retry does work (a party retreats,
   gains experience, and levels up), but the insect ranks sit above what the undead ranks do.
0d. **The guild is starved of coin.** Its realm funding is 1 coin a cycle, and a signing costs 20, so a city recruits
   about one adventurer every 20 cycles. Funding 4 gives about four times as many expeditions.
0c. **Villagers collapse in number.** In a 150-cycle run the demo world goes from 34 villagers to 1. The ratio of
   adventurers to villagers then means almost no adventurers are needed. This is the top balance problem.
0h. **Names repeat.** Adventurers draw names from a short list, so two people can share a name.
0i. **Enlisted villagers keep the name "Villager".**
0f. **The dungeon god's power piled up** (about 470 after 40 cycles) when it made at most three open dungeons. With five a tick (T48) and every rank from F to A (T48b) it has 4000 power to begin with and gains 200 a tick, which pays for them without piling up (docs/DESIGN_DUNGEONS.md, "Dungeon supply").
0g. **Camp kits are rare.** They are made by artificers, and only safe rooms use them.
1. **Famine is too frequent (partly addressed).** Specialists no longer starve: the food subsidy above takes their hunger
   from about 77% to 0% of cycles. Famine events fell by about 20% (about 225 to 175 per 100 cycles). The rest comes from
   ordinary people, who are poor because levies (`levy` and `loot`, 0.2 each, taken from everyone in a region who has
   any coin) and raids drain their purses before the next food purchase. This is the next thing to look at.
   The original note follows.
    Average hunger is about 20%, so the 15% threshold is crossed most cycles. The
   cause is income: specialists (blacksmiths, tailors, miners, assassins, healers) earn only when a customer has
   coin, and most customers are poor. Their fixed costs (food, rent, tax) still come due. Options were: a stipend
   for specialists, cheaper food for the poor, a higher famine threshold, or selling to the market.
2. **Class ladder is inverted.** Villagers average more coin than guards and blacksmiths. Guard and enforcer wages
   are spent on their own actions.
3. **Merchants trade rarely** (1 to 3 trips a run), so trade is too small to matter.
4. **Governors rarely improve their towns.** The action is eligible but loses to others.
5. **Iron overshoots.** Iron is much stronger than the other factions, so battles against it almost never
   happen. Battles are rare in general, so most combat-based systems (rally, shield wall, kills) run rarely.
6. **No faction creation yet.** Factions can fall, and people can defect, but no new faction can be founded.
7. **Mythril and brood parts are underused.** Few smiths reach the levels required, so most runs don't make them.
8. **Public spending** is an addition: a realm pays 10% of its treasury above 300 to its people each cycle.
   Without it, treasuries filled and people starved. It may need replacing with a more deliberate mechanism.
9. **The report is large** (several MB for 100 cycles), because every decision is recorded.

## Decisions to revisit

- The Crown has one governor, Calen, who governs both Capital and Millbrook. Lady Elsin was dropped to keep the
  Crown under three times the bandits' power (the dire-threat line).
- Lyra the bard is level 6 for the same reason.
- Rings and bracelets are usable by any class.
- Militia wage is 0.6, not higher, to keep Iron solvent in the first 50 cycles.
- Each faction starts with 400 coin. Each human starts with at least 10.
- The thresholds for need-based work (`realm_below`, `realm_above`) are first guesses.
