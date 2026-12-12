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
11. A fight recap on the result card: damage dealt and taken, and who finished each foe.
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
  status_after}], mp_after, actor_after}. action: blow, ability, brace, potion, retreat, retreat_failed, stunned, afraid. result: hit, crit, miss, dodge, heal, status.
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
  and ability. On its turn it carries that plan out if `holds` is still true (target standing, ability still usable), otherwise it re-decides. A stun or fear drops the plan
  (the page shows "interrupted") and it plans again after the turn. The party's CPU fighters are unchanged. Event: `intent` (`actor`, `action`, `id`, `label`, `targets`, `why`, `estimates` with the braced figure).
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
