# To do

## Non-combat classes: faith and knowledge (parked)

The clergy and scholars have skills that only matter in fights. These need a job the skills can feed before they are useful outside combat.

- **Clergy (priest, acolyte, shrine keeper, high priest, saint, cantor, preacher, missionary, inquisitor, evangelist, grand inquisitor):**
  - Their skills give ward, defence and strength, which only fights read.
  - Decide what faith should do outside fights: temple upkeep, goddess favour, blessings, or recruitment.
  - Then give the clergy skills that feed it, using a key the simulation reads.
- **Scholars (scholar, plus any knowledge-driven class):**
  - Their skills are fight-only too, and no skill feeds knowledge.
  - Decide what knowledge should do: research speed, discoveries, or unlocking recipes.
  - Then give scholars skills that feed it.

## Brood leader: Queen Maw (monster upgrades)

Queen Maw (world.yaml, class monster_queen, level 30, role leader of the brood) has no skills, abilities or mutations, and no armour. Her combat numbers are weaker than her raw stats suggest (hit points 128, attack 37, armour 0, speed 24, mana 11).

- Give her skills and abilities to match the monster lines.
- Give her mutations or an equivalent body, so she can take the new upgrades and armour.
- Check her armour against the per-evolution armour and the flat armour mutations once those apply to her.

## New monster family: Dark wolves (built 2026-12-31, uncommitted)

Built as planned, with two changes: the pack call summons at 40% of the chieftain's level (at 50% the chieftain's own body tuned to almost nothing), and the wolves have no rebirth (a rebirth returns to the first stage of the line a creature is on, so it would send a wolf king back to a wolf warrior). The build record, ladder and digests are in [MONSTERS_G12.md, section 18.4](MONSTERS_G12.md).

- Still to do: the full test suite run, and Daryl's look at the stage names (the table used working names).

## Elite hunts and the Elemental Avatar (built 2026-12-31, uncommitted)

From the ideas file. Tests: `tests/test_elite_hunt.py`, `tests/test_elemental_avatar.py`.

**Elite hunts** (guild board quests, ranks E, D, C and B; one week each):
- **The monster.** New goal kind `elite`. The monster is picked when the quest is taken: the next stage of a kind from the goal's band, built at the party's level. A line's top stage is built 3 levels higher instead (config `quests.elite`).
- **Meeting it.** A hunt in that band, in the guild's region, finds the elite. It is shown first, like an elder, so the player can turn back.
- **Failing.** Failing or giving up raises every wild line of the region by the `wild` penalty (0.5, or 0.75 at C and B). This uses the wild record, so the danger is shared by everyone hunting there.
- **Not built yet.** No real creature is placed in the world: the elite exists only for the quest-taker's hunts.

**Elemental Avatar** (special arcane epic class):
- **Unlock.** The System quest needs every Fire Mage, Ice Mage and Lightning Mage spell known (new trigger `knows_spells`). Its goal is to kill three elementals. Its reward is `unlock: elemental_avatar` (new, generic reward kind) plus 2000 xp.
- **Skills.** Elemental Tide gives back 8% of the mana pool every other turn (new combat key `mana_tide`). Avatar Attunement gives +15% fire, ice and lightning resistance.
- **Spells.** Three wards (35% resistance to one element), three host buffs (+25% damage of one element), Sunfall, Glacial Tomb and Heaven's Lance.
- **Final Genesis** (level 100): needs full mana and spends all of it (new spell key `mp_all`).
- **Old saves.** On load they adopt the class, its spells, and the new board and System quests (`sacred.adopt`).
- **Still to do.** Balance: neither the elite fights nor the Avatar have been put through the bar or the ladder. Daryl to look at the names and numbers.

## Leadership: a party limit set by the leader

Leadership is a new value that limits how many people a leader can bring. Later it will also feed leadership skills and effects, once the noble classes are redone. Decisions (Daryl, 2026-12-29):
- Leadership is a separate value, not a seventh core stat.
- Dungeon foes scale with party size.
- A party dissolves when its leader dies or leaves, as it does now.

### The value
- Leadership starts at 0 and is raised by passive skill effects (`effect: {leadership: 1}`). Titles, gear and noble ranks can add to it later through the same path.
- Leadership never grows with level, and no class or monster category has a growth grade for it. The six core stats (STR to CHA) and their lists in about 15 modules stay as they are.
- Add `leadership(world, content, person)` (a new `leadership.py`, or in `party.py`). It sums the person's effects the same way `attack` and `dodge` are summed.
- Content validation accepts `leadership` as an effect key. It must be a whole number.
- No skill grants it yet. The noble class rework adds the first ones. Until then, a test-only skill proves the path works.

### Party limit
- Config: `party.base_size: 3` and `party.max_size: 10`, replacing `dungeons.max_party: 6`. The limit is the smaller of `base_size` plus leadership, and `max_size`.
- Add one helper, `party.limit(world, content, leader)`. Every place that reads `dungeons.max_party` today reads the leader's limit instead:
  - `party.py`
  - `dungeon_choices.py`
  - `expedition.py`
  - `halls.py`
  - `recruit.py`
  - `people.py`
  - `refusals.py`
  - `rumours.py`
  - `session.py`
  - `help.py`
- In the help texts, "a party of {min_party} to {max_party}" becomes the player's own limit.
- **Only the leader invites:** joining and inviting are refused for anyone who is not a party's leader. A follower cannot invite, and cannot lead a party of their own while following. This is already true in practice, because only a player's character recruits. The rule makes it explicit, so it holds once CPU people or other players lead.
- **Dropping under the limit:** if a leader's leadership falls (a reclass, a buff ending) and the party is now over the limit, nobody is removed. No one new can join until the party is under the limit, and the party screen says why.
- **CPU parties:** CPU adventurer groups ([adventuring.py:152](../src/worldgod/adventuring.py), which cuts a group to `max_party` today) follow the same limit, set by their strongest member's leadership. This is a recommendation; Daryl hasn't confirmed it.
- **Default size:** with no leadership skills yet, every party drops from 6 to 3. The dungeon minimum is 2, so every dungeon stays enterable.

### Foes scale with party size
- Today, room foes are a fixed set per room, and a party's rank is its lowest member's rank. A big party would steamroll content tuned for 2–6.
- Add `dungeons.party_scaling` to config. Above a reference size (likely 4, which the current balance was tuned around), each extra member adds foes to a room, or raises the room's foe hit points by a share. Which of the two, and the share, are set by a bar check.
- Apply it to Depths rooms, Proving Halls floors and bosses, and wild hunts where a party fights together.
- Foe experience and bio-mass rewards grow with the extra foes, so a large party is not short-changed.

### UI (desktop)
- **Party and recruit screens:** show the size as "3 of 4", with the leadership that sets the limit, and a clear reason when the party is full. Check that lists of 0, 1, 3 and 10 members lay out well.
- **Combat screen:** check that 10 fighters a side fit at desktop width, with long names, the turn order and the targets. This is the screen most likely to need work.

### Tests and checks
- A new `tests/test_leadership.py`. It checks that:
  - a leader with 0 leadership is limited to 3
  - each point of leadership adds one member, up to the cap of 10
  - a follower cannot invite
  - a party over its limit keeps its members but takes no one new
  - a party dissolves when its leader dies
  - CPU groups follow the same limit
  - room foes scale above the reference size
- Update the tests that assume a party of 6.
- Run the full suite, then a 100-day bar check with parties of 3, 6 and 10 to set `party_scaling`.

## Noble rework: leaders worth protecting (after Leadership)

Start this once the Leadership section above is in. The scope is the social and succession nobles. Faith nobles and scholars stay parked (see the first section).

Today the noble skill lists are near-copies of one another: +3–8% to Persuade, Recruit, Defence or power. Nothing gives a noble a reason to lead. The goal is that nobles are the best party leaders, as long as the party protects them. Their party buffs last "while you stand", as Warlord's Presence (`rally_attack`) and Unbroken Line (`back_cover`) do today, so losing the noble costs the party. Nobles are not purely for combat: they also give experience, logistics and recruiting bonuses.

### Leadership ladder (party size = 3 + leadership)

| Who | Leadership | Party | Source |
|---|---|---|---|
| Anyone | 0 | 3 | |
| Former noble (any basic social or succession noble at level 10) | +2 | 5 | one **core** skill per noble family, kept on a class change. These two are the only core leadership skills. |
| Troubadour | +3 | 6 | specialty |
| Magistrate | +4 | 7 | specialty |
| Prince, Princess, Chancellor | +5 | 8 | specialty |
| Lord Commander (the hybrid) | +5 at best | 8 | specialty |
| King, Queen | +7 | 10 | specialty: the only parties of 9–10 |

- Each later leadership skill replaces the one before it ("Replaces X"), so the totals hold and nothing piles up.
- A specialty leadership skill is lost when the person leaves its class. The core +2 stays.
- Courtier, Spymaster and Lord Spymaster get no leadership. Their identity is influence and intel.

### The hybrid: Lord Commander
- `tier: hybrid`, `caste: combat`. Prerequisites: level 10 in **any advanced noble class** (troubadour, spymaster, magistrate, prince, princess) **and** level 10 in **any advanced martial class**.
- It is not the strongest leader; kings and queens are. It is the leader who needs no protecting:
  - martial gear: medium or heavy armour, martial weapons and shields
  - martial front-line skills
  - leadership up to +5, a party of 8
- Its families are martial and the noble families, following the Sacred Armsman (which has `family: [martial, faith]`), so it can learn both sides' core skills.
- **Engine change needed:** class prerequisites today are either all of a list or any of a list (`progression.class_needs`). "Any of these AND any of those" is a new shape. The proposed form is `prerequisites_groups: [{any: {...}}, {any: {...}}]`. It needs updating everywhere `class_needs` is read: the reclass offer, prerequisite checks, refusal texts and the class tree screens.
- A companion in a player's party is never offered a hybrid (`reclass.class_line`, 2026-12-29). That stays as it is.

### Identities

**Succession**
- **Young noble, the tutored heir:**
  - the succession core skill, *Retinue*: +2 leadership at level 10
  - *Tutored*: followers gain +5% experience while this noble leads
  - a little Persuade and Recruit for each follower
- **Landed squire, the martial noble:** stays as it is (STR B, CON A, medium armour). It is the natural way into the Lord Commander, by way of a martial class.
- **Court page, the attendant rather than a leader:** gains experience faster while following a noble, and has a skill that guards the party's leader. It is the noble's natural bodyguard.
- **Prince, the war heir:** +5 leadership, an aura of allies +attack while you stand, and +8% party experience.
- **Princess, the court heir:** +5 leadership, a party heal, faster recovery on rest, and +8% party experience.
- **King and Queen, the crown:**
  - +7 leadership, for a party of 10
  - +10% party experience
  - a royal banner buff on all allies that ends if the monarch falls, which makes them the ultimate escort

**Social**
- **Herald, the banner:** the social core skill (+2 leadership), and +speed for allies on the first turns of a fight.
- **Steward → Magistrate → Chancellor, logistics:**
  - the party eats less on runs (`provision`)
  - faster recovery on rest
  - cheaper recruiting
  - leadership +4 at Magistrate, +5 at Chancellor
- **Bard → Troubadour → Court Composer, morale:** buff songs for all allies replace some of the psychic hits. *Tales of Glory* adds party experience. Leadership tops out at +3.
- **Courtier → Spymaster → Lord Spymaster, influence and intel:** cheaper companions. Spymasters reveal a dungeon's rooms and traps. No leadership.

### New engine pieces
1. `party_xp`: followers' experience × (1 + amount) while this person leads. It stacks with the global experience multiplier and the total-level divider, so keep it modest.
2. A per-member effect for the leader, for example +X% defence for each party member. The existing `per_ally` counts allies who have the same skill, so it doesn't cover this.
3. A guard effect that takes attacks aimed at the party's leader, for the court page and the Lord Commander. Check first whether a taunt or cover effect already does this.
4. `prerequisites_groups` for the hybrid (see above).
- Everything else reuses what exists: `rally_attack`, buffs for all allies, `provision`, `recruit`, `persuade`, and "Replaces".

### Checks
- Skill descriptions follow the house style: fact lines, "Replaces", "Needs gear", mana costs, "attack" not "blow", never "it".
- Tests:
  - each class reaches its leadership total and no more
  - the core +2 survives a class change
  - the hybrid needs both levels, and either one alone is refused
  - party experience applies only to followers of the leader
  - "while you stand" buffs end when the noble falls
- A 100-day bar check with a party led by a noble against one led by a non-noble.

## Labour rework: workers worth being and worth bringing

The labour classes are villager, then farmer, healer, hunter, innkeeper, blacksmith and tailor, then their epics. Labourers lean even less on fighting than nobles do. Their reward is in gathering, crafting and keeping a party going.

### Where they stand (2026-12-30)
- **The skills:** 104 skills. All are flat passives of +2–15%, except the blacksmith's Enhance. Each effect does little for the person who has it:
  - `yield` (about 40 skills) is added up across **everyone in the region** and capped (`map.yield_cap`), to raise the land's output. It doesn't change what the person gathers.
  - `provision` covers a share of the weekly food.
  - `craft` is an unseen chance to raise a forged item's quality by one grade.
  - `recruit` and `persuade` are generic and overlap with the nobles.
- **The work actions** (`farm_fields`, `mine_ore`, `hunt_game`, `fish_river`, `brew_ale`) give the region a fixed amount and pay 1 coin. A worker's class doesn't change what they produce.
- **Compared with combat classes:** a combat class has actives, a signature, "Replaces" upgrades and gear conditions, and its reward shows up in every fight. A labour class's reward is mostly a regional number nobody sees.

### Identities
- **Villager, the generalist:** small bonuses to *every* kind of work. It's the way into every trade.
- **Farmer → Estate master, the provider:** the most food and the best harvests, and feeds a party on long runs. The estate master's capstone raises the whole region's land, which keeps today's `yield` meaning as the epic reward.
- **Hunter → Huntmaster, the tracker:** picks its quarry on a hunt, and gets the most materials from every kill, wild and dungeon (skinning). It finds trophy parts. It's the only labour class with any lean towards fighting, through bows and spears.
- **Healer → Physician, the life-saver:** heals the party after fights, and makes a fall less likely to kill. It brews more and stronger potions. It's the reason to bring a non-fighter into a dungeon.
- **Blacksmith → Forgemaster, the master crafter:**
  - a quality floor and a masterwork chance
  - a maker's mark: the item carries the crafter's name and sells for more
  - signature recipes only the epic knows
  - repairs gear at camp, and *Temper* gives a weapon a bonus for its next few fights
- **Tailor → Master tailor, the armour crafter:** the same mastery for cloth and leather. It patches armour at camp and makes fine cloth that sells high.
- **Innkeeper → Tavern lord, the host:** rest bonuses, a camp meal that gives a buff for the next fight, rumours (dungeon and quest leads), and cheaper hiring.

### Design rules
1. **Personal, visible work.** A labourer's own skills scale *their own* work: more of the material, more coin, and an outcome line that names the skill ("+30% grain, from Tilled Soil"). A specialist is clearly better at its trade, though anyone can work any job.
2. **Rare finds.** Specialists sometimes find what others can't, such as mythril in a vein, a prime pelt, trophy parts or a rare herb. These feed crafting and the market.
3. **One signature work action per class,** usable now and then:
   - Farmer: *Bring in the Harvest*
   - Hunter: *Track the Quarry*
   - Blacksmith: *Temper*
   - Tailor: *Reinforce*
   - Innkeeper: *Stand a Round*
   - Healer: *Tend Wounds*
4. **Crafting mastery, not hidden odds:** quality floors, a masterwork chance, the maker's mark and signature recipes, all shown before the work starts.
5. **Camp roles in a party.** A party slot is costly once Leadership limits parties to 3–5, so a labourer has to earn one. Nobles lead the party and labourers keep it going.
6. **Fewer, bigger skills:** about five meaningful skills per class with "Replaces" upgrades, in place of eight +3% copies. The house style for descriptions applies.

### What players need to take on these roles
Most of the pieces exist, but they were built for CPU people working the economy. What a player needs:

1. **Becoming a labourer.**
   - The create screen offers only basic **combat** classes (`creation.starting_classes`). A player reaches villager at a guild desk (`learn_class`), and the advanced trades need villager levels 6–21.
   - Proposed: offer villager on the create screen too, as a "start as a worker" option.
   - The class screen should show each trade's identity and what it unlocks.
2. **Levelling pace.** Work actions earn some experience (`queue_xp`), but nobody has compared a labourer's pace with a fighter's.
   - Measure it in a 100-day bar check.
   - Then have successful work, crafting and rare finds pay experience, so a worker who never fights still levels at a fair pace.
3. **Gathering into the Pack.** A player's work (`farm_fields`, `mine_ore`, `hunt_game`, `fish_river`) today adds to the **region's stock** and pays 1 coin.
   - For a player, the worker's share of the work goes into **their Pack** as materials, scaled by their own skills, with rare finds. The region still gets its part.
   - The outcome card shows what was gathered and which skills added to it.
   - The Pack and selling materials already exist (`sell_at_market`, `sell_at_guild`).
4. **Crafting from the Pack.** Recipes already become player actions at the maker's place (`menu.maker_places`: smithy, workshop, infirmary, inn) when the class's archetype matches. The gaps are:
   - inputs come from the **region's stock**, not the player's Pack
   - a forged piece **lies on the region's ground** (`gear.forge`), not in the player's stash. Potions already go to the Pack.
   - the player has no window to choose a recipe and material and see the quality before crafting

   Proposed:
   - draw inputs from the Pack first, then buy what is missing from the region at market price
   - put the made piece in the player's stash
   - add a **Make** window, styled like the T35 Enhance and Enchant windows, showing the recipe, material, inputs on hand, quality range, masterwork chance, time and coin
   - show the maker's mark on the piece
5. **Signature work actions.** These are new actions with a cooldown. Praying once a day is the existing pattern. Each shows when it's ready again.
6. **Camp roles.** Dungeon camping exists (a camp kit and a rest in a safe room). Add camp effects from labourers in the party, whether the player or a companion:
   - Healer: resting heals more, and fewer deaths from a fall
   - Blacksmith: repairs gear condition
   - Tailor: patches armour
   - Innkeeper: the camp meal buff
   - Farmer: feeds the party on long runs
   - Hunter: skinning after every kill

   The camp card names who did what.
7. **Labourer companions.** [party.py:129](../src/worldgod/party.py) refuses anyone who isn't combat caste ("is not a fighter"), so a player can't bring a CPU healer or smith along today.
   - Allow labourer companions, perhaps with a fee or a willingness check, since workers are less keen on dungeons. That makes camp roles useful to a player who is a fighter.
   - Nobles are refused by the same check, so the noble rework needs this too, for CPU nobles as followers.
8. **Healer for the party.** The infirmary's *Treat wounds* is an NPC service. A player healer instead gets *Tend Wounds* on their own party, outside fights and at camp.
9. **The innkeeper's rumours and rest.** Rumours exist (`rumours.py`). The innkeeper's skills add leads and better rests for its party. I haven't checked whether a player can run an inn of their own; leave that until later.
10. **UI (desktop):**
    - The work menu shows the expected gathering with the player's own bonuses.
    - The new Make window.
    - Outcome cards for work and camp.
    - Cooldown labels on signature actions.

### Checks
- Tests:
  - a player's work puts materials in their Pack, scaled by their skills
  - crafting draws from the Pack, and the piece lands in the stash
  - the maker's mark shows
  - signature cooldowns hold
  - camp roles apply only with that labourer in the party
  - a labourer companion can join
- A 100-day bar check on labour levelling pace and the market prices of gathered and crafted goods.

## Monster names: no plain animals

Every monster whose name is just an ordinary animal gets a monster's name, the way the Chick became the Mean chick (2026-12-31).

- **Change the label only, and keep the id.** Saves, dungeon rooms, the wild table and the determinism pins all go by the id.
- **Image files stay named by the stage id** (`art/monsters/<line>/<stage>.png`), so a rename doesn't break the art.

**Names to change (new names are still to be picked):**
- Grub
- Monkey
- Gorilla
- the serpent line's Adder and Hatchling
- the cat line's Kitten

**To decide:** whether names that are an animal plus a word count:
- Ant larva, Worker ant, Soldier ant, Scout ant
- Giant worm, Giant grasshopper
- Stalking cat, Great serpent

**Each rename needs:**
- the line label and stage label in `content/monsters.yaml`
- the wild entry's label in `content/wild.yaml`
- any dungeon boss or room text that names it
- a test sweep for pinned names: cards and species names are title-cased ("Mean Chick")

## Dungeon traps: trapped chests (later)

Trapped chests were considered for the treasure chest feature and deferred. A trapped chest would cost hit points to open, and a skilled party member could disarm it. Revisit once treasure chests are in and the trap rooms have been balanced.
