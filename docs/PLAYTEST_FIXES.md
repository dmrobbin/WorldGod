# Playtest fixes: plan (from Daryl's notes, 2026-12-17)

These get fixed before the next milestone (G10 or G11). They're desktop only: phone layouts are not a priority (Daryl's note).

## Order

| # | Fix | Size | Why this order |
|---|---|---|---|
| P1 | **Stuck "On the road" and the saves that won't load** (Superbian, Gandalf), plus a Cancel trip button | investigate, then small to medium | It blocks playtesting |
| P2 | **0 HP still gets a turn:** a solo hero at 0 HP acts again before the defeat | small | A combat correctness bug |
| P3 | **Start at level 1** | small | Quick |
| P4 | **Learned skills show their descriptions** in the skills menu, as in the skill book | small | Quick |
| P5 | **The main screen shows what matters where you stand:** at a dungeon, the dungeon's options (enter, party, hold) without opening the Dungeons tab, and the same idea for every place (in a fight, at a trainer, on the road) | medium | Biggest everyday friction |
| P6 | **Combat layout (desktop):** combatants' health bars in a row at the top. "What just happened" widened beneath it, showing the last 5 events. Then commands laid out across the screen in columns (Attack, Abilities, Items, Brace, Retreat), each with its options listed downward. "What happened in this fight" widened at the bottom. Less scrolling. | medium | Every fight |
| P7 | **Chests feel good:** opening one shows a loot pop-up to the whole party at once. Gold is split evenly. Items are shared by a claim and roll system, MMO style: each member picks Need, Greed or Pass, and the highest roll wins, with Need beating Greed. Computer party members choose by class fit, but never pick Need when a player is in the party. | medium | Key reward feeling |
| P8 | **Dungeon maps** (see below) | large | The biggest change; it changes how runs play, so it goes last |

P5 and P6 change the same main and fight screens, so they go to one agent in turn. P1 to P4 can run first and quickly.

## P8: dungeon maps

- **Layout:** a simple map of square rooms on a grid, with a definite start and an end zone. Daryl's sketch:
  ```
    []
    []
  [][][]
  []  []
  [][][]
    []
    [][]
  ```
- **The boss** is always in the end zone. Every other room must be reachable before the boss, even if that means backtracking (a test checks this on every generated map).
- **What a room holds:** any mix of a trap, monsters and treasure. They resolve in that order: trap first, then monsters, then treasure last.
- **Moving:** the party picks the next room. When party members disagree, a coin flip decides. Computer members vote by a simple preference, such as unexplored rooms first, and treasure when hurt. With a player in the party, computer votes are only shown as suggestions; only players vote, and the coin flip settles ties between players.
- **Leaving:** there's no run-or-fight choice on each encounter. To leave, the party walks back to the start and chooses Retreat there. (Castles keep their sealed rooms: no retreat once inside.)
- **The page:** the dungeon map is drawn in the place-map style, showing visited and unknown rooms, the party, and the exits.
- **Effect on the world:** computer parties use the same maps, so the check digests move and runs get longer (the dungeon time is counted per room actually entered).

## Also recorded
- **Ability text style:** docs/WRITING_ABILITIES.md holds the notes for new abilities. No mass rewrite now.
- **Stale requirement text:** "Needs 14 intelligence" (Focused Mind and Attunement) is stale, because stat requirements are gone. Fix those lines as part of P4.
- **Combat text:** damage shows decimals ("19.4 damage"), and the floating damage number overlaps the foe's condition word. Fold both into P6.

### P8 as built (maps.py, expedition.py `walk`/`decide`, screen_dmap.js)
- **Map:** `maps.build` lays the rooms on a grid from the dungeon's seed (stream `:map`): room 0 is an empty start room, then the ordinary rooms numbered by distance from the start, then a castle's sealed chain, and the boss last as a dead end, so every other room can be visited first. Tests hold this on every map made (tests/test_dungeon_maps.py). The start room is on top of the rooms the dungeon is sized by.
- **Rooms:** a monster room may also have a trap and treasure, a trap room treasure, a treasure room a trap (config `dungeons.map`, stream `:mix`). Met in the order trap, monsters, treasure, chests. A room is met the first time the party enters it.
- **Moving:** each step is a vote. With a player in the party only players vote (the computer members' favourites are suggestions); the most votes wins and a tie is a seeded coin flip. A computer party votes by preference (new rooms first, a hurt voter wants a warm light or a glint, the boss last, badly hurt wants out). The way out is the start room; a castle's sealed rooms shut behind the party. No fight-or-run question remains on a map; a computer party still flees from a fight it is losing.
- **Old dungeons:** a dungeon with no map (an old save, or rooms edited by hand) still plays as a line with the old questions.
- **Time:** unchanged and set at the door (3 beats a room of the dungeon, start room included), because the run is played when the party comes out.

**Approved by Daryl (2026-12-18):** all ten P8 decisions above stand as built, including time set at the door (3 beats per room), plurality voting with a coin flip only on ties, all-CPU parties keeping the in-fight flee, CPU retreat via the start room, and rooms (camps included) met once.
