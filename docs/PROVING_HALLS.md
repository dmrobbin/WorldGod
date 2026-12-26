# The Proving Halls: plan (T14, 2026-12-25; approved with Daryl's changes, being built)

A labyrinth for human players, twelve floors in the capital (F, F, E, E, D, D, C, C, B, B, A, A) for levelling and for testing fights and loot. It follows `docs/MONSTERS_G12.md` 3.12 and
D10 to D14, and starts from the Depths (`depths.py`, `docs/LABYRINTHS.md`). New: each floor's boss drops a prize chest of its tier.

## 1. What is reused, what is split

**Shared (moved into a new `labyrinth.py`, the Depths then imports it; the Depths' tests and digests must not move):**
- `floor_dungeon`'s body: theme, `dungeon.spend_for`, `dungeon.generate(... foe_level)`, strip coin and hoards, `pace`, empty treasure rooms (given a theme, a seed key, a floor config).
- The run: `instance.send(kind=...)` and `instance.come_back`, `expedition.run` with the `labyrinth` policy, then `instance.leave`, the party's removal, and the common record fields.
- `instance_beats`, the busy and "away" checks of `can_enter`, the walk and where-bar pieces of `view`.

**Monster-only (stay in `depths.py`):** bio-mass, evolve, pack, explore, hunts, wardens, the rest area and its rest, the refill, the emerge, `NPC.depths`.

**New, human-only (`halls.py`, `perpetual` in the old plan):** floor config, the weekly theme roll, the chain (the between-tier question), the daily limit, the falloff, the coin source, the prize chest, the entrance place, the page. Kind `halls` in `instance.send`. Floors are not in `world.dungeons`, as the Depths' are not.

## 2. Data
- **Config `halls`** (content/config.yaml): `floors` (12, each `{rank, strength, foe_level, pace}`: strengths from 3.12, foe levels from the ladder E5/D12/C22/B35/A50), `entries_per_day: 1` (0 = unlimited, for testing), `reward_by_clear: [1.0, 0.8, 0.6, 0.45, 0.3, 0.2, 0.1]`, `coin_per_week`, `prize` (section 3), `show_rolls: false`. **Themes** in `content/dungeons.yaml` `labyrinth_themes` (the Depths' pool, F to C; B and A themes added: one per line that has stages of the rank).
- **Week roll:** theme of floor k = `Random(f"{seed}:halls:{week}:{k}")` over the themes of the floor's rank; `week = days_passed // 7`. A floor is built at entry from `(week, floor, the person's run count)`: nothing stored for a floor.
- **Per person, on the NPC** (`NPC.halls`, like `NPC.depths`, pickled with the person): `{week, runs, last_entry_day, floor, state, clears: {floor: n}, run: {earned so far}}`. Nothing global, so a world with no player has nothing.
- **Save format 12.** Not for the field (a new NPC field loads as empty) but because a save carries its Content: the new config, themes, place kind and actions need an `_adopt_halls` step like `_adopt_depths`. Old saves load. (MONSTERS_G12 said "format 11"; 11 is taken by the Depths.)

## 3. The prize chest (Daryl's changes, 2026-12-25)
- Each floor's boss room holds one chest `{kind: item, prize: true, rank}` that carries **only its tier**: no item is rolled when the floor is built. Both floors of a tier give the same kind of chest (no +1 enhancement). It goes through the existing `expedition._open_room_chests` -> `loot.resolve` -> `loot.award` flow, so it shows in the run card. No treasury is charged (value 0, as the spell chests).
- **The item is drawn when the chest is opened:** type, material from the tier's list, grade = the tier letter, from the run's own rng stream at that moment (so a saved and loaded game that opens the same chest gets a consistent result). Tier lists (config `halls.prize`): F wool/hide, E iron/chitin, D brood parts/bone, C gems/ember dust, B storm fur/spirit essence, A mythril/wyrm scale/dragon heart (drops allowed for the prize), limited by `gear.can_make`.
- **Falloff:** the prize is exempt from `reward_by_clear` (the daily limit guards farming). **Flag:** each person gets a prize from every floor they clear, every day: up to 12 pieces a day.
- The boss prize is the main treasure. No ordinary chests in other rooms. Explore (section 3a) may find modest items of the player's tier, never better than the prize.

## 3a. The rest area and Explore between floors
- **A rest area between every floor** (after floor k, before k+1), reusing the Depths' rest area (rest an hour, sleep, same time costs; `depths.rest_*`, moved to the shared part). Retreat is allowed **only at a tier gate** (after the second floor of a tier); the rest area between the two floors of one tier allows resting and exploring but not leaving, and the page says so.
- **Explore** (`explore.py`) is split into a shared part (the draw by weighted odds, the fight/choice/result machinery, effects carried into the next floor, finds) and the monster-only part (bio-mass, baby, eggs, pack recruits). The Halls get their own event table for adventurers (no bio-mass): config `halls.explore.odds` by rank. Some results give items: modest finds of the player's tier (from `halls.explore.finds`), never above the prize's grade. A result may leave an effect for the next floor (a wound, a ward, a head start).
- Daily limit and falls: one entry a day; a fall follows the human rules (the wheel) behind `halls.fall` (`wheel` default, `safe` for a knock-out that ends the run at one hit point).

## 4. The page (`screen_halls.js`, styled with the Depths' and U2 panels)
- The entrance place "Proving Halls" in the capital: a new place kind with one service, "Enter the Halls". It is created with the first player character (the starter dungeon's precedent, `starter.ensure_for`), not at world build, so non-player digests hold. A party is chosen as for a dungeon (companions at the door).
- **Entry card:** the twelve floors (rank, this week's theme, foe level, clears this week, the reward share it pays now, a lock on floors not yet reached), the day's entry used or free.
- **In a run:** the rank and theme on the room screen and in the log; at a tier gate "Go on or Leave" with what the run earned so far (XP, coin, items); after: the run card plus a **loot panel** (every chest item with grade and material, materials dropped, coin, XP, each floor's share).
- God view: a "start at floor N" choice (D14), recorded as a test start.

## 5. Tests (the T14 list, plus the prize)
The floor ranks and themes by week; retreat refused inside a tier and allowed at the gate; a fall and a retreat restart at floor 1; a second entry on a day refused, allowed the next; the reward share by clear count and the weekly reset; a CPU never enters, and a world with a CPU party and no player makes no Halls (digests hold); coin only from the capped source and the ledger invariant allows it; XP per fight (X1); the prize: right grade and material for each of the 12 floors, `can_make` holds, same seed gives the same item, exempt from the falloff, present in the run card; the Depths' 27 tests unchanged after the split; save and load of a run in progress; a format 11 save loads.

## 6. Risks
1. **The split touches the Depths** (a working, committed system): do it as a pure move first, with its tests and the four digests as the guard.
2. **Falloff multiplies XP inside `expedition.run`** (the per-fight XP path from X1): needs a hook (a policy multiplier), the one change to shared code.
3. **Chaining floors** inside one player's seat: a floor's questions (move, chests, loot rolls) reuse the seat; the tier-gate question is new and must survive a save in the middle.
4. **B and A themes, and B-tier prizes:** every B material is a drop, and no chest holds drop gear today; the prize pool allows them for the prize only.
5. **Coin:** `money.mint` from a named source; the invariant check must name it.
6. **Balance:** a floor's difficulty is the 50% rule at the ladder level; floors C to A are untested against a human party.

## 7. Decisions (Daryl, 2026-12-25)
1. Falls: the human rules, behind `halls.fall` (my default; he did not answer). 2. A rest area between every floor with Explore, as above. 3. The prize is the main treasure; Explore adds modest items. 4. Both floors of a tier give the same chest; the item is rolled at opening.

## 8. Build log (2026-12-25)
- **Split:** `labyrinth.py` holds the shared floor build and play (`build_floor`, `instance_beats`, `busy`, `play`); `depths.py` uses it. `explore_core.py` holds the shared Explore pieces (`say`, `card`, `done`, `weighted`, `add_effect`, `take_effects`, `apply_effect`); `explore.py` delegates to it. Digests unchanged: age `8593e12ab44f1e02`, dungeon `ad61e7077c8094fc`, wild `49c7db7fee60c912`, LOD `904d5f8eb739744b`.
- **Engine:** `halls.py` (floors, themes by week, prize, run state on `person.halls`, entrance, rest, settlement, view, goals) and `halls_explore.py` (ten results: foe, wounded, ambush, shrine, spring, cache, trap, purse, supplies, nothing). Hooks in `expedition.run` through the `lab` policy: `xp_scale`, `carry`, `no_retreat`, `fall`, and no open/skip chest question. `loot.resolve` draws a prize chest's item when it is opened.
- **Saves:** format 12 (`_adopt_halls`): every person gets `halls = {}`; config, the `halls_*` themes and the `proving_halls` place kind are filled in.
- **Added beyond the plan:** Explore searches are capped at `halls.explore.per_stop` (3) per rest area; the cap resets after the next floor. Companions are the player's followers who are `here`.
- **Not verified:** floors C to A against a human party (foe levels and pace are config guesses); up to 12 prize pieces a day per person (the prize is exempt from the falloff).
