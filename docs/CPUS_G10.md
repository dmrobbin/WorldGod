# G10: CPUs in the world, and level of detail

Status: design for Daryl's review (Thane, 2026-12-18). Nothing here is built. It follows `docs/GAME_PLAN.md` (G10) and
`docs/LOCATION_MODEL.md` (sections 6, 8, 13 and 14). Numbers marked "measured" come from runs I made on the demo seed on PyPy
3.12 while writing this (section 6 says what I did not check).

## 1. Summary

G10 has two jobs that turn out to be one job.

1. **The "at the same place" rule for CPUs.** The switch exists (`location.rules.cpu`, today `{}`), and so do `scope_for`,
   `in_scope`, `here_ok`, the places pass and the venue pass. What is missing is the decision of what the rule means for a person
   who is not driven by a click, and turning it on one target kind at a time with a balance run between each.
2. **Level of detail (LOD).** Daryl plans many more actors. The same-place rule needs an index of who stands where, and that index
   is also what makes far-away people cheap, because the expensive parts of a CPU's day (looking for targets, working out where they
   stand) are exactly the parts that depend on "who is near me".

What I found that shapes the design:

- **CPUs already stand in places** (G2). The pass sets `zone`, `site` and `place` for every CPU from the clock, twice per action
  tick. G10 does not need to move anyone anywhere new. It makes where they stand *matter* to who they can deal with.
- **The scan that will break at scale is already visible.** `hostile_in_region` and `human_in_region` (152 of 242 actions) build their
  candidate list by sorting and scanning *every NPC in the world* for every decision (`agents._candidate_targets`). Measured over one
  warm day: about 25,000 candidate lists, 2.26 million `here_ok` calls, 15,700 sorts. That is O(decisions x people). At 5 times the
  people it is 25 times the cost for that part. A place or site index removes it, and it is needed by the rule anyway.
- **A day costs about 4 to 7 seconds at 652 people** (section 3.1), and where it goes is not where I expected: decisions and
  candidate lists, the positions pass, and the levy and trade money lookups. Applying the actions themselves is about 14%.
- **The balance risk is in what the rule removes, not in the code.** Today a CPU can strike, steal from, train with or recruit anyone
  in its region. Under a site or place rule most of those pairs stop existing. Fights, thefts and recruiting fall. Deaths fall with
  them. Open hours (hall and market 08:00 to 18:00) can cut a ruler's or trader's working day if they apply to CPUs. Both are measured
  step by step, never switched on in a lump.

Recommendation in one line: CPUs use the **site** as their scope and "go, then do" (an instant move inside the site, as the venue
pass already does after an action); LOD has **three tiers** keyed to distance from the awake players; far people keep their
commitments and effects exactly but stop being re-scored and re-placed every window; and the build starts by measuring and by making
the candidate lookups indexed, which changes no result.

## 2. What changes for CPUs

### 2.1 The rule: go, then do

A player must stand at the place and walks there. A CPU does not walk: a walk inside a settlement is 1 to 3 beats and an action
window is 12 beats, so for a CPU the walk is lost inside the window. The rule I recommend for CPUs:

> A CPU may deal with a person, or do a venue action, if it is **in the same site** and the other person or the venue is **reachable
> there now** (a place that is open, not a private home). The engine then puts the CPU at that place, instantly, before the action
> applies.

That is "at the same place" in effect (the two stand at one place when the action happens, and everyone nearby sees them there),
without a trip per CPU per action (650 trips a day cost more than they say). It is also what `locations._venue` already does *after*
an action; G10 moves it to *before* and makes it a requirement.

How it is built, with names that exist:

| Piece | Change |
|---|---|
| `locations.scope_for` | Unchanged. `location.rules.cpu` gets entries one kind at a time, value `site` for the kinds below. |
| `locations.site_of(person)` (new) | `person.site` if they stand in a site, else `person.home`. For a far-tier person (section 4) `home` is the answer; it is the same site except for the few on a venue trip. |
| `locations.here_ok` | For a CPU actor and scope `site`: other's `site_of` equals actor's `site_of`, and other is *reachable* (their place is not a home place and is open at the current hour, or they stand in open country on the actor's zone). With scope `region` it must still be the old test, byte for byte (the rule in LOCATION_MODEL 8.2). |
| `locations.go_to(world, person, place)` (new) | The instant move: sets `site`, `place`, `zone` as `_venue` does. Used before apply. Skipped for a sleeping person and for a person who is not in a site. |
| `agents._candidate_targets` | The scans for `human_in_region` and `hostile_in_region` read an index by site (below) instead of every NPC. The `people()` helper already filters by scope; it gets the site list. |
| `cycle._apply_action` | For an NPC intent: if the action has a venue or a person target, call `go_to` first. The existing second pass (`settle(acted)`) stays as the tidy-up for those who did not move. |

### 2.2 By mechanism

| What | Today (CPU) | After G10 | Kept regional |
|---|---|---|---|
| **Movement between places** | The schedule puts them at work, at home asleep, at the inn in the evening (adventurers) or in the square. Actions with a venue move them *after* acting. A person on shift or asleep is not moved. | Same schedule. The venue move happens before the action. A person on shift who needs another place goes there for the action (decision D2). Asleep: no action (already so). | Travel between sites and zones: only trips, which CPUs do not have. |
| **Services** (`commission_enhance`, `commission_enchant`, `train_with`, healer) | The provider is anyone in the region with the right class. | The provider must be in the client's site and reachable (on shift at the smithy, workshop, trainers' hall or infirmary, or at least not asleep at home). The client goes to the provider's place. | Prices, the gear that is made, the trainer's class change rules. |
| **Trade** (`trade_*`, `sell_*`, `peddle_goods`, `buy_supplies`, `earn`, `travel_trade`) | `venue: market`, done from wherever; customers and stock are the region's. | The CPU goes to the market place before the action, if the market is open (decision D2 says whether closed hours bind). | `region.stock`, `price`, `customers_coin`, `pay_from_locals`: unchanged (LOCATION_MODEL 8.3). The place decides where the trader stands, not who pays. `travel_trade` stays `away` and region level. |
| **Work** (`farm_fields`, `mine_ore`, `hunt_game`, recipes, `craft_*`) | `outskirts` or `work` venue; the terrain test is regional. | Same venue check; the person goes to `outskirts` or their workplace. | Terrain requirement and yields. |
| **Levies and governing** (`call_the_levy`, `collect_taxes`, `crown_tithe`, `garrison_tax`, `improve_settlement`, `keep_order`) | `venue: hall`. The levy takes from every human with coin in the region. | The ruler goes to the hall. **The levy still takes from the whole region** (`humans_with_coin`), because who pays is not part of the rule. | Who pays and what the treasury holds. |
| **Hostile and human targets** (152 + `steal`) | Anyone in the region. | Anyone in the same site who is reachable; open country: the same zone. This is the large change: see risks. | Battles between regions (`adjacent_enemy_region`, `battle.py` sides) and `spread` stay strategic. |
| **Recruiting** (`recruit_commoner`) | A villager of the actor's land, anywhere in the region. | A villager in the actor's site. The realm's recruiting counts (`recruitment.regulate`, `population`) stay regional. | Ratios and capacity. |
| **Rest** | `adventuring.rest_at_guild` pays the *guild* for every roster member each day. | The adventurer rests at an inn and the fee goes to the innkeeper (Daryl, 2026-12-03, decision 8). | The guild's funding by the realm. |
| **Temples** (`desecrate_temple`) | A temple in the region or next door. | A temple in the actor's site. | Neighbour temples reached through `adjacent_region`. |

CPU odd jobs, hunts, potion buying and the other player-only actions stay player-only; CPUs have no candidates for them.

### 2.3 Hours

The places have hours (hall and market and outskirts 08:00 to 18:00 or 07:00 to 17:00; smithy, workshop, infirmary, trainers' hall
08:00 to 18:00; inn, gate, square, guild, temple always). If a closed place stops a CPU's action, a ruler or trader loses about 40%
of their working day, and so does the realm's income. Two separate questions:

- **Services to others**: a smith who is not on shift cannot be commissioned. This is the rule for players already and is right for
  CPUs: it spreads the day's commissions into the opening hours. I do not expect a large effect on balance (the services are few).
- **A CPU's own work** (tithes, levies, trade, tillage): I recommend hours do **not** stop them in G10. They go to the place and act.
  The shifts of the schedule already put people at work in the day, and the commitments repeat the same action every window, so a
  closed-hours rule would silently cut income by a third. If Daryl wants it, it is a one-line switch (`rules.cpu.hours: true`) and a
  balance run of its own.

### 2.4 What stays as it is

Region stock and prices, famine, births, the faction orders and diplomacy, the realm score, the goddesses, dungeon runs by CPU
parties (`adventuring.finish_run`, they are away from the world while inside), the wild-creature hunts by guards and brood
(`wild.hunters_in`, regional). These do not use "who is near me" and are the world's slow machinery.

## 3. Cost today, and why the rule and the detail work belong together

### 3.1 What a day costs (measured)

Demo seed, 652 people at the start (362 crown, 285 independent, 5 brood), 7 regions, 280 zones, 11 sites, 91 places. PyPy 3.12, no
player, days 1 to 3: 10.5, 7.8 and 6.1 seconds (day 1 includes warm-up; with my timing wrapper on). The studio's budget figure is
about 4 seconds. I will re-measure without wrappers in task T0; the proportions below are what matters.

Per warm in-game day (240 beats):

| What | Count or cost | Note |
|---|---|---|
| Decisions (a person scores their options) | about 2,100 | 0.4 ms each; the timescale work (`docs/TIMESCALE_PLAN.md`) and the commitments already cut decisions by about 86% |
| Repeats (a committed person does the same action again) | about 11,500 | the whole economy runs on these |
| NPC action applications | about 13,700 | 1.7 s of the day, about 14% |
| `crown_tithe` alone | 10,400 | 0.017 ms each; the guards |
| Candidate lists built | about 24,900 | 1.5 s; the scans for human and hostile targets are in here |
| `here_ok` calls | 2.26 million | all from those scans |
| `requirements_met` | 131,000 (66,000 top level) | 1.9 s with its children |
| Levy and trade money lookups (`humans_with_coin`, `pay_from_locals`) | 9,800 and 1,900 calls | 1.4 s |
| Fresh `random.Random("string")` | 349 | 0.46 s: a string seed is hashed in Python on PyPy, about 1.3 ms each |

Timed by stage over 3 days: "Deciding what people do" (includes the positions pass and the decision phase) 10.5 s, "Applying
actions" 10.1 s (this stage also holds the second positions pass, which builds a `_Pass` object over all people on every beat that
has any intent), all other stages together about 3.5 s.

### 3.2 How it scales if nothing changes

Per-person cost is about 6 ms a day. The part that scans the world for targets (candidate lists, sorts, `here_ok`) is about 13% of a
day now and grows with the *square* of the people. At 3,000 people with no change: the linear part about 4.6 times (about 20 to 30
seconds), the scanning part about 21 times (about 15 seconds on its own). Far outside the budget. So the order is: index the
lookups, then reduce how often far people are looked at.

## 4. Level of detail

### 4.1 Who is at the centre

A **focus** is where a player's character stands: its site (or, in open country, its zone). Awake controlled characters count. A held
(logged off) or stand-in character does not (they cost nothing today and cannot be affected). Added to the focus:

- the site or zone the character's **trip is heading for** (the next leg's end, so the place is ready when they arrive);
- the **mouth of a dungeon** while they are inside (they come out there);
- their **party's** followers (they stand where the leader does already).

With several players the focus is the union. With no player (the studio's world mode, scripts, the balance harness) there is no
focus; see 4.6.

### 4.2 Tiers

| Tier | Who | What it means |
|---|---|---|
| **0, present** | In the focus site or zone. | Everything, as G10's rule says: places, hours, the instant go, services, everything a player can see or reach. |
| **1, near** | In a region that holds a focus, or within `near_steps` zones of one (default 4, so a day's walk away). | Everything the world does today for a CPU, with positions at **site** level. This is the cost the game has now; nothing is saved here on purpose. |
| **2, far** | Everyone else. | Coarse: re-scored rarely, not placed, lumped repeats where safe (4.3). |

Region is the unit for 1 and 2 (its people, its stock and its prices are one machine, and most CPU actions are region bound).
Site or zone is the unit for 0 (only a few dozen people).

### 4.3 What each tier does

| Mechanism | Tier 0 | Tier 1 | Tier 2 |
|---|---|---|---|
| Positions pass (`locations.settle`) | place by place, every action tick, plus the venue move before an action | site only (the home), no place work | none; `site_of` is `home` and the true place is worked out on promotion (the schedule is a pure function of the clock, so nothing is lost) |
| Who is a candidate | from the place or site index | from the site index (same list as tier 0 for site scope) | from the home-site index |
| Deciding | at the person's own beat each 12-beat window, commitments as today | the same | when a commitment ends, **and no more often than once per `far_every` beats** (recommend one slow tick, a day); a far person's choice commits them for at least that long |
| Repeats of a committed action | every own beat | every own beat | **lumped**: for actions marked `lumpable` (see below) once per `far_every`, with the amount times the beats it stands for; every other action as in tier 1 |
| Requirements and effects of an action | as now | as now | as now (a lump is the same code with a multiplier) |
| Money lookups (`humans_with_coin`) | as now | as now | as now, fewer calls because of lumps |
| Interrupts (`attacked`, `unpaid`, `broke`, `hungry`) | as now | as now | as now: any of them clears the commitment and the person is re-scored at the next window start of their tier |
| Random streams | per person (4.5) | per person | per person |

**Why the far tier keeps the effects exactly.** The commitments work (`commitments.py`) was built on the rule "the action is applied as
often as before; only the re-scoring is saved". G10's far tier follows it: what accrues per day is the same, only the number of
*times we compute it* falls. The only approximation is the lump, and a lump is allowed only for an action that is linear in its
repeat. That is a content flag, `lumpable: true`, set only after a test shows a lump of 20 equals 20 repeats (to rounding) on a
real world: `crown_tithe`, `call_the_levy`, `collect_taxes`, `garrison_tax`, `farm_fields`, `mine_ore` and the like. An action
with a limit that depends on the moment (stock, customers' coin, a purse low enough to cut it short) is not lumpable until shown to be.
Without lumps the far tier saves decisions, candidate lists and positions but not the 11,500 repeats; that is the first thing to
measure (task T12) before committing to lumps (T13).

### 4.4 Moving between tiers

The tiers are worked out once per action window (the first beat of the 12, before the positions pass), from the foci. Nothing is
stored per person: `lod.tier_of(world, person)` reads the focus sets and the person's region, site and zone. The foci and the near
regions are kept in `world.lod` (saved, small) so a load resumes the same tiers and the test can read them.

- **Promotion** (far to near, near to present): at once, at the window start. Tier 2 to 1: run `_schedule` for the person (they are
  where the clock says), clear their commitment (they decide afresh on their own beat), keep their `decide_offset`. Tier 1 to 0:
  nothing to compute; the place pass was already giving them a place. A player's trip warns the engine one leg ahead (4.1), so the
  place the player is about to arrive at is already tier 0 when they get there.
- **Demotion**: after `demote_after` windows (recommend 60 beats, five windows) of not being in a nearer tier, so a player stepping
  between two sites does not make a town flicker. Demotion changes nothing in the person.
- **Contact across tiers needs no special case.** A tier changes how often people *decide* and how finely they are *placed*, not what
  applying an action does. A far brood spreading into a near region, or a battle between regions, is the same code. The one
  coupling is the player's own view: it reads the place index, which is complete for tier 0 by construction.

### 4.5 Determinism

The rule is: **a tier is a pure function of state the input log already reproduces** (players' positions, trips, party, dungeon
state), computed at fixed beats. So replays and saves give the same tiers. What needs care:

- **The shared random stream.** `cycle.run_cycle` draws one `random.Random(f"{seed}:{beat}")` and every decision takes its sort key
  (`timestamp=rng.random()`) from it, and every application draws from it. If tiers skip a decision the draws that follow shift for
  everyone else: still deterministic, but "a player steps next door and the other side of the world rolls differently". I recommend
  per-person streams for the decision timestamp and per-intent streams for the application, seeded from integers
  (`zlib.crc32(f"{seed}:{beat}:{id}")`), **not** strings. Measured: a string seed costs about 1.3 ms on PyPy (hashing in Python),
  which at 2,100 decisions a day would be 2.7 s. This moves all digests once, on purpose (task T11). It is also what lets the
  "LOD on versus off" comparison in section 5 be fair.
- **Order of events.** Intents are sorted by `(timestamp, actor_id)`. With a per-person timestamp the order is stable whichever
  neighbours are skipped.
- **Tier edges are on window boundaries**, never mid-beat, so a beat is computed under one assignment.
- **Saves.** `world.lod` and the new NPC fields have plain defaults (class attributes), as the model asks for old saves. The old
  world loads with `world.lod = None`, which means "all tier 1" (today's behaviour) until the next window computes it.
- **Catch-up never replays the past.** A promoted person is placed by the clock and re-scored; nothing that "would have happened" in
  between is invented, because the far tier already applied the same effects (lumped) while they were away.

### 4.6 No player: the studio, scripts, the harness

Two settings, both in `config.yaml` under `lod:`:

```yaml
lod:
  enabled: true
  focus: players        # players | regions | none
  focus_regions: []     # with focus: regions, these regions are the centre (a designer's or a test's virtual player)
  near_steps: 4
  far_every: 240        # beats between a far person's rescoring (a slow tick)
  demote_after: 60
```

- `focus: none` (or `enabled: false`): every CPU is tier 1. That is today's world, and the harness's baseline.
- `focus: regions`: for the studio's world mode and for scale runs, so a big world can be run for a day with a chosen centre.
- With `focus: players` and no player in play, the world runs as `none`. A world nobody is in is not coarsened by surprise: the
  coarse run is opted into.

### 4.7 Budget (estimate, to be replaced by T14's measurement)

Per person per day: tier 1 about 5 to 6 ms (what we pay now). Tier 0 a little more (places). Tier 2 target 0.3 to 0.5 ms
(decisions once a day, repeats lumped, no positions). If a player has a region of 600 people around them and the world has
3,000 more far away: 600 x 6 ms + 3,000 x 0.4 ms is about 3.6 + 1.2 = 4.8 s, near the 4 s budget. A 10,000-actor world with a
600-person near region is about 3.6 + 4.0 = 7.6 s, so beyond roughly 6,000 far people we also need an aggregate for the crowd
(decision D5). The honest range is "a few thousand to ten thousand actors", and the measurement in T14 sets it.

## 5. Risks to balance and economy, and how we measure them

### 5.1 The risks

| # | Risk | Where it shows | Mitigation |
|---|---|---|---|
| R1 | **Fewer CPU fights, thefts, ability hits.** 152 actions find targets only in the same site (a settlement of 100 to 300 people) instead of a region (up to 314). | Deaths per day, wild and brood pressure, faction power, order and chaos score | `hostile` and `human` go last of the target kinds. If deaths or war pace move past the tolerance, keep the scope at site and tune the action's `risk` or the score, not widen the scope |
| R2 | **Closed hours cut incomes.** Hall and market are closed 42% of the day. | Treasuries, coin ledger (`coinflow.py`), levies | D2: CPU own-work ignores hours in G10. The services-to-others rule is the only hours rule at first |
| R3 | **Shift workers cannot leave work.** Most of the day most CPUs are on shift. A strict place rule stops any off-duty action. | Action mix (actions by id per day) | D2: they go and come back (the second pass already shows it) |
| R4 | **Crowding at the square or inn.** In the evening everyone stands at one place; a place index is long there. | Cost, and the list `here` shows the player | Site-scope candidate lists are capped by the site's people and are per site; the player list already summarizes a crowd |
| R5 | **Guild funding moves** when rest pays innkeepers. The guild's purse stops getting the rest coin. | Guild treasuries (`fund_guilds`), adventurer coin | Measure with T10 alone; tune the guild subsidy |
| R6 | **Far-tier drift.** The unobserved world must stay in the same band as the observed one (otherwise the world differs by where the player is). | The metrics below, split by tier | The LOD parity runs (5.3) |
| R7 | **Promotion pops.** A person promoted and re-scored might act differently at once (e.g. leave a commitment). | Events around the player | Promotion clears a commitment (they decide afresh) but keeps the window offset; tests for "no event burst on arrival" |
| R8 | **Per-person streams change every digest** and the first 30 beats of the demo. | The three pinned digests | One deliberate re-pin in T11, with reasons; and each scope step re-pins only if it moves them |
| R9 | **Cost does not drop as hoped** (the repeats, not the decisions, dominate). | T12 measurement | Lumps (T13) only after a linearity test, and the budget table is re-done |
| R10 | **Interplay with the player's own world.** Players' coin is drained by CPU trade (a known bug, LOCATION_MODEL 14.2) and a held player is treated by `shielded`. | The player's coin over a day | Out of scope; the baseline run records it so G10 cannot make it worse unseen |

### 5.2 What we measure

The harness (`tests/balance/harness.py`) already reports per day and seed: population, famine events, realm score, treasuries and
deaths. T0 adds, without changing any behaviour: actions applied by id (and group) per day, the coin ledger by reason (as
`coinflow.py`), births, mean wealth, adventurers' level mean, number of decisions, repeats and interrupts (`commitments.STATS`), guild
purses, and seconds per day split by stage and, later, by tier. It also writes a JSON so two runs can be compared by a script.

Baseline first: three seeds (`demo`, `alpha`, `beta`) for 10 days on the current build, saved as `before_g10.json`. Every later step
runs 3 days on those seeds and compares to the baseline. A 10-day smoke run is made at four checkpoints (after the scope kinds,
after the rest change, after LOD, and before the final). **One 100-day bar run at the very end** (about 8 to 10 minutes a seed on
PyPy; the memory note says the bar is 100 in-game days).

Tolerances, the numbers I propose Daryl approves (D7):

| Metric | Pass if (against the baseline, same seed, same day) |
|---|---|
| Population | within 5% at day 10, within 10% at day 100; no region reaches 0 |
| Famine events | the day-100 total no more than 1.5 times the baseline's and no new region famine that the baseline lacks |
| Treasuries | each faction within 20% at day 10; the same sign and trend at day 100; no faction at 0 that the baseline has above 10% of its start |
| Deaths | mean deaths per day within 30% (deaths are noisy: compare the day 4-10 mean) |
| Action mix | no action group changes its share by more than 10 percentage points; an action that was in the baseline's top 10 is still used |
| Coin ledger | burned and minted per day within 20%; total coin conserved (the ledger check already runs) |
| Time | a day no slower than the baseline's (tiers 0 and 1), and faster with far people (tier 2) |

### 5.3 The LOD parity run

For the tiers there is one extra check that the scope steps do not need: run the same seed for 10 days with `lod.enabled: false`
and again with `focus: regions` naming one region, and compare the metrics above **per region**. The tier-1 region must match
(it is the same code); the far regions must stay within the tolerances. A scale run follows (T14): the same world with its people
multiplied (a generator knob for tests, not a content change), at 2 and 5 times, to read seconds per day and the metrics' drift
against LOD off.

## 6. Build order

Each task is small and ends with its own tests. Digests: only the tasks that move them re-pin, with a dated reason on the
long comment, as the file does now. "Targeted tests" means the affected test files, never the whole suite; the slow determinism file
runs at the end of each task that touches the beat.

| Task | What | Tests | Moves digests |
|---|---|---|---|
| **T0 Baseline and instruments** | Add the metrics of 5.2 to the harness and a per-stage timer; save `before_g10.json` (3 seeds, 10 days); record seconds per day without wrappers. No engine change. | A harness smoke test (a 1-day run returns every key); the JSON is stable for a fixed seed. | No |
| **T1 Index the lookups (no result change)** | (a) `agents._candidate_targets`: the human and hostile kinds read a `region` index built once per decision phase instead of `sorted(world.npcs)`; (b) `locations._Pass` is built once per window and reused by the beat's second pass (it builds a `Counter` over everyone on every beat that has intents); (c) `site_index` beside `place_index` (derived, never saved). The order of every list stays what it is now. | **Parity tests**: for every person on a day-5 world, the old and new candidate lists for every target kind are equal (same ids, same order); the pass gives the same positions; `place_index` and `site_index` match a scan. | No (that is the test) |
| **T2 CPU scope machinery** | `site_of`, `reachable`, `go_to`, `here_ok` for CPUs with `site`, the config keys with `rules.cpu: {}` left empty; `cycle._apply_action` calls `go_to` for an NPC intent when the kind says so. With the list empty nothing changes. | Unit tests: `here_ok` by scope for a CPU; a person asleep, in a home, at a closed place and in open country; `go_to` puts a person where the venue pass would; every old test passes with `cpu: {}`. | No |
| **T3 smith, enchanter** | `rules.cpu: {smith_in_region: site, enchanter_in_region: site}`. | A CPU in another site cannot commission; in the same site it goes to the smithy and the enhancement completes; the gear and fee are unchanged; 3-day harness. | Probably (who is served); re-pin with reason |
| **T4 trainer, healer, rival temple** | Same for `trainer_in_region`, `healer_in_region`, `rival_temple`. | Same shape; a trainer asleep is not available; class changes unchanged. | Probably |
| **T5 noble, commoner** | `noble_in_region`, `commoner_in_region`. | Recruiting in the same site only; the realm's recruit counts stay regional (`recruitment`). | Probably |
| **T6 npc, human** | `npc_in_region` (steal), `human_in_region`. | A theft needs the same site and not a home; shields (`shielded`, protected) unchanged. | Probably |
| **T7 hostile** | `hostile_in_region` (the 152). The big one: a 10-day smoke run with deaths and war pace read first. | A CPU fight needs the same site; wild creatures (zone level) are unchanged; the brood and guards keep hunting by region (`wild.hunters_in`). | Probably |
| **T8 venue** | `venue: site` for CPUs: go before the action, the hours rule off (D2). | A CPU with a market action stands in the market when it applies; a person on shift goes and the next pass returns them; sleep is never interrupted. | Probably |
| **T9 CPU rest to the inns** | `adventuring.rest_at_guild` becomes rest at an inn, the fee to the keeper (`money.transfer`); the guild no longer receives it. | Coin conserved; a person with no inn (a region with none) keeps the old path; guild funding. | Probably |
| **T10 smoke and checkpoint** | A 10-day run on 3 seeds compared to the baseline; fix what drifts; write the result into this document. | The tolerances of 5.2, as a script (`tests/balance/compare.py`), not a pytest. | No |
| **T11 Per-person streams** | Decision timestamps and applications use integer-seeded per-person or per-intent streams. | The same seed gives the same events twice; shuffling which other people are skipped does not change a given person's draw; speed check (no more than 3% slower). | **Yes, all three**, one deliberate re-pin |
| **T12 LOD engine, no savings yet** | `lod.py`: foci, the tiers, `world.lod`, `tier_of`, window-start update with demotion delay, the config. Every behaviour still the same except what tiers 1 and 2 do, which is switched on per mechanism (below). Counters per tier. | Foci from awake, held and stand-in characters; the trip look-ahead; the dungeon mouth; two players; a save and load keep the tiers; a replay gives the same tiers; `focus: none` is today's world. | No (nothing is coarse yet) |
| **T13 Tier 1 positions and tier 2 decisions** | Tier 1: site-level positions only. Tier 2: no positions, decisions at most every `far_every`, candidate lists from the home site. Promotion and demotion as in 4.4. | Promotion puts the person where the clock says and clears their commitment; no burst of events when a player arrives; a far person's commitments and interrupts still work; tiers do not change the result of an action. | Yes (far people decide less often); re-pin |
| **T14 Lumps (only if the measure asks)** | `lumpable` actions applied once per `far_every` with a multiplier; a linearity test over real worlds decides which actions get the flag. | For each flagged action: a lump of k equals k repeats within rounding on 5 worlds; a lump that cannot be afforded applies as many as can be. | Yes if used |
| **T15 Scale run and LOD parity** | The people-multiplier test generator; 2x and 5x runs; the 5.3 parity runs. The budget table of 4.7 gets real numbers. | The tolerances; seconds per day per tier; a long-run determinism check (CPython and PyPy). | No |
| **T16 Final bar** | One 100-day run on 3 seeds with the final settings; the results table in this document; the GAME_PLAN status row. | The tolerances. | No |

What can run at once: T0 and T1 together (one engineer, no result change). T3 to T9 in order. T11 can be done any time after T2; I
suggest before T12 so the LOD comparison is fair. The front end is not touched by any task except one: the player's `here` list
now sees people that have moved to a place for an action, and that is the same data the place view already reads.

## 7. Decisions for Daryl

| # | Question | Recommendation |
|---|---|---|
| D1 | Does "the same place" for CPUs mean they actually stand at the place when they act, with the move being instant (go, then do) and the scope the site, or must they walk? | Instant move, site scope. It is the same place at the moment of the action, costs no trips, and is what the venue pass already does after an action. Walking 650 people is much more machinery for no visible gain. |
| D2 | Do open hours bind a CPU's own work (a ruler's levy at the hall, a trader at the market), and may a person on shift step out to another place for an action? | Hours bind services *to* others (a smith who is off shift cannot be commissioned), not a CPU's own work in G10. A person on shift may step out and return. Revisit with a balance run if hours should bind. |
| D3 | How many actors should the design target? | Design for about 5,000 and test at 3,000 and 5,000 in T15. Past about 6,000 far people an aggregate crowd (commoners as counts per site) will be needed; I would build that only if measured. |
| D4 | Who counts as the centre of attention? | Awake players' characters, plus their trip's next stop and a dungeon's mouth; held and stand-in characters do not count. With no player nothing is coarse, unless a designer picks regions. |
| D5 | Is it acceptable that the world outside the player's reach runs coarsely (re-scored once a day, lumps) as long as it stays inside the balance tolerances? The alternative is full detail everywhere and a limit of about 1,500 to 2,000 actors. | Yes. The unobserved world is the same world at lower resolution, and the parity runs of 5.3 prove it. This is what the stated goal of many more actors needs. |
| D6 | Once CPU fights need the same site, expect fewer CPU deaths. If the measurement shows deaths well below today, do we accept it or add back contact (a per-day chance that two people from different sites meet)? | Accept up to the tolerance in 5.2. If deaths are too low, add an explicit "meeting" chance (a seeded event) rather than widening the scope; it keeps the rule simple and the number a dial. |
| D7 | Approve the tolerances in 5.2 as the meaning of "no regression"? | Yes, as proposed. They are the first guess; T10 may show they are too tight for the noise, and I will say so with the data. |
| D8 | Per-person random streams (T11) move all three digests once. Do it? | Yes: without it, the world's dice change whenever the player steps next door and "LOD on versus off" cannot be compared fairly. The cost is one re-pin with reasons. |
| D9 | CPU rest at inns with the fee to the innkeeper (decision 8 of 2026-12-03, deferred to G10) now? | Yes, in T9, alone, so its effect on the guild purses is readable. |
| D10 | Fix the `marrow` and `deepwood` neighbour mismatch here? (You said leave it on 2026-12-03.) | Keep leaving it. It moves CPU behaviour and every digest and is not part of G10. |
| D11 | Should dormant people (far, not placed, rescored daily) be visible to a player's lists, e.g. "People you have met" or the lore ("a smith in Lowmere") when the player is far away? | Yes, by name and role from the stored data, with no place until the player is near. The record exists; only the place is computed later. |

## 8. What I did not verify

- The per-day numbers in 3.1 are from one seed (demo), on PyPy, on a machine with other work running, with a stage timer and (for the
  top-function list) cProfile switched on. cProfile inflates the day to about 13 seconds; the shares are more reliable than the
  seconds. T0 re-measures cleanly.
- I read `rules.requirements_met`, `agents._candidate_targets`, `locations.py`, `commitments.py`, `cycle.run_cycle`, `adventuring.py`
  (rest and roster) and `money.py` (lookups) but did not trace every `region` use. There are about 46 in `rules.py` and 8 each in
  `agents.py`, `succession.py`, `lore.py`. I counted by grep, and classified by reading: the list in 2.2 and 2.4 is my reading, and T3
  to T9 will find the exceptions.
- "A far person's choice commits them for a day" assumes the existing `commit` fields can hold it. I read the module; I did not
  run it that way. The whole interaction of `commitments.interrupt` with a day-long commitment is a thing to test in T13.
- I did not check whether any action's effect is non-linear in repeats. T14 exists to find out; until then the lumps are a hope,
  and the budget in 4.7 does not need them for the first few thousand actors.
- The 40% closed-hours cut comes from the hours in `places.yaml` (hall and market 08:00 to 18:00), not from a run.
- Cost of integer-seeded streams on PyPy is from the known cost of string seeding (measured 1.3 ms) and my expectation that an
  integer seed is far cheaper; I did not time it.
- The budget in 4.7 is arithmetic on today's per-person cost. It is not a measurement of any tiered build.
- G15 (out-of-combat casting; CPU healers use it) will want the same-place index and tier 0 people; I have not designed for it
  beyond naming the dependency.

**Approved by Daryl (2026-12-18):** D1 to D11 as recommended.


## Build log

**T0 (2026-12-18).** `tests/balance/harness.py` now takes the instruments of 5.2 (per-region population, births, action counts and groups, coin
burned and minted per day, mean wealth, adventurer level, guild purses, commitment counters, seconds per stage) and `--time-only` for a clean
seconds-per-day. Baseline: `tests/balance/before_g10.json` (3 seeds, 10 days, demo / alpha / beta). Day 10 population 669 / 667 / 672, four
famine events each (all on day 7, about 40 deaths that day), crown treasury 9019 / 9000 / 8821, brood 247 / 300 / 278, mean deaths per day
over days 4 to 10 of 6.7 / 7.1 / 7.4. Note for T10: that death mean is almost all the day-7 famine, so the 30% tolerance there really tests
the famine. Clean time per warm day on PyPy: about 5 to 6 s (the machine is noisy, about 15%).

**T1 (2026-12-18).** `site_index` / `people_on_site` beside the place index (derived, dropped with it, never saved); `human_in_region` and
`hostile_in_region` lists are built once per region per decision phase instead of scanning everyone per decision. Same results (the 30-row
10-day run is identical to the baseline, three digests unchanged, `tests/test_g10_index.py`). In-process A/B on the demo seed: warm day
6.7 / 5.5 s before, 4.7 / 4.4 s after, about 20% faster. Caching the positions pass's `_Pass` was measured and left out: it costs 0.12 s a day
(about 2%), not worth a staleness risk.

**T2 to T9 (2026-12-18).** `locations.site_of`, `reachable`, `here_ok` at scope site for a CPU, `go_before` (a CPU goes to the target's place, or to
the kind of place an action is done at, before the action applies; not when asleep at home, not for a player), `put_here`, `temple_in_site`;
`cycle._apply_action` calls `go_before` for an NPC intent; `places._rules` refuses a CPU scope of `place`. Switched on one at a time in
`config.yaml location.rules.cpu`: smith and enchanter (T3), trainer, healer, rival temple (T4), noble and commoner (T5), theft and human (T6),
hostile (T7), venue (T8); and `guild.rest_at: inn` (T9: a hurt CPU adventurer goes to the inn of its own settlement and pays the keeper
through the ledger; the guild keeps the old path when there is no keeper, and a config without the key rests at the guild). Each step ran
3 days on 3 seeds against the baseline with `tests/balance/compare.py`; every step passed every check.
What I found on the way:
- Almost no CPU action takes a person target. Over 10 days on the three seeds (about 404,000 NPC actions) the person-target kinds are about
  3,400 recruit_commoner, 990 hostile (holy_hunt and skill strikes), 190 steal, 11 train_with and none for smith, enchanter, healer, rival
  temple or noble. So T3 changed nothing at all, and the rule's weight is in recruiting, hunting and theft. 87% of NPC actions have a venue:
  that is what T8 touches.
- One shared random stream means any single change in who is a candidate moves every draw after it, so a step shows noise on everything,
  not only on the action it changes. The tolerances are what to read; per-person streams (T11) are what will make a step's effect clean.
- The site rule needs "reachable": a person behind their own door (home place) is not a candidate, and a service at a bench (smith,
  enchanter, healer) needs the provider at their workplace with the place open, as a player's commission already does.
- A CPU must not pick a player's character as its master, smith, enchanter or healer: the fee would move coin to the player (the
  `test_player_coin_shield` invariant; with a small site pool it happened). `agents._cpu_may_deal_with` keeps the player shield.
- The older `Player` record (the scripted age's two players) stands nowhere: `scope_for` gives it the region rule.
- Venue at the site (D2: a person on shift may step out) brings guards and clerks to the gate and hall. A player standing there now
  meets new faces sooner, and each new face stops a skip ("met"). Three hunt tests had to run with the venue off for that reason; it is a
  play-feel point for Daryl to look at, not a bug.

**T10, the smoke checkpoint (2026-12-18).** 3 seeds, 10 days, all rules on, against `before_g10.json` (`tests/balance/after_t10_g10.json`,
`python tests/balance/compare.py tests/balance/before_g10.json tests/balance/after_t10_g10.json`): 33 of 33 checks pass.

| Seed | Pop day 10 (base, now) | Famine events | Crown treasury | Brood treasury | Deaths/day days 4-10 | without the famine day | Largest action-group move |
|---|---|---|---|---|---|---|---|
| demo | 669, 661 | 4, 4 | 9019, 9003 | 247, 280 | 6.71, 7.14 | 1.00, 1.00 | realm -1.1 points |
| alpha | 667, 672 | 4, 4 | 9000, 8920 | 300, 280 | 7.14, 7.29 | 0.83, 1.00 | realm -1.5 points |
| beta | 672, 672 | 4, 4 | 8821, 8827 | 278, 260 | 7.43, 8.14 | 1.17, 1.00 | realm -1.6 points |

Coin burned a day within 2% on every seed; total minted identical. Warm seconds a day 5.35 / 4.55 / 4.60 against 5.31 / 4.57 / 4.49. By target
kind (3 seeds, 10 days, before then now): recruit_commoner 3,393 then 3,188; hostile 986 then 971; theft 192 then 89 (halved: a thief now
finds marks only in its own settlement); train_with 11 then 6. Deaths are the day-7 famine (about 45 that day) plus about one a day;
the same-place rule did not move the one-a-day figure. Hostile actions are 0.2% of all NPC actions in this world, so there is little for the rule to remove; I did not trace the individual deaths.
Not checked in these runs: a region famine the baseline lacks (the JSON has totals only), and the 100-day tolerances (T16).
Digests: the 30-beat age and the scripted dungeon moved (T4 was the first step that moved them) and are re-pinned; the wild digest did not.
