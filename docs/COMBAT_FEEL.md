# Combat feel (Daryl, 2026-12-11)

Goal: a 30-minute playtest should be fun. Fights must be followable and feel like fights, in dungeons and in the wild.

## Decided: all defaults

Presentation only. Outcomes and digests must not move.
1. Structured fight events: actor, action, targets, result (damage, miss, dodge, critical, status, fall, heal), and hit points after. These are recorded next to the current text log.
2. Line-up before anyone moves: both sides with name, level, condition and turn order, then a short pause.
3. The current actor is highlighted in the turn strip and on their box.
4. An action card for each action ("Rusar uses Power Strike on the Cave Spider: 7 damage, critical"), with a number on the target and the bar dropping, then a pause before the next actor.
5. A running combat log beside the fight, grouped by round, coloured by side, with the player's own actions marked.
6. Pacing: a timer at normal speed (slow, normal and fast as a setting), Next or Space to step, and Skip to my turn.
7. Status effects shown on each fighter with the turns left.
8. Moments: critical hits, a fall and victory or retreat get a stronger beat. Reduced motion is respected.
9. The player's turn: hit chance and rough damage per ability against the chosen target; the target's hit points and status on hover; the reason an ability is unusable.
10. A round summary line ("Round 2: you dealt 14, took 6").
11. A fight conclusion screen (Step C): damage dealt, taken and healed per fighter, who finished each foe, experience, loot, gold and level-ups.
12. Wild fights use the same fight screen, with an opening scene line, the monster's look, and a choice to fight or slip away.

Gameplay. These move digests, so re-pin each with a reason.
13. A Defend action: less damage taken this turn, plus a little mana.
14. Using an item in a fight (a healing potion) on the player's turn.
15. Then enemy intent: strong foes telegraph their next move.

## Order

1. Audit the fight flow (dungeon and wild) and add structured events, with no outcome change.
2. A mockup for Daryl.
3. Build the presentation and play it for real.
4. Defend and items, then intent.

## Step 1 done (Thane, 2026-12-11): audit, structured events, pacing

### Audit: how a fight reaches the page

- One fight engine for both. A dungeon room (`expedition.py`) and a wild fight (`encounters.settle`, for a hunt or a road meeting) both call
  `combat.fight(live=..., controllers=seated_controllers(...))`. The wild flow does not skip the seat. The fight runs on the beat's worker thread; on the
  player's turn `_seat_turn` fills `seat.view` and `seat.choose` blocks. Every other fighter's turn (a foe, a companion) is resolved by the CPU inside
  `fight()` in microseconds, with no pause (`live["pace"]` exists only for the old tester in play_server.py; session fights never set it).
- What the page sees: `screen_combat.js` polls `/api/combat/state` (400 ms in a fight) and gets something only while `seat.view` is set, that is on the
  player's own turn. Foe turns arrive as text lines in bulk, `combat_act`'s `events` (the log lines since the answer), and as already-lowered bars in the next
  turn's `fighters`. Nothing says who acted, on whom, or for how much, apart from the sentence in the log.
- Why a wild fight reads as "stuff happening": (1) it begins with no scene. "X finds a wandering spirit" and the creature's warning are written to the
  world's events when the fight starts, but the page shows the beat's events only after the beat ends, so after the fight; a dungeon room at least has the room
  question (Fight or Retreat). (2) The representative is stood down to the hunter's level on purpose: one foe, 18 hit points against 32, two player turns, about
  30 ms of server time. (3) The foe's whole turn is resolved between the player's answer and the next view, so there is nothing to watch. (4) The fight screen
  is dropped as soon as the seat stops waiting; the log is cleared and the loot comes as a toast. So it is the page and the missing presentation, not the engine
  and not a skipped seat. The dungeon has the same gaps, hidden by more foes and a room prompt.

### Structured events (`combat._Tape`)

`fight()` writes `live["events"]` next to `live["log"]` (only when it is given a live dict, so bulk simulations pay nothing). It reads the fight and draws no random
number: a recorded fight is the same fight (tests/test_combat_events.py checks result, log and the random stream over 40 seeds). Each event has `seq` (its place,
from 0) and `round` (0 before the first).

- `lineup` {fighters: [{key, name, side, level, hp, max_hp, mp, mp_max, order, power, status}]}, before anyone moves.
- `round_start` {order: [keys]}, `round_end` {damage: {party, foes}}.
- `turn` {actor, name, side, action, id, label, targets: [{key, name, side, result, amount, crit?, guarded_for?, fell?, healed?, statuses?, hp_after, max_hp,
  status_after}], mp_after, actor_after}. action: blow, ability, brace, potion, retreat, retreat_failed (rooted), flee_failed (a player's try to retreat did not get away: `id` and `label` name the foe that cut it off; the turn is spent; docs/LABYRINTHS.md 4g), stunned, afraid. result: hit, crit, miss, dodge, heal, status.
  `fell` marks the blow that took a fighter down; `guarded_for` is who the blow was aimed at when a guard took it; `statuses` are the ones the action put on.
- `tick` {actor, status, amount, heal, hp_after, max_hp, fell}, damage over time or regeneration at the start of a turn.
- `end` {winner, rounds}.

`GET /api/combat/state?player=p1&since=N&fight=F` adds `events` (after seq N), `cursor` (send it back as `since`), `fight` (which fight they belong to; a stale
number replays from the top) and `events_over`. Without `since` the answer is as before. The events outlive the turn: the seat keeps the last fight's, so the page
can fetch the last blow and the `end` after the fight is over. A foe's numbers are not sent (condition and fraction instead; in the line-up its `look` next to your own
fighter, no level, no power); your own side's are. The god's view gets everything.

### Pacing: recommendation

The page queues. It fetches events by cursor and plays them at its own pace (timer, Next, Skip to my turn); the command window opens when the queue is empty, and the
bars and statuses are driven by the events' `hp_after` / `status_after`, not by the turn view, while it plays. The server stays as it is. Holding the player's turn until
the page acknowledges would tie the engine's thread to animation speed, needs an ack call and a timeout for a closed page, and makes tests and automated play slow or
special-cased, for no gain that a queue does not give.

## Step 3 done (Thane, 2026-12-11): the fight screen on the real page

- Engine: a foe now has a `level` (a dungeon room's from its rank, a wild one's from the monster); the page's look of it is the level, or `far_above` (a skull) when it is
  far beyond the player's. The turn view carries `estimates.blow` per foe and, per ability, `estimate`, `heal` and `reason` (why it cannot be used now), worked out by
  `combat.strike_estimate` with no rng: the real hit chance and a rough damage range against the chosen target. The line-up event carries `kind` (wild or room),
  `where` and `scene` (the world events that announced a wild fight, shown on the opening card and at the top of the log); `end` carries the room's `loot`.
- Page (`screen_combat.js`, `screen_combat_tip.js`, `index.html`, `player.css`): it queues events and plays them (line-up, actor highlight and action card, floating
  numbers, bars and chips from `hp_after` / `status_after`, a log by round, a round summary, a recap). Pause, Next or Space, Skip to my turn, and a Slow / Normal / Fast timer
  saved in the settings. The command window opens only when the queue is empty. The popover is beside the fighter on a desktop and a bottom sheet at 760 px and below.
  The screen stays up until the recap is closed (loot is in the recap, not a toast). A wild fight opens on its scene, the monster's look and level or skull, and a Fight button.
- Not in this step: Slip away before a wild fight (it would be a new mechanic; the Retreat in the fight is the existing one), Defend as new mechanics and the mockup's
  "coming" rows (Brace and the potion row that already work are kept).

## Next (Daryl, 2026-12-11): all approved, in this order
4. Remove stat requirements from skills and classes. Skills unlock by class and level only. Basic classes have no requirement. Advanced and epic classes need only a prerequisite class level. Special classes keep their own rules. Also remove the "Nothing happened to your character in this beat" log line.
5. Enemy intent: strong foes telegraph their next move, so Brace becomes a real choice.
6. Several foes per dungeon room.
Then the 30-minute G8 playtest.

## Step 4 done (Thane, 2026-12-11): no stat requirements on skills or classes

- **The rule, built:** a skill is learned by class and level (a skill that names another skill first, `requires_skills`, still waits for it). Basic classes have no
  requirement. Advanced and epic classes keep their `prerequisites.level` (the character level) and `prerequisites.classes` (a level reached in another class), and
  lose `stats`. Special classes are unchanged (proclamation only). `content.validate_content` now refuses a `requires:` on a skill or `stats` in a prerequisite.
- **Audit, every place a stat gated:** `skills.learnable` (also what `learn`, level-up and creation call), `skilltree._why_locked` and the tree node's `requires` (and the two
  pages that printed it), `progression.prerequisites_met` and `prerequisite_gaps` (the class change: the player's "Learn a class" service and refusals, the trainer's
  `train_with` action in `rules.requirements_met`, the lesson shift in `activities.py`, the guild's training of CPU survivors in `adventuring.train`, the builder's
  class list and creation's class sequence), `creation.starting_cards` (`sure`), the codex pages and the designer's two stat tables. Not gates: spells (by line and
  tier), abilities.yaml (no requirements), actives (they come from skills). Monster evolution stages still ask for stats; they are not skills or classes.
- **Content:** 673 `requires:` blocks removed from skills.yaml (670 with stats, 3 empty); 43 `stats:` removed from class prerequisites. `content_staging/` is an
  old staging copy and was not touched.
- **Cards:** `sure` is dropped from the creation cards (and "may not unlock yet" from the page): a new character has every skill their class and level allow.
- **Log:** "Nothing happened to your character in this beat: N" is gone; an empty beat shows a muted "Quiet." under the log's title.
- **Digests:** 30-cycle playtest `e49d315290805e39` unchanged (it hashes the player's input log and the overview). The 30-beat age (the `EXPECTED_PYPY_312` pin)
  `97accb748e413b08` -> `1dde70faf71cfeb0`, and the scripted dungeon `d65dfd0ce71abec0` (CPython) / `2130689a660d9b74` (PyPy) -> `e7b08f486dbb6f41` on both
  interpreters (the run still clears at beat 792). Reason, found by changing the skills alone with the old class rules (same two digests): everyone is now built with
  the skills their class and level allow, so the world differs from beat 0 (e.g. every martial fighter has Fortitude, +5% defence and flat armour); the class change
  rule did not move either digest. Re-pinned once.
- **100-day bar (alpha, beta, gamma; before -> after):** population at day 100 532 -> 538, 557 -> 527, 528 -> 527; deaths over 100 days 928 -> 922, 982 -> 1034, 990 -> 990;
  famine events 400 -> 400, 400 -> 400, 398 -> 400; crown treasury at day 100 0.9 -> 0.5, 0.9 -> 0.5, 0.6 -> 0.3 (mean over the run 2973 -> 2973, 2937 -> 2907, 2920 -> 2906).
  The worst day's deaths rose from 76-83 to 88-91. No big regression; the shape (a crash in population around days 50 to 75, a crown treasury near zero at the end) is the same
  before and after, so it is not this change's.

## Step 5 done (Thane, 2026-12-11): strong foes telegraph their next move

- **Which foes telegraph** (`why_said` in `combat.fight`): a boss (the dungeon room is a `boss` room; `Combatant.boss`), a foe far above the party (`knowledge.far_beyond`, power at least 4x
  the strongest enemy), or a foe whose chosen move is a damage ability worth at least `combat.intent.big_ability` (1.5) times its own blow. Dungeon rooms are one foe with blows only, so there
  the rule is boss or far-above; wild monsters with abilities add the third case. Every foe still pre-decides; only these say it.
- **How it is decided:** a foe (side `foes`, no controller) chooses its next move at the end of its own turn, and once before round 1. The rng is drawn there and nowhere else for a foe's target
  and ability. On its turn it carries that plan out if `holds` is still true (target standing, ability still usable), otherwise it re-decides. A turn lost (petrify, freeze, shock, charm, asleep) drops the plan
  (the page shows "interrupted"); fear narrows it to an attack or a brace (T53) and it plans again after the turn. The party's CPU fighters are unchanged. Event: `intent` (`actor`, `action`, `id`, `label`, `targets`, `why`, `estimates` with the braced figure).
- **On the page:** a red "NEXT MOVE" action card ("Skeleton Knight rears back to strike Tess."), a log line with the estimate, a "NEXT BLOW -> TESS" chip on the foe's box, an "AIMED AT" tag and
  outline on the targeted fighter, a "Coming at you" row in the Brace tooltip (and the phone bottom sheet), and the Brace row notes the braced figure. Reduced motion shortens the dwell, nothing else.
- **Brace:** `defend_share: 0.5`, so Brace halves the telegraphed hit exactly (a constant-roll test asserts a ratio of 0.5). It lasts until your next turn start, so it covers a foe acting before you again.
  The shield soaks first and the guard takes an aimed blow, as before.
- **Digests:** 30-cycle playtest `e49d315290805e39` unchanged; the 30-beat age `1dde70faf71cfeb0` unchanged (`EXPECTED_PYPY_312` still right, no re-pin). The scripted dungeon
  `e7b08f486dbb6f41` -> `09c1c915579ff715`, identical on CPython and PyPy, still cleared at beat 792. Reason: the foe's target draw moved from the start of its turn to the end of
  its previous one (and before round 1), so every later draw in that fight shifts. The dungeon digest is recorded here, not pinned in a test.
- **100-day bar (alpha, beta, gamma):** the rows and summaries are identical to Step 4 (population 538 / 527 / 527, deaths 922 / 1034 / 990, famine 400 each, realm score -46.4 / 58.1 / -44.6).
  Not a skipped run: the world sim fights rarely (4 `combat.fight` calls in the first 12 days on alpha) and none of them moved a death count. Bulk balance is not moved; the foe's choice is the same
  kind of draw taken one turn earlier, and the target distribution is unchanged.
- **Tests:** `tests/test_enemy_intent.py` (12). Full suite under PyPy: 1896 passed, 26 skipped.

## Step 6 done (Thane, 2026-12-11): several foes to a dungeon room

- **How many** (`dungeons.foes` in config.yaml, `dungeon.add_foes`): a monster room (and a castle's guard rooms) holds its own monster plus `[fewest, most]` more by the dungeon's rank: F 0-1, E 0-2,
  D 1-2, C 1-3, B 1-3, A 2-3. A boss room holds the boss plus a retinue: F 1, E 1-2, D 1-2, C 2-3, B 2-3, A 2-4. So a rank F dungeon has two-foe boss rooms, and a rank A room can hold five.
- **Which**: each add is the room's monster again or, with `mixed_chance` (0.5), a different monster of the theme's `room_monsters` (a theme with one monster cannot mix). A boss's retinue comes from the
  theme's `boss_adds` if it has one, else its room monsters (no theme sets `boss_adds` yet). The extras are drawn from their own random stream, so the layout of every dungeon (which rooms, which monster) is
  unchanged; only the extra foes are new.
- **Names** (`dungeon.foe_names`): each foe is capitalised and two of a kind get letters: "Skeleton A", "Skeleton B", "Ghoul"; the boss keeps its name. Keys are `<room>-foe`, `<room>-foe-2`, ... and
  only the room's own monster can be the boss (the "boss" telegraph and the boss flag follow it). The room's fight question now names all of them ("Skeleton Knight, Skeleton and Ghoul: Fight or retreat?"),
  and a room record's fight has `foes` as well as `foe`.
- **Scaling** (`foe_scale`, `boss_foe_scale`, keyed by the number of foes in the room, as quoted strings so the studio's settings page can address them): each foe is weaker than a lone monster. Ordinary
  foes (and a retinue) at 2 / 3 / 4 / 5 foes have 62 / 46 / 36 / 30% of the hit points and 62 / 43 / 33 / 26% of the attack; the boss with a retinue keeps 85 / 75 / 65 / 60% of its hit points and 80 / 70 / 60 / 55% of its attack.
  Armour stays the monster's own.
- **Rewards**: every foe that falls pays its experience to the fighters still standing and leaves its loot. An ordinary foe's experience and loot is 50 / 34 / 27 / 22% of a lone monster's at 2 / 3 / 4 / 5 foes
  (so a room pays about 1.0 to 1.1 times what it did, not 3 times); the boss keeps all its experience and loot and its retinue's comes on top; castle guards all carry the doubled loot. Loot can be a fraction of
  an item (the party's stash already held fractions).
- **Balance, measured** (`sandbox`-style trials: a party of four, one world per setup, 80 runs each, levels F 1-3, E 3-5, D 8-12, C 16-22, two themes, camp kit, no potions; before -> after): clear 93% -> 93%, wipe 4% -> 4%,
  retreat 3% -> 3%, deaths per run 0.27 -> 0.24, downed 0.81 -> 0.71. By rank: E 99 -> 99, D 86 -> 89, C 86 -> 85 (wipes 14 -> 15). Ranks B and A at levels 30-50 without mythril (40 runs, 10 setups): clear 98% -> 96%, wipe 2% -> 5%, deaths 0.23 -> 0.26 (a little harder at the top, inside the noise of 400 runs).
  Experience per run is about 10% higher (more foes fall for the same rate of winning). The first guess (foes at 65 / 50 / 42% with no allowance for the focus-fire that kills them one by one) lowered
  the rank C clear rate from 87% to 50%; the shares above are what brought it back.
- **100-day bar** (alpha, beta, gamma; before -> after, deterministic, same rows as Step 5): population at day 100 538 -> 556, 527 -> 580, 527 -> 529; deaths 922 -> 967, 1034 -> 1008, 990 -> 990; famine 400 each; crown treasury mean 2973 -> 2971,
  2907 -> 2919, 2906 -> 2906. The world's own parties only run rank F dungeons in 100 days (12 to 19 runs a seed), and every one is cleared with no deaths before and after; what moves is how much experience those runs pay, so the
  population drifts a little (a noise-sized change, one seed unmoved). The harder ranks are covered by the trials above, not by the bar.
- **Page**: the line-up, target chips, intent chips and "aimed at" marks already handled several foes. One bug found by playing three foes at 375: five fighters made the turn-order strip wider than the phone and the
  whole page scrolled sideways (the view's grid item had no `min-width: 0`); the strip now scrolls inside itself. That also fixed four or more fighters in any fight.
- **Digests**: 30-cycle playtest `e49d315290805e39` and the 30-beat age `1dde70faf71cfeb0` unchanged. The scripted dungeon `09c1c915579ff715` -> `6d1801766da4b3d5` on CPython and PyPy alike, still cleared at beat 792
  (the first room now holds more foes, so the fight and the run's xp differ). The dungeon digest is now pinned by `test_long_run_scripted_dungeon_digest_matches` in tests/test_determinism_pypy.py (RUN_SLOW=1).
- **Tests**: `tests/test_dungeon_foes.py` (21), and `test_a_dungeon_monster_gives_experience_scaled_by_strength` now allows for a share. Not built: wild encounters (still one foe), and the field guide writes up
  each foe's kind once.

## Daryl's decisions (2026-12-11, after step 6)
- **Class gates:** an advanced class needs a minimum level in a specific basic class. An epic class needs a minimum level in a specific advanced class. Gate by class level only, with no separate character-level minimum. Special classes keep their own rules.
- **Wild groups:** wild encounters have a varying number of monsters, always from one family at a time.

## Step A done (Thane, 2026-12-12): class gates are a class level, nothing else

- **Audit** (classes.yaml, 43 advanced and epic classes that are not special): every one already named exactly one prerequisite class of the right tier (basic for advanced, advanced for epic), so nothing was
  invented. What was wrong was the second gate: each also carried a character-level minimum (`prerequisites.level`), and the class level beside it was a different, smaller number.
- **Rule** (decided with the data, not invented): the one prerequisite class now carries the level, `N = max(old class level, old character level)`. "The level you used to need as a character is now needed in
  that class." `prerequisites.level` is gone from all 43 and is a content error. The royal classes (prince, princess, king, queen) are `special` and keep the proclamation rule; the brood classes have no tier.
- **The levels** (old character level / old class level -> new class level): tailor 6/5 -> 6; spellblade 7/2 -> 7; runesmith, ward knight (warder), illusionist, spellbinder (enchanter), troubadour (bard), spymaster (courtier),
  magistrate (steward), high priest (priest), inquisitor (preacher), evangelist (missionary) 7/6 -> 7; warlock (conjurer) 8/2 -> 8; blademaster (swordsman) 8/1 -> 8; halberdier (pikeman) 8/6 -> 8; shadowstalker (skirmisher) 8/3 -> 8;
  blacksmith (villager) 9/8 -> 9; fencing master (duelist) 10/6 -> 10; juggernaut (brawler) 12/3 -> 12; marauder (reaver) 12/8 -> 12; shieldwall (sentinel) 12/8 -> 12; hunter (villager) 12/11 -> 12; farmer (villager) 18/17 -> 18;
  innkeeper (villager) 20/19 -> 20; healer (villager) 21/20 -> 21. Every epic is 25 in its advanced class (it was 25 as a character and 20 to 24 in the class), so an epic now takes a character who reached level 25 as, for
  example, a blademaster. Edit the one `classes: {x: N}` line in classes.yaml to change any of them.
- **Where it applies**: `progression.prerequisites_met` (no character-level check) and `prerequisite_gaps`, which every path reads: a player's "Learn a class" refusal ("needs Swordsman level 10 (you have 6)", and the row in
  `missing` carries the class, the level needed and the level reached), the trainer's lesson, the guild's CPU training, and the codex's unlock tree. The studio's class designer drops its "Level needed" box and asks for one class below.
- **validate_content** now checks: no `prerequisites.level`; an advanced or epic class (not special) has exactly one prerequisite class; it is of the tier below; its level is a whole number of 1 or more.
- **Measured** (before -> after): the 30-cycle playtest `e49d315290805e39`, the 30-beat age `1dde70faf71cfeb0` and the scripted dungeon `6d1801766da4b3d5` are all unchanged (nobody in those runs changes class). The 100-day bar
  (alpha, beta, gamma) is identical row for row: population 556 / 580 / 529, deaths 967 / 1008 / 990, famine 400, realm score 59.0 / 59.0 / -44.6. CPU class changes in 100 days are identical too (alpha 70, beta 65, gamma 81): 54 / 52 / 67
  basic, 16 / 13 / 14 royal (prince); no CPU takes a non-special advanced or epic class before or after, because the world's own people only change class into basic classes and the prince in 100 days. The gate could not show up
  there, so I also counted who is eligible: in a fresh world of 652 people, 36 qualify for some advanced or epic class (warlord of blades 10, magistrate 8, ...) with the old rules and the same 36 with the new ones, on all three seeds.
  What does change is a character who changed class on the way: a swordsman who left at level 3 for another class and is now character level 10 used to qualify for blademaster (swordsman 1, character 8);
  now blademaster needs swordsman level 8, which they never reached. A straight climb (swordsman to level 8, then blademaster) is unchanged.
- **Tests**: `tests/test_class_gates.py` (new, 15), and the prerequisite, progression, villager, arcane, codex, legacy and no-stat-gate tests now read the levels from content or use the new refusal text.

## Step B done (Thane, 2026-12-12): wild groups

- **How many** (`wild.hunt.group` in config.yaml, `wild.group_of`): the creature the hunt draws may have company, by the band it is met in (the danger of the area): near 0-1 more, mid 0-2, far 1-3
  (a group of about 1.5, 2.5 and 3.0 on average). Until the hunter is past `newbie_levels` it is at most `newbie_max_adds` (1) more. An elder (a creature that springs a surprise) always stands alone.
- **Which**: every add is from the lead's family, among the kinds the hunter is ready for in that band (`ready_kinds`); each add is the lead's kind again or, with `mixed_chance` (0.4), another kind of the family where there is one,
  and each is stood down to the hunter's level as the lead is. The adds are drawn after everything else in `representative`, so which creature, what warning and what surprise are unchanged for any seed.
- **Names**: two of a kind get letters ("Wisp A", "Wisp B", "Wisp C"; a lone creature keeps its name), keys are `wild`, `wild-2`, ... The opening card says "Tess finds a group of 3: Wisp A, Wisp B and Wisp C." and lists each with
  its level and how it looks beside the hunter; a lone creature still reads "Tess finds a wisp." The fight log, line-up, target chips, intent chips and the recap use the same names, and the recap reads "brings down the group".
- **Scaling** (`foe_scale`, keyed by group size as quoted strings): each creature of 2 / 3 / 4 has 62 / 46 / 36% of a lone one's hit points and 56 / 39 / 30% of its attack (and so of its ability power); it pays 50 / 34 / 27%
  of the experience and drops. Armour is its own. Wild attacks are rarer and softer than a dungeon room's, which is why the attack shares sit below the dungeon's.
- **The field guide** learns each different member of a group once.
- **Balance, measured** (CPU-played hunts, a hunter of the matching level in four classes at six levels, alone or with one companion, 200 trials a setup, 9600 fights each side; before -> after): win rate 98% -> 98% (alone 96% -> 96%,
  with a companion 100% -> 100%), hit points left after a win 91% -> 89%, rounds a fight lasts 2.7 -> 3.9, creatures a fight 1.00 -> 2.09, experience per win 11.9 -> 12.2. By level: 1-5 100% -> 100%, 8-12 96% -> 95%, 18 97% -> 98%.
  My first scales cost 8 points of win rate (90% against 98%) because a creature's ability power was not scaled with its attack; scaling that too and trimming the attack shares brought it back.
- **100-day bar** (alpha, beta, gamma): identical to Step A: nobody in the world sim hunts (hunts are a player activity), so the bar cannot move by construction. Checked: population 556 / 580 / 529 and deaths 967 / 1008 / 990 again.
- **Digests**: the 30-cycle playtest `e49d315290805e39`, the 30-beat age `1dde70faf71cfeb0` and the scripted dungeon `6d1801766da4b3d5` are unchanged on PyPy (RUN_SLOW pins pass); none of them hunts, so no pin moved.
- **Page**: played a real hunt that met a group of three at 1280 and 375 (the near band forced to 2 more for the test): the opening card lists the three, the line-up, target chips and intent chips name them and the fight
  recap works; no console errors and no sideways scroll at 375.
- **Tests**: `tests/test_wild_groups.py` (17): counts by band, the newbie cap, far beats near, elders alone, one family and ready kinds only, determinism, a lone creature unchanged, weaker and distinctly named, mixed names,
  the weights, rewards, the opening and the settle text, the bestiary.

## Step C done (Thane, 2026-12-12): a VS screen to open every fight and a battle-stats screen to close it

- **VS screen** (screen_combat.js `drawOpening`, `#fxOpen`): every fight the player is in, dungeon room or wild, opens on it once the line-up arrives. Your side on the left, the foes on the right, a VS mark between, one box each
  (Wisp A, Wisp B, Wisp C get a box apiece): name, rank and level, and for a foe how it looks beside you. A foe far beyond you shows the skull for its level and no rank at all (the server leaves both out of the line-up,
  `knowledge.combat_events_for_player`, so they are not on the page to find). Your own fighter is listed first and tagged You. A wild fight's System lines sit above in amber (the window is `hot alert` then; a room's fight is blue
  all through, amber stays the System's). On a phone (760px and under) the sides stack with the mark between them. The Fight button takes focus; Enter or Space presses it. This replaces the wild-only opening card and the two-column
  line-up card (the action card now says only "A, B against C, D" and the turn order, and the line-up's pause is shorter), so a fight is introduced once.
- **Rank** is new in the line-up (`rank` on each fighter): an adventurer's guild rank, a dungeon monster's dungeon rank, a wild creature's rating. `Combatant.rank` is display only (nothing in the rules reads it).
- **Conclusion** (`combat.outro_of`, `#fxOutro`): `/api/combat/state` carries an `outro` block once the fight's `end` event is in, worked out on the server from the tape: `result` (victory, defeat or fled), `rounds`, and for each of the
  player's side `dealt` (what its hits and crits landed on foes), `taken` (what landed on it, with burning and bleeding), `healed` (what its actions restored to anyone, itself included; regeneration is not counted), `fell`, who it
  `finished` and what it earned; then `xp`, `coin`, `items` (label and quantity) and `levels` for the player. The page adds up nothing. It shows the screen when the last event has played, at once after Skip, with the fight's log below it.
  The old recap (the damage table, the loot list, and the news lines that repeated the loot) is folded into it and gone. Close is now Continue, focused.
- **What the fight paid** is written by whoever settled it (`combat.set_rewards`): a hunt (`encounters.settle`) says what each of the party earned (paid at the end of the beat) and what it found; a dungeon room's fight
  (`expedition.run`) says the experience its kills earned each member, the boss room's coin share, and the levels the run's experience so far will reach (flagged "paid when the run ends", because a run pays it only to those who come
  out). Until the caller has said, `outro.pending` is true and the page waits (a few polls) before drawing, so nothing moves under the player. A fight whose caller never promised rewards (the combat tester) is never waited on.
- **Page checks** (1280 and 375): a three-foe dungeon room and a three-wisp hunt, played to the end through the real page with the keyboard (Enter on the VS screen, Space on Continue): 0 console errors, no sideways scroll, the outro's box
  the same size when drawn and 900 ms later (no shift). Patched payloads for a defeat with 0 xp and no items, a long-named fighter and six long item labels, and two levels gained also draw cleanly at both widths.
- **Digests**: unchanged (display only), see the numbers below.
- **Tests**: `tests/test_fight_outro.py` (12): the totals checked against the tape's round totals and the result's own hit points, healing against the heals on the tape, kills against `result.fallen`, items against `result.loot`, the
  levels against the experience curve, a hunt's `outro` against the experience the character actually received, a dungeon room's fights through a real run (experience, loot, boss coin, a wiped party), and the ranks in the line-up (a far foe's is hidden).

## Step D done (Thane, 2026-12-12): the class tree where a class is picked
- **Helper** (`progression.class_tree(content, cls_name, person=None, world=None)`, with `class_children` and `class_root`): the basic class a class grows from, the advanced classes that name it as their prerequisite class, and the epic
  classes each of those names. It reads the content's `prerequisites.classes` and nothing else, so it is no second gate. Each node is `id, label, tier, description, needs` (`[{class, level, text: "Swordsman 8"}]`), `requires`
  (what the codex would say, in words) and `children`, ordered by the level asked, then name. Given a person and world each node also has `current`, `qualifies` (`prerequisites_met` says yes and it is not the class they are in) and
  `gaps` (the labels from `prerequisite_gaps`). The result is `{root, target, advanced, nodes}`. Royal (special) classes are granted by proclamation, are nobody's branch and never appear; a royal class's own tree is just itself.
  Any class (advanced or epic too) gets the tree it grows in, with `target` set to it so the page opens on it.
- **Where it shows**: the creation card (`starting_cards` puts a `tree` on each class card; the page draws each beside its own card, see the follow-up below; title "Where Swordsman leads"), and the lesson card and the realm's class offer (`preview` carries
  a `tree` for the player; title "Where Blademaster sits", with the player's own class marked "You are here", classes they can take now marked "Ready", and what they lack in the details). `screen_class_tree.js` draws it for both.
- **Discovery rule applied: none hides a class.** The codex is a static page listing every class, the creation cards and `class_info` show them all, `content/classes.yaml` has no hidden or secret flag, and G6 decision 7 says other
  classes' skill trees stay visible to everyone. So the tree shows every class and nothing is "???". (The game only gates discovery for foes, dungeons and regions.) If a class ever gains a hidden flag, the helper is the one place
  to turn its node into "???" plus its requirement.
- **Page**: an ARIA tree (`role=tree`, roving tabindex): Up/Down/Home/End move; Right opens a branch or goes into it, Left closes it or goes to the parent; Enter or Space (or a click) shows the details panel (description, what it needs
  in words, what you lack or "You qualify now", what it leads to; announced politely). A basic class with no advanced class shows "No advanced paths yet." Trees over 8 nodes (Villager has 13) fold each advanced class's epics behind a
  "Show N epic" button, except on the path to the target or the current class. Connector lines are CSS; blue marks structure and your class, green "Ready", amber stays the System's.
- **Page checks** (1280 and 375, Playwright, 0 console errors, no sideways scroll): the creation card (default, switching class, keyboard walk, villager with its epics folded, herald empty, blademaster rooted at swordsman) and the offer
  dialog for a level 10 swordsman offered Blademaster and Warlord of Blades (current class marked, Blademaster "Ready", Warlord's gap "Blademaster level 25 (you have 0)"). Focus rings are visible on rows.
- **Tests**: `tests/test_class_tree.py` (14): every basic class against the content (children are exactly the classes that name it, epics under advanced, needs text and levels, node count), the empty case, the widest branch
  (Villager), advanced and epic targets, every advanced and epic class in exactly one tree, no royal class in any, plain JSON, and the player flags against `prerequisites_met` and `prerequisite_gaps` across four situations.
- **Digests**: unchanged (display only).

### Step D follow-up (Thane, 2026-12-12): each class's tree sits beside its card, and four nits
- **Placement.** On the creation card every class now has its tree drawn once, in place: a `.class-row` is the card plus its own `.class-tree`, side by side on desktop and the tree directly under its card at 760px and under. Nothing
  is drawn on pick, so picking a class moves nothing and scrolls nothing (checked: scroll position, the row below and every row's height are the same before and after a click). Each tree keeps the full ARIA tree keyboard model.
  `WG.classTree.mount(el, tree, {detailOnSelect: true})` keeps the details panel shut and nothing marked selected until a node is chosen, and the panel then opens in place under that tree. The offer and lesson dialog has a single
  tree under its text, so it has no such problem and is unchanged. Trade-off: ten trees are ten Tab stops between the radio and the Create button (arrow keys still move the radio).
- **Title case.** `names.title_case` ("Warlord of Blades", "Queen's Guard"; small words lower case after the first word) replaces `.replace("_", " ").title()` everywhere a class, family, theme, trainer, master, stage or line
  name is formatted (`progression.class_label`, the codex, creation, session, skilltree, offers, builder, retirees, designer export, monster builder, monsters, topomap, expedition), and the page's `WG.pretty` does the same. The
  stored sample world in `content/world.yaml` still has old "Warlord Of Blades 46 of Ashford" names in it; it is data, not formatted at run time.
- **Outro quantities.** XP and gold show as whole numbers (a little is "<1"); loot lines read "1 gem", "4 iron", "2 brood parts": a whole number of at least 1, and a one is singular for a raw resource's lower-case id (a made
  item's capitalised label is left as it is). Display only: `outro_of` still sends the fractions and the sim is untouched.
- **Fight log.** The round header is sticky; its background was translucent, so the rows scrolling under it showed through the text. It is now opaque (the same tint over the panel colour) with a rule under it.

## Step E done (Thane, 2026-12-12): possessives, fresh parties, dungeon layout rules, boss mutations
- **Possessive apostrophes.** 59 `label:` lines in `content/skills.yaml` and `content/monsters.yaml` and the 18 matching `used <name> on {target}` lines in `content/actions.yaml` now read "Swordsman's Drill", "Duellist's Poise",
  "Warder's Vigil", "Brawler's Shove", "Reaver's Rush", "Queen's Mercy", "Blade's Edge", "Shadow Lord's Veil", "Princess's Duty" and so on. Only display text changed: every key and id (`swordsmans_drill`, `brawlers_shove`) is as it
  was, and `validate_content` is clean. A sweep of every label, name and adjective in `content/` for a word ending in s before a noun, and of descriptions for the same words, found no others.
- **Rest.** A safe room offers nothing to a party that is at full hit points and mana (`expedition.party_is_fresh`): no question to the seat, no camp kit used up (the CPU path used to spend one at full health, and now does not), the room
  is cleared, and the log says "Everyone is fresh, so there is nothing to rest from." The run record's room has `camp: {choice: "none", kit_used: false, fresh: true}`, `outcome: "fresh"`.
- **Layout rules** (`dungeon._keep_the_rules`, config `dungeons.min_fights: 3`, `max_camps: 2`): a layout that breaks a rule has rooms turned into encounters (the room just before the first safe room, then traps, treasure, safe
  rooms, until there are 3 fights; surplus safe rooms become treasure) from a random stream of its own, so a layout that already kept the rules is exactly the layout it was. A dungeon has at least 3 rooms. `validate_content`
  checks the two numbers and the boss's mutation families. Cost: a three-room dungeon (rank F, and half of rank E) is now two fights and the boss with no safe room.
- **Boss mutations.** A mutation system already existed (`content/mutations.yaml`: 94 body parts with slot, tier, passive effects and triggered statuses, grown by brood monsters and wild elders), so it is reused. A boss's
  dungeon draws `dungeons.boss_mutations.count` (2 to 3) parts, one to a body slot, tiers 1 and 2, from the families its theme names (`mutation_families` on the boss in `dungeons.yaml`: undead and brood for the crypt, bug and brood
  for the hollows, brood for Maw's lair) on a stream of its own (`Room.mutations`, ids). `combat.mutate` applies them as `combatant_of_person` would: armour, dodge, critical chance and damage, attack, constitution to hit points,
  strength to attack, poison, resistances, and the triggered ones (venom, slow, bleed, haste at the start, regeneration once hurt). `monsters.mutation_words` writes each as plain facts, as a skill's description does ("+4% dodge.", "On hit: 30% chance to
  poison the target for 1 damage a turn for 2 turns."; D1, docs/MONSTERS_G12.md section 16). The line-up event carries them as `marks` ({id, label, text}); the VS screen lists them under the boss, the foe box says "Mutations: ...", and the hover has a Mutations section.
- **Measured, CPU parties** (before -> after; 48 runs a cell, four fighters, rank F to A, undead and insects, a fresh world and dungeon seed each run, `s13_trials.py`): clear rate 97.1% -> 95.9%, wipes 2.7% -> 3.6%, deaths a run
  0.15 -> 0.18, people downed a run 0.46 -> 0.55. By rank (clear %, before -> after): F 100 -> 100, E 100 -> 100, D 99 -> 97, C 96 -> 93, B 91 -> 91, A 97 -> 95; deaths a run F 0.00 -> 0.00, E 0.03 -> 0.06, D 0.18 -> 0.18, C 0.17 -> 0.31,
  B 0.32 -> 0.29, A 0.20 -> 0.23. The mutations are not what moves it: a party of two level-5 fighters in rank E dungeons clears 40% before, 12% with the layout rules alone and 10% with the rules and 2 to 3 mutations (undead, 40 runs),
  so the rules (about a fight more, and fewer safe rooms) are the cost and the mutations cost about nothing. Small parties on the lowest ranks are the ones to watch.
- **100-day bar** (alpha, beta, gamma; before -> after): population at day 100 556 -> 530, 580 -> 573, 529 -> 549; deaths 967 -> 948, 1008 -> 1004, 990 -> 995; famine 400 / 400 / 400 -> 399 / 400 / 399. The world's own parties run rank F
  dungeons only (13 to 18 runs a seed): every one is cleared with no deaths before and after, so the bar moves by noise (the F dungeon is now three fights, paying a little more experience).
- **Digests (re-pinned).** The 30-cycle playtest `e49d315290805e39` did not move. The 30-beat age `1dde70faf71cfeb0` -> `017ccc5493995150`: the apostrophes alone move it (its text lines carry skill and action labels); the same run with
  only the apostrophes keeps the scripted dungeon at `6d1801766da4b3d5`. The scripted dungeon `6d1801766da4b3d5` -> `32c64b604f6e3360` (still cleared at beat 792): the layout rules, a fresh party not spending a camp kit and the boss's
  mutations. Pins in `tests/test_determinism_pypy.py`.
- **Page** (1280 and 375, real picker and a real run, 0 console errors, no overflow): a safe room at full hit points asks nothing (the first question is the boss, "Fight or retreat?"); with the hero hurt, "Use or skip the camp kit?" is
  there; a mutated boss on the VS screen with its mutations under it, in the foe box and in the hover.
- **Tests**: `tests/test_dungeon_rules.py` (13): the three rules over 6 ranks x 3 themes x 40 seeds, unchanged layouts where the rules were already kept, the smallest dungeon, validation, 2 to 3 distinct-slot mutations from the right
  families, a seed fixing them, only the boss carrying them, `combat.mutate`, the marks reaching a run's fight, `party_is_fresh`, a fresh party keeping its kit, a hurt party resting, and no seat question for a fresh rest.
- **Daryl's decision (2026-12-12): duos keep struggling in dungeons.** A party of two at level 5 clearing about 10% of rank E dungeons (40% before the layout rules) is accepted; the ladder and the layout rules are not retuned for it. Parties of four hold their clear rate (97.1% -> 95.9%).
