# Leadership: a party limit set by the leader (phase 1 of the all-classes-playable rework)

Working spec for T45. The source is `docs/TODO.md` ("Leadership: a party limit set by the leader", Daryl's own text, not edited here); where this file differs, this file is the later decision (2026-12-30).

## Goal

Every class ends up playable: a player can create, play and recruit labour and noble characters. The order is (1) Leadership, (2) labourers and nobles join parties as companions, (3) the noble rework, (4) the labour rework, all before the balance-test milestone.

## Decisions (Daryl, 2026-12-30, over the TODO)

- Base party size is **4** (`party.base_size: 4`, `party.max_size: 10`). Limit = min(base_size + leadership, max_size). The leader counts as one member.
- Foes scale **up only, above 4**. A party of 2 to 4 meets exactly today's rooms (Daryl played parties of 3 and the challenge felt right).
- The noble ladder shifts by one in phase 3: the sizes stay as the TODO table (former noble 5, Troubadour 6, Magistrate 7, Prince/Princess/Chancellor 8, Lord Commander 8, King/Queen 10), so each leadership value is one lower than the table's (former noble +1, Troubadour +2, Magistrate +3, the heirs +4, King/Queen +6). Nothing noble is built in phase 1; a test-only skill proves the path.

## 1. The value

- `leadership(world, content, person)` in a new `src/worldgod/leadership.py`: the sum of the person's passive `effect: {leadership: n}` the way `attack` and `dodge` are summed (skills.passive_total), plus gear and enchantment effects through the same key later.
- Content validation: `leadership` is an accepted effect key and must be a whole number (a skill, an enchantment, a gear effect). Never a float, never negative.
- It never grows with level: no class grade, no `grade_rate`, no stat list. It is not a seventh core stat.
- A person's value is read at the time (a reclass or a buff ending changes it at once).

## 2. The limit and its readers

`party.limit(world, content, leader)` is the one helper. Every reader of `dungeons.max_party` moves to it; `dungeons.max_party` is removed from `config.yaml`.

| File | Use today | Player-facing text? |
|---|---|---|
| `party.py` (`problem`) | refuses a party over the limit | yes: "a party has at most N members" |
| `dungeon_choices.py` 70 | refuses a dungeon entry over the limit | yes |
| `expedition.py` 98 | `form_party` ValueError | no (engine guard; reads the limit of the leader, or `max_size` with no leader) |
| `halls.py` 310 | the Halls entry | yes |
| `recruit.py` 91, 97 | the recruit screen's size, room and max | yes |
| `people.py` 50 | the People menu's size, room and max | yes |
| `refusals.py` 386 to 402 | "a party of min to max goes in" | yes |
| `rumours.py` 43 | a rumour says how many go in | yes |
| `session.py` 1328 | the dungeon options' size block | yes |
| `help.py` 29 and `help.yaml` 73, 77 | `{max_party}` placeholder | yes: "a party of {min_party} to {max_party}" becomes the player's own limit |
| `adventuring.py` 152 | cuts a CPU group to `max_party` | no (world sim, see 4) |
| tests | `test_dungeon_loop`, `test_expeditions`, `test_g14_t33_recruit`, `test_menu_people` | |

## 3. Rules

- Only the leader invites. Joining and inviting are refused for anyone who is not a party's leader; a follower cannot invite and cannot lead a party of their own while following.
- A party over its limit (the leader's leadership fell) keeps everyone. It takes no one new until it is under the limit, and the party screen says why.
- A party dissolves when its leader dies or leaves, as now.
- The dungeon minimum stays 2, so every dungeon stays enterable.

## 4. CPU adventurer groups

`adventuring._choose_party` cuts a group of fit adventurers of one rank to a size. Before T45 that was `dungeons.max_party` (6); a 30-day sample (demo and alpha) showed every group sent is exactly 6, so the cut is binding. Now it is config: `party.cpu_group_size` (6), or with `party.cpu_follows_limit: true` the limit the strongest member's leadership gives (4 until the nobles carry leadership). **Shipped: 6, `cpu_follows_limit: false`, so no digest moves.**

Bar check, 100 in-game days on three seeds (demo, alpha, beta), cap 6 against cap 4 (the cap is the only difference; `u3/t45/bar_d.py`):

| metric | demo 6/4 | alpha 6/4 | beta 6/4 | mean 6 | mean 4 |
|---|---|---|---|---|---|
| people at day 100 | 835/822 | 908/899 | 888/913 | 877 | 878 |
| adventurers | 71/72 | 84/83 | 79/83 | 78.0 | 79.3 |
| mean adventurer level | 13.9/13.5 | 14.1/13.6 | 12.2/11.6 | 13.4 | 12.9 |
| deaths (famine included) | 118/118 | 102/101 | 119/119 | 113 | 113 |
| of them famine | 7/8 | 32/36 | 32/36 | 23.7 | 26.7 |
| rank promotions | 39/39 | 49/40 | 48/38 | 45.3 | 39.0 |
| expeditions (all cleared, both caps, every seed) | 27/31 | 29/32 | 27/32 | 27.7 | 31.7 |
| rooms cleared | 81/93 | 87/96 | 81/96 | 83 | 95 |
| coin paid by dungeons | 825/938 | 850/954 | 820/987 | 832 | 960 |
| experience from dungeons | 1312/1509 | 1382/1525 | 1330/1568 | 1342 | 1534 |
| coin in the world | 21095/21208 | 21120/21224 | 21090/21257 | 21102 | 21230 |

Reading: the cap moves very little. Population, deaths and famine are the same to within the seed spread (the deaths are the day 7 famine, not the dungeons: no CPU party wiped in any run). Cap 4 sends four more parties of four in 100 days (31.7 against 27.7 of six: the fit adventurers are spread thinner) and so pays 15% more dungeon coin and experience, but gives six fewer promotions (39 against 45; the demo seed ties at 39). The promotions favour the cap of 6 on two of three seeds, the expedition count the cap of 4 on all three. Neither is a reason to move the world sim before the nobles give CPU leaders leadership, so the cap stays 6 and the switch is one config line.

## 5. Foe scaling above 4

`dungeons.party_scaling` in config, applied at the moment a room's foes are built into fighters (`expedition.run`, for a seated party; a computer party only if `party_scaling.cpu` is true) and in a party's wild hunt (`encounters.settle`). The Depths and the Proving Halls run through `expedition.run`, so they scale too. Not the trials (solo). Foe hit points grow with the party:

- `mode: hp`: a foe has (size / 4) ** `hp_exponent` times the hit points (1.75: 2.0 times at 6, 3.4 at 8, 5.2 at 10) and gives (size / 4) ** `reward_exponent` times the experience and loot (1: each member of a larger party earns what a member of four does).
- `mode: foes`: each member above 4 adds foes cloned from the room (`extra_per_member`); a lone boss, or an elder creature, grows by `boss_hp_per_member`. Kept in code and switchable.

Bar check (`u3/t45/bar_e3.py`, per-room fights with the class-spread party of 4 repeated to size N, starter gear, a sample of the encounter and boss rooms of each rank, 16 fights each; the party level was chosen so that a party of 4 wins about 80 to 90%, since a party of 4 at the rooms' natural level wins about 100% at ranks F to D). Win share / downs per member / hit points lost, party of 4 (today) then 6, 8 and 10:

| room set, level | today at 4 | hp 1.75 at 6 | at 8 | at 10 | extra foes (1 per member, room's foe_scale) at 6, 8, 10 |
|---|---|---|---|---|---|
| B, level 8 | .78 / .24 / .30 | .75 / .26 / .31 | .77 / .25 / .29 | .76 / .26 / .30 | .97 / .11 / .17, 1.0 / .05 / .10, 1.0 / .03 / .09 |
| B, level 10 | .83 / .21 / .27 | .80 / .24 / .29 | .84 / .21 / .25 | .80 / .23 / .27 | .99 / .05 / .11, 1.0 / .02 / .07, 1.0 / .02 / .07 |
| B, level 12 | .92 / .13 / .21 | .89 / .17 / .24 | .95 / .12 / .18 | .93 / .16 / .21 | not run |
| D, level 1 | .89 / .16 / .22 | .89 / .19 / .25 | .92 / .16 / .22 | .95 / .16 / .21 | 1.0 / .02 / .06, 1.0 / .01 / .04, 1.0 / .01 / .04 |

Other exponents, same sets: 1.25 leaves a party of 8 to 10 clearly safer than 4 (win .90 to .98 at B 8 and 10), 1.5 a little safer at 8 (.84 and .93 against .78 and .83), 2.0 makes a party of 6 to 10 harder (.75 and downs .27 at B 8). Linear steps of 0.1 to 0.45 a member are safer at 8 to 10 than at 6. A stronger extra-foe table (each foe .60 hit points, .55 attack above five) swings from too easy at 6 to too hard at 10 (B 8: .83, .77, .70 with downs .21, .35, .45). So extra foes cannot hold the line with the room's own `foe_scale` (each added foe is weaker by design, so a group of nine is hardly stronger than a group of three); the exponent form does, at every size and rank measured.

## 6. UI (desktop)

- Party and recruit screens: "3 of 4", the leadership behind the limit, and why when full.
- Combat: 10 fighters a side. Checked at 1280 and 1024 with 10 cards a side and long names: nothing breaks, the page scrolls (about 2 screens at 1280, 2.6 at 1024) and the command bar stays in view, but only two or three rows of cards show at once. A compact card for a side of more than 6 is part of the build.

## 7. Tests

`tests/test_leadership.py`: a leader with 0 leadership is limited to 4; each point adds one member up to 10; a follower cannot invite; a party over its limit keeps its members but takes no one new; a party dissolves when its leader dies; leadership is a whole number and does not grow with level; a test-only skill gives it; room foes scale above 4 and not at 2 to 4; the CPU rule chosen in 4. The tests that assume 6 are updated.

## 8. Saves and digests

Config only (`party:` block replacing `dungeons.max_party`); a save carries its own content, so `saves._adopt_*` copies the block for a carried world (a format step). Digests: the player-path ones do not move; the CPU group cap moves the age digests (decided by 4).

## 9. Build log (T45, 2026-12-30)

- `leadership.py` (value, content check), `party.limit/size/standing`, `party_scaling.py`, config `party:` and `dungeons.party_scaling`, `dungeons.max_party` removed. Readers moved to `party.limit`: `dungeon_choices`, `halls`, `refusals`, `rumours`, `session` (the board's party size), `recruit`, `people`, `expedition.form_party` (the largest party, `party.max_size`), `help` (`{base_party}` and `{max_party}`), and the tests that quoted 6.
- Invite rules in `party.problem`: a follower cannot lead; a party over its limit takes no one new and may shrink; a full party says so, with the leadership. The Recruit list still lists everyone the ask would take, each ask refused with the reason (`problem(..., room=False)` for the list).
- Screens: the party window says "Party: 3 of 4 (4 + leadership 0) · room for 1 more" and, full, the reason in its empty box; the Recruit window shows "Limit 4: 4 + leadership 0" and the reason; the combat cards are compact for a side of more than 6.
- Saves: format 18 (`saves._adopt_leadership`: config `party`, `dungeons.party_scaling`, the dungeon and party Help texts).
- `leadership` is an accepted gear-effect key (`combat.GEAR_EFFECT_KEYS`), has codex wording ("lets a party they lead hold N more") and a content check (a whole number of 1 or more on a passive, a gear category or an enchantment option).
- Tests: `tests/test_leadership.py` and the updated size tests.

## 10. Phase 2: every caste is a companion and a starting class (T46, 2026-12-30)

Daryl's answers: companions are free like fighters; the create screen offers every basic class; the guild-hall roster lists fighters only; the worker pipeline moves forward (phase 4 part, T47).

- **Config:** `new_game.start_castes: [combat, laborer, noble]` (which castes' basic classes the create screen offers: 12 combat, 1 labourer, 14 noble, 27 in all, the faith nobles included) and `companions.castes: [combat, laborer, noble]` (which castes may be asked along, enter a dungeon in a party, and be formed into one). `party.problem` and `expedition.form_party` read the list instead of "is not a fighter".
- **Asking:** free, no fee and no willingness roll, for every listed caste. A labourer or noble follows as a CPU member with their own skills and gear; the death chance reads their class changes, not their caste.
- **Party rank** (`ranks.party_rank`) counts fighters only; a party of non-combat people only uses its leader's rank. A non-combat leader may enter a dungeon with the people they bring.
- **Roster:** `knowledge.known_people` lists fighters at the guild hall (the hall roster); a labourer or noble is listed once met, or standing with the player. The Recruit list gives every row a caste label and shows filter chips (Everyone, Fighters, Laborers, Nobles with counts) when more than one caste is present; the party window labels each member.
- **Create screen:** grouped caste, then family, then class (Combat open by default). The hint says the other castes exist. The villager has no skills yet (the labour rework gives them); its card shows no skills box.
- **Saves:** format 19 (`saves._adopt_castes` copies both config keys; `combat`-only fallback).
- **Tests:** `tests/test_castes.py` (11), and the starter-count tests updated to 27.
