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
