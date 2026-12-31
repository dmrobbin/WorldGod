# Testing guide: the playable stage

Status: for the product owner's hands-on test. Nothing here is committed yet.

## Start

1. In the project folder, run `run.cmd studio`.
2. Open `http://127.0.0.1:8765` in your browser.
3. Settings (the button at the top right) holds the batch run, the value fields and the recent runs.

## Build a world (optional)

- In the live section, use **Fast-forward** to grow a world before play: pick an amount and a time scale (beat, minute,
  day, strategic hour or year). A day takes roughly 20 seconds on this machine; a year is roughly two hours and grows
  with the world.
- The report from a fast-forwarded world covers a window of its history, not the whole age. The report title says so.

## Play a session

1. Set a seed and a scenario (blacksmith is the default), then **Start session**.
2. Use **Next beat** to play one beat (5 seconds of real time, 6 minutes of in-game time), or set the cadence to
   auto-advance.
3. Open `http://127.0.0.1:8765/play` in the same browser. The beat controls are at the top.
4. Create a character. Only combat-caste classes are offered, since they're the ones that can enter dungeons.
5. Use the windows: **Character**, **Actions** (choose one action for the next beat), **Skills** (levels grouped in
   tens), **Dungeons** (companions and the run's choices), and **People** (take someone up, log off in a town,
   log back on, give the character up).
6. The turn strip shows the character. When a fight involves the character, the combat window appears with the round,
   the turn order and the choices. When a dungeon room asks a question (fight or retreat, open or leave the chests, use
   or keep the camp kit), the same window shows the question as buttons.

## What to check

- The clock: each beat changes the label, and the in-game time moves 6 minutes per beat.
- Choices: the chosen action shows as "chosen for the next beat", and then runs.
- Prompts: a level-up skill choice appears as buttons before the next beat, and the beat waits until you answer.
- Dungeons: a dungeon above your rank is shown disabled, with the reason. A dungeon you can enter runs when you enter.
  The last beat's events for your character appear in the panel.
- Death: a character who dies is returned to creation, with the cause recorded.
- Combat: the round is shown above the turn order. Fighters who have had their turn are dimmed, and the one acting is
  highlighted. Retreat is greyed out where the fight does not allow it, and a potion is greyed out when none are left.
  A refused choice shows the reason under the buttons.
- Rooms: a room with a foe asks fight or retreat (a castle room has no retreat). A camp room asks whether to use the camp
  kit, and a room with chests asks whether to open them. The run's rooms are listed under Dungeons, with the party's hit
  points after each room.
- Abilities: each ability the character has is listed in the combat window, with its mana cost. One that cannot be used
  (not enough mana, or silenced) is greyed out. An ability that hits one target asks who it is for. One that hits every
  foe or ally, or that is for the character alone, goes at once.

## Known gaps

- A new character can wait up to three days for a new dungeon to appear, because the dungeon god acts only on the strategic
  clock (every 720 beats). It makes five on each tick (T48), of every rank from F to A (T48b), so there are usually several open; the scripted dungeon run holds the draw to rank F (`tests/playtest/scripted_playtest.py`).
- The scripted dungeon run takes about 35 to 55 seconds on PyPy, depending on load, and its digest is recorded in `docs/PLAYABLE_PLAN.md`.
- The page's combat window has been checked in headless Edge against a stubbed server (room questions, turns, potions,
  abilities, retreat and refused choices). A full run in a browser against a live session is still to be done. Please report
  anything that looks wrong.
- The king's realm keeps issuing orders while he's held; no queen takes over.
