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

## New monster family: Dark wolves

Dark wolves are beasts whose damage is driven by STR, with decent constitution. As they mature, each one either bulks up into a warrior or develops its natural dark magic into a shadow. The strongest warriors grow into leaders. The shadows grow into full casters. The family is found in the wild and in dungeons, and players can choose it as a starting line. The work is content only, following the ape family's shape: the Monkey's last stage branches into two other lines.

### Lines and stages

| Line | Stage | Rating | Ladder level |
|---|---|---|---|
| `dark_wolf` | Dark wolf cub | F | 1 |
| | Dark wolf pup | E | 5 |
| | Dark wolf (adult; branches to the two lines below) | D | 12 |
| `dark_wolf_warrior` | Wolf warrior | C | 22 |
| | Wolf chieftain | B | 35 |
| | Wolf king | A | 50 |
| `dark_wolf_shadow` | Shadow wolf | C | 22 |
| | Night paw | B | 35 |
| | Umbral wolf | A | 50 |

- `family: wolf` on all three lines.
- No `side`, because beasts stand on neither side.
- The adult stage lists `branches: [dark_wolf_warrior/wolf_warrior, dark_wolf_shadow/shadow_wolf]`.
- The first stage of each branch asks no level of its own. `rank_levels` sets it at C, which is 22.
- The cub's `cost` is 0. Every other stage costs bio-mass, and the costs follow the cat and ape lines.

### Stats
- **`dark_wolf` and `dark_wolf_warrior`:** `categories: [beast]`. Beast growth (STR B, DEX B, CON C) already fits "STR-based, decent constitution". Stage growth leans on STR and CON.
- **`dark_wolf_shadow`:** the shadows are full casters, so they need much better INT scaling than a beast's INT F. Do this the way the serpent line turns into a dragon from Great serpent onward: give the shadow line `categories: [elemental, beast]`. The first category sets stat growth, so the shadows grow as elementals (INT A). `beast` stays second, for mutation pools, resistances and who hunts them well.
  - Set the line's `slots` to the beast's slots (head, torso, forelimbs, hindlimbs, tail), so the shadows keep a wolf's body rather than an elemental's.
  - Stage growth leans on INT, with a little DEX.
  - If elemental's STR E and CON D make the shadows too frail at C (the balance tests will show this), add a new `shadow` category in `config.monsters.categories` instead. Its grades would be roughly STR D, DEX B, CON C, INT A, WIS C, CHA F.

### Skills
Each stage gets 2–6 skills. Each stage has exactly one signature active, chosen from the list of verbs. Mix actives and passives, with passives at 5% or more unless they are triggers. Each active needs its ability in `abilities.yaml` and its action in `actions.yaml`, at the same mana cost. Descriptions follow the house style: fact lines only, "attack" not "blow", and never "it". Reuse existing abilities where they fit, such as `pounce`, `rake` and `raid_cut`.
- **Cub to adult:** bites and pounces driven by STR, a howl, and one small taste of dark at the adult stage to set up the split.
- **Warrior branch (leadership):**
  - Warrior: heavy STR hits, a taunt or guard.
  - Chieftain: a buff on all allies, like General's Rally or Rallying Cry, and a summon that calls pack wolves (adult `dark_wolf` at a share of the caster's level, as Hair Clones calls armed apes).
  - King: a stronger pack call, a command buff on all allies, and a phase passive that fires once a fight when hit points drop low.
- **Shadow branch (casters):**
  - Spells driven by INT that deal `void` or `necrotic` damage.
  - Dark status effects: blind, fear, slow and marked.
  - One area spell from Night paw onward.
  - Umbral wolf: a signature dark spell that hits all enemies, plus a phase passive.

### Where they are found
- **The wild (`wild.yaml`):** one entry per stage, with a label, description, drops (hide) and band. Cub and pup are near, adult and the C stages are mid, and B and A are far.
- **The Depths (`dungeons.yaml`):**
  - Add `dark_wolf/dark_wolf_cub` to the F Den, alongside the kitten.
  - Add the pup to an E theme.
  - Add the adult to the D Stalking Ground.
  - Add a new C theme, "The Wolf Run", with warrior and shadow in the rooms and a boss from one of them.
- **The Proving Halls:**
  - A new B floor theme with the chieftain and night paw, plus a B creature from another line.
  - A new A floor theme with the king and umbral wolf, plus an A creature from another line, and the wolf king as boss.
- **Players:** the cub's stage is rated F, so `monster_player.starting_lines` lists the family as a starting line automatically. Set `rebirth: true` on `dark_wolf` so a top-stage wolf can be reborn as its next rebirth.
- **Mutations (`mutations.yaml`):** 1–2 exclusive parts each for the wolf king and the umbral wolf, as Dire Cat and Great Kong have.

### Balance and checks
- Tune each stage's `scale` until it is an even fight at its ladder level. These tests must pass:
  - `test_g12_t6.py`, including "a creature is a fair fight in the band it is built for"
  - `test_g12_ladder.py`
  - `test_monster_pack.py`
  - the Depths and Halls tests
- Add `tests/test_dark_wolves.py`. It checks that:
  - the three lines and the adult's branches exist
  - the cub is a starting line
  - the shadows' INT growth beats the warriors'
  - the warriors' STR growth beats the shadows'
  - the chieftain and king summons name a real stage
  - every dungeon and wild entry resolves
- Run the full suite, then a 100-day bar check to see how often wolves are met and how often they kill.

### Open point
- Stage ids and labels: the table uses working names. Confirm the final ones.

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

## Dungeon traps: trapped chests (later)

Trapped chests were considered for the treasure chest feature and deferred. A trapped chest would cost hit points to open, and a skilled party member could disarm it. Revisit once treasure chests are in and the trap rooms have been balanced.
