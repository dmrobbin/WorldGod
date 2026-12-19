# G4: every service (audit and plan)

Status: audit and plan by Thane, 2026-12-05. Nothing is built. G4 in GAME_PLAN: "Trainers, inn, guild, temple, market, enchanter, healer
and recruiting all follow the slice's pattern; the old action menu is gone from adventure mode."

How this was found: the engine read through (`content/places.yaml`, `actions.yaml`, `archetypes.yaml`, `agents.py`, `refusals.py`, `costs.py`,
`playerview.py`, `sleeping.py`, `adventuring.py`), and the player menu dumped for a fresh character at every kind of place of the capital in
a world at 11:00 (`seed g4`), and for a character of every class the creation screen offers. The page was read, not run: what the page
does is taken from `player/screen_location.js` and `screen_actions.js`, and has not been checked in a browser.

## 1. The pattern a service must follow (the definition of done)

The slice (the smithy errand, G3) set it. A service is done when, for every character the creation screen can make:

1. **It lives in a place.** The verb is listed where it is done (the place, or the person there), never in a general window. The engine says
   where: each menu entry carries the kind of place it belongs to, so the page does not keep a list of its own (today it does: `PLACE_BOUND`).
2. **It has a button's words.** `verb` is an imperative with the person or thing named, not an id and not a past-tense log line.
3. **It says its time.** `time`: instant (a counter transaction) or timed (a lesson, a night, a shift), shown on the button.
4. **It says its price,** and what the player will have afterwards when that matters (a class change, a potion).
5. **A refusal says what is missing and the next step** (`missing`, `next_step`): coin (with a way to earn it), a place, a person who has not
   arrived, a level or rank, a time of day. Never a bare reason.
6. **It is reachable by someone who has just arrived,** with no other window, and it works in a village as well as the capital, or says plainly
   where to go instead.

Section 6 proposes one test that enforces 1 to 5 for every action a player can see, so "done" is checked, not remembered.

## 2. Service by service

What exists, what is missing against the pattern, what the player cannot do yet. "Pattern" refers to the six points above.

### 2.1 Smithy (the reference; for comparison)
`commission_enhance`, `collect_gear`, `work`: all six points met. Open items only: the gear choice screen is for one piece at a time, and a
smithy with a smith who has not arrived says so (done).

### 2.2 Trainers (`train_with`, service `teach_class`)

> **Superseded 2026-12-19.** A class is no longer learned from a master. Any class a character qualifies for is taken up at the guild desk (`learn_class`,
> service `reclass` at every settlement's guild desk (the guild hall, the trainers' hall or the town hall), target kind `class_to_take`, `src/worldgod/reclass.py`); the trainers' halls and their retired masters remain as
> places and people and teach nothing. The notes below are the state before that change.

Exists: a class change, at a trainer's hall (capital only: 1 hall, 5 masters) or from any person of another class.

Missing against the pattern:
- **No price on the button or in the cost block.** `train_with` has no `cost:` and `costs._priced` does not price `change_class`, so the page shows
  nothing; the coin is taken anyway (the class's `training_cost`, default 20).
- **The class taught is not named.** "Train with Master Villager": the player learns *pikeman*, and nothing says so.
- **The consequences are not shown.** `change_class` takes the level back to 1, keeps 100, 80, then 50 percent of stats, stows the gear, may cost a
  blessing, and replaces the archetype, which replaces the character's whole set of verbs. None of that is previewed.
- **Anyone is a teacher.** `trainer_in_region` accepts every person of another class at the same place, so the menu offers "Train with Kiamel
  Twofold" at the smithy, "Train with Tewen Mimgar" at the workshop and three healers at the infirmary, each refused with a bare "needs to reach
  level N" or "cannot afford the training" (no `missing`, no `next_step`). The service is meant to be at the trainers' hall (`places.yaml`).
- **It takes one beat (6 minutes)**: a change of calling as a snap of the fingers.
- Only the capital has a hall; the towns have none.

Cannot yet: see what a class is before choosing (the creation screen's class info exists but is not linked from the place), undo, or train a skill.

### 2.3 Inn (`sleep_at_inn`, `log_off`, `ask_rumours`)

Exists: rumours (instant, in the place, done in G3 and G6); sleeping and logging off as intents through `queue_sleep` and `/api/player/logoff`,
with a fee to the keeper, a wake time and refusals with `missing` and `next_step` (`refusals.sleep_refusal`).

Missing against the pattern:
- **Sleep is not a place verb.** The page lists it on the "Travel and sleep" screen, not in the inn's "What you can do here". The service rows
  `sleep_at_inn` and `log_off` have `action: null`, so the place has no entry to press.
- No "rest without sleeping" (wait an hour, sit by the fire); G9 owns Wait, but the inn is where it belongs.
- Food and drink: none (not asked for; noted).
- The capital and the three towns have keepers; the village inns of Fenwick, Reedsend and Briar Ford have none, so no lodging there.

### 2.4 Healer (`buy_potion`; the infirmary)

Exists: potions, instant, 8 coin, per healer (three rows when three healers are on duty).

Missing:
- **Nothing heals the character.** Hit points come back only by sleeping (1 coin) or by a potion used in a fight. There is no "treat my wounds",
  no cure for poison or for a status, and a potion cannot be drunk outside a fight.
- Three potion rows for three healers is clutter: one row with the cheapest or the first present healer would do (the page already folds them
  by provider; the engine could send one entry per service).
- Only towns and the capital have an infirmary. A village player cannot buy a potion and is told where to go (done).

### 2.5 Guild (`enlist_guild`, `train_guild`, `sell_loot`; board; roster)

Exists for the player: the notice board and the field guide (instant, place verbs), and the roster of adventurers to take along.
The three guild services in `places.yaml` have `action: null`: they describe the NPC guild's own work (`adventuring.py`), never a player verb.

Missing:
- **No sign-on.** The player is rank F with no guild membership; nothing says what the guild is to them or gives the first hour its first step.
- **Loot pays nothing.** `enter` with loot "sell" puts what the party carried out into the region's market stock and pays the player no coin
  (`dungeon_choices.py`: `market[item] += qty`, no transfer). Chests and the boss pay coin; materials never do. The guild buys the NPCs' loot at the market
  price (`adventuring.sell_loot`); the player's is given away. (Read from the code; a run would confirm.)
- No rest at the guild (the NPCs pay `guild.inn_cost`), no guild training, no contracts ("take a contract" is in the W2 list).
- The hall has **no staff** (`staff: {}`): the board and the guide work, but there is no one to talk to. One guild exists (the capital's).
- Rank promotion happens silently after clears; the player is never told "you are now rank E".

### 2.6 Temple

Exists: a place kind (`temple`, open all day) with priests on shift in the capital, and nothing else. No service, no action, no verb for the player;
the temple stands in four towns but only the capital's has priests (Ashford, Lowmere and Thornpass have the building and no staff).

Cannot yet: do anything. The faith layer (goddesses, blessings given by the goddess to champions, faith experience, `raise_temple` as a faction
verb) has no player door. This one needs Daryl (question 4).

### 2.7 Market (`buy_map`; `buy_essence`, trade verbs)

Exists for every player: the traveller's map. For villager-class players only: brood essence.

Missing:
- **No merchant stands in any market** (`staff: {archetypes: [merchant]}`, and the world has none), so the market is counter-only, and a counter
  without a person has no one to talk to; the player verbs there (`buy_map`) work without a person, which is the right model to keep.
- A player cannot sell anything (loot, gear, goods) and cannot buy a camp kit, a potion in bulk, gear or supplies. `buy_supplies`, `sell_weapons`,
  `peddle_goods` and the trade verbs belong to the blacksmith, villager and merchant archetypes, so they sit in the old window of those classes only.
- The camp kit, which the dungeon loop uses, has no source for a player (only an NPC artificer makes it, `make_camp_kit`).

### 2.8 Enchanter (`commission_enchant`, `collect_gear`, `buy_essence`)

Exists: the full flow in the engine (hand over a piece, essence, option, coin, wait, collect).

Missing:
- **There is no enchanter in the world** (0 of 662 people have the class; known since G0). The class `enchanter` is also an arcane combat class, not a
  craftsman, so no one trains into it as a trade. The workshop has tailors only.
- The page has no way to choose the enchantment or the essence (`choices` are accepted by `interact`, and nothing sends them).
- Essence comes only from brood monsters, and only a villager-class character is offered `buy_essence` at all.

### 2.9 Recruiting

Exists: companions for a dungeon. The roster at the guild hall (G6), "send for" and "wait for your party" (G3), `set_party`. They follow for free.

Missing:
- No hire, no share of the loot, no contract or wage: companions are unpaid, so the loop has no money in it. Whether that is right is a design
  question (question 7).
- `recruit_commoner` (take a commoner into the ranks) is offered to king, noble and villager archetypes and to every character of the Crown, but it
  is a realm verb (a soldier for a faction), not hiring.
- Taking someone along is on the Party screen of the dungeon, not at the place where adventurers are found.

## 3. The old Actions window: what is left in it and where each goes

The page already moves what a *person here* or a *named place* needs (`PLACE_BOUND`, or a target at this place) out of the window. What stays
is everything else. By class the player can pick, that is (verbs outside the place-bound list, from `agents.available_actions`):

| Group | Verbs | Who has them | Where it should go |
|---|---|---|---|
| **Realm and faction** | `call_the_levy`, `crown_tithe`, `raise_temple`, `muster`, `patrol`, `improve_settlement`, `recruit_commoner` | every character (the Crown's faction verbs), nobles, guards, enforcers | **Out of adventure mode** (question 1). They are the realm's levers for the CPU. If kept, they go to the town hall, barracks and gate where their `venue` already says. |
| **Crime and intrigue** | `extort`, `consolidate_rule`, `steal`, `lie_low` | enforcers, thieves, bandits, innkeepers | Out of the menu for now (question 1). A later "underworld" slice puts them at a place (the square, a back room) with consequences. |
| **Craft and profession** | `craft_*` (about 20), `repair_for_coin`, `brew_healing_potion`, `make_camp_kit`, `brew_ale`, `tend_sick`, `buy_supplies`, `craft_cloak` ... | blacksmith, runesmith, tailor, healer, innkeeper, artificer | The place the profession works: smithy, workshop, infirmary, inn, market. Their `venue` is mostly unset; set it, and the generic rule puts them there. They are also the way a crafting class earns, so each needs time, cost and the missing/next-step pattern. |
| **Field work** | `farm_fields`, `mine_ore`, `hunt_game`, `fish_river`, `peddle_goods` | farmer, hunter, villager | The fields (`outskirts`) and the market: they have `venue` already and are listed nowhere near them. Same pattern as `work`. |
| **Scholarly** | `research`, `forbidden_research`, `consult_for_coin`, `bolster_order`, `unleash_chaos` | wizards (conjurer, spellbinder, warlock ...) | `research` and `consult_for_coin` fit a library or the town hall's clerk (a place that does not exist); the other three are realm levers (question 1). |
| **Military upkeep** | `arm_up` (barracks) | guards, enforcers | `arm_up` is "pick up gear lying here" and belongs to the gear flow (equipment screen), not a service. |
| **Skill actions** | about 190 class and monster skills (`sword_strike`, `elem_fire_bolt` ...) with the target kind `hostile_in_region` | any class with an active skill | They are the fight, which already has its own screen in dungeons. A fight outside a dungeon (a road, a wild creature in town) needs its own design; until then they do not belong in a menu. |

Two facts that shape the plan:
- The player's verbs come from the *archetype of their class*, not from a decision about the game. A new character who picks blademaster gets an
  enforcer's menu (`extort`, `consolidate_rule`). Picking priest gives a noble's (`improve_settlement`). Nothing in it was designed for an adventurer.
- A held or idle character is played by the same scoring as an NPC (the autopilot in the scripted playtest, "Tess squeezed the townsfolk"). So the
  menu must be filtered *in `player_menu`*, never in `available_actions`: filtering there would change what the autopilot chooses and move the digests.

## 4. The slices, in build order

Each slice ends with the full suite and the three digests unchanged (explained below). Page work is listed per slice in section 5.

| Slice | What | Size | Notes |
|---|---|---|---|
| **S0 Pattern test and the `where` field** | Every menu entry gets `where`: the kind of place it belongs to, or "anywhere"; and `group` (service, work, craft, realm, fight). The page drops `PLACE_BOUND` and uses `where`. A test walks every creatable class at every place kind and fails if a visible entry has no verb, no time, no cost when it takes coin, a raw id in its text, or (if refused) no `missing`. Starts red for known gaps (xfail list that shrinks). | small | no behaviour change; the safety net first, as in G6 |
| **S1 Clear the window of what is not the player's** | In `player_menu` only: realm, crime and skill-fight verbs are not listed in adventure mode (they stay for the autopilot and for World mode). Verbs with a `venue` (farm, mine, hunt, fish, peddle, patrol, levy ...) are listed at that place. The Actions window then holds nothing and goes in adventure mode. | medium | decision 1 first; the digest-safe filter is in the menu, not in the actions |
| **S2 Trainers** | Price in the cost block; the class named in the verb ("Learn pikeman from Master Villager"); a preview (level you would have, share of stats kept, what the gear and the blessing do, which verbs change); teachers only where `teach_class` is offered (the trainers' hall) or a person of that class works; the lesson takes time; `missing` and `next_step` for level and coin ("reach level 9 in a dungeon", "earn it by odd jobs"). | medium | decision 2 |
| **S3 Inn and rest** | `sleep_at_inn` and `log_off` become place verbs with time and fee (a night's sleep until morning; a rest of an hour); the Travel and sleep screen keeps its trips. A village inn with no keeper says so with a next step. | small | the engine is built (`sleeping.py`); this is plumbing and wording |
| **S4 Healer** | "Treat wounds" (price by what is missing, timed), "Drink a potion" outside a fight, one row per service instead of one per healer. | small to medium | decision 5 |
| **S5 Market and guild economy** | A player sells loot at the guild or the market for coin (the loot choice at Enter changes); sign on at the guild (a first step with a short card of what it gives); rest at the guild; buy a camp kit and potions in the place that sells them; essence for every player. Counter-only markets: no merchant staff needed. | large | decisions 4, 6 |
| **S6 Enchanter** | A provider exists (decision 8), the page chooses the enchantment and the essence, `buy_essence` for every player, the workshop says when no enchanter is at work. | medium | the one slice that may touch the world's people |
| **S7 Temple** | The player's verbs at the temple, from decision 3. | small to large | blocked on Daryl |
| **S8 Recruiting** | Companions as place verbs at the guild hall and the inn ("Ask X to come along"), with the share or fee if decision 7 asks for one. | medium | decision 7 |
| **S9 The service tour** | A scripted playtest that visits every service in order (like the dungeon one), the test that the Actions window is empty in adventure mode, the browser check by Lumi. | small | closes G4 |

Dependencies: S0, then S1 (needs decision 1), then the rest in any order; S9 last. S2, S3, S4 can go in parallel if two people work.

## 5. Page needs for Lumi, by slice

- **S0.** Read `entry.where` and `entry.group` instead of `PLACE_BOUND` and `inPlace`; the town screen groups the places already (Craft and trade, Work, Learn, Rest, Civic) and the verbs follow.
- **S1.** Hide the "All actions" window in adventure mode (keep it behind the designer switch in World mode). Add a field-work and craft group to the place screen ("Work here", "Make here").
- **S2.** A class card on the training verb: name, what you keep, what you lose, the verbs it gives; a confirm step ("Learn pikeman, back to level 1, 100 percent of stats kept") with the price and time; the refusal row with its next step like the smithy's.
- **S3.** Sleep and rest buttons in the inn's list ("Sleep until 06:00 · 1 coin", "Rest an hour"); the Travel screen loses its sleep box or links to the inn.
- **S4.** "Treat wounds" and "Drink a potion" rows; the combat screen is unchanged.
- **S5.** A "sell what you carry" list at the guild and market (item, count, price each, total) with a "Sell all"; a guild sign-on card; a pack list of what you hold with its value (the lore screen already lists readable items).
- **S6.** An enchant picker (piece, enchantment, essence) with the price and the wait.
- **S7.** Depends on the design.
- **S8.** A "who is here to take along" list in the guild hall and inn, with the same companion rows the dungeon screen shows.
- **S9.** Lumi's own browser walk of every service on a phone width, in the dark theme, with a long name, with no coin and with 1000 coin.

## 6. Digest and test safety

- **S0, S1 (menu), S2 (price, preview, filtering teachers), S3, S4, S5, S8 are player-only.** They add or reword menu entries, add player-only
  actions in the controlled-only extras list (so CPU scoring and its random draws are untouched, the rule used in G6) and write only a controlled
  person's fields. The three digests (30-cycle `4e3a4128ab1b147e`, dungeon `8bd3cffe4657aba4`, demo-seed age `a67836ae03222574`) must hold. The
  playtest autopilot uses `available_actions`, so S1's filter goes in `player_menu` and nowhere else.
- **The risk is world-building.** An enchanter, a merchant at the market, a guild clerk or a trainers' hall in each town changes who works where
  and so who is at which place when the CPU's action choices are made. That can move the demo-seed digest. If decision 8 adds people, it is the one
  place a re-record may be needed; I would do it as a single, explained step at the end of S6, never inside another slice.
- Loot selling (S5) moves coin from the guild's or the region's purse to the player through the ledger (`money.transfer`), so the coin ledger test
  holds only if the coin comes from somewhere real. Paying from the guild's purse (60 start, 1 a cycle from the realm) means a small purse can run
  dry; the other choice is a market price paid by the region's treasury. Decision 4 includes where the coin comes from.
- Tests: the S0 pattern test, one test file per slice (as `test_lore.py`, `test_potions.py`), the dungeon-loop flow test extended with a sale and a
  rest, and the full suite at the end of each slice.

## 7. Questions only Daryl can answer

1. **Does a player keep the realm's verbs?** Levy, tithe, muster, patrol, raise a temple, extort, consolidate rule: they appear because of the
   class's archetype and the Crown, not by design. *Recommend: no, they are not in adventure mode.* The character is an adventurer, not a minister.
   Keep them for the CPU and the designer; a guard or a noble may get a short "orders from the realm" list later (a real feature with its own
   design). Crime (steal, extort) returns later as an underworld, at a place, with a price.
2. **How heavy is "Learn a class"?** Today it resets to level 1, keeps 100/80/50 percent of stats, stows gear, may lose a blessing and swaps all
   verbs, in six minutes, for 20 coin. *Recommend: keep it, but show all of that before the player commits, make a lesson take half a day, and
   offer it only at a trainers' hall (and add a hall to every town).* Do you want it softer for the first change (the first is free of the stat loss already)?
3. **What does a temple do for the player?** Options: (a) pray: a short timed verb for faith experience and the goddess's favour; (b) donate coin
   for a blessing's chance, tied to the goddess layer; (c) a cleansing or healing; (d) nothing, scenery. *Recommend (a) now, small and honest*, with
   (b) held until the goddess layer has a player-facing explanation; priests staff all four temples.
4. **Should loot pay the player, and from where?** Today it is given to the market for free. *Recommend: loot goes to the pack, and "Sell" at the
   guild hall or the market pays the market price from the region's treasury (the realm buys, as it funds guilds), with the loot choice at Enter
   becoming "carry" only.* It gives the dungeon loop a reason to come back to town and puts the first coin in the economy the player spends.
5. **How does a hurt character heal?** Sleep (1 coin), potions in a fight, nothing else. *Recommend adding "Treat wounds" at the infirmary
   (priced by what is missing, a few minutes to an hour) and a potion you can drink outside a fight; sleep stays the cheap, slow option.*
6. **Must the player sign on at the guild?** Rank F, no membership today. *Recommend yes, but light:* one free visit, a card, and members get the
   roster, the loot sale and a rest; the board works for anyone. It gives the first hour a clear first step. It does lengthen the first hour a little.
7. **Do companions cost anything?** Today they follow for free and take no share. *Recommend: free for now* (a fee loop is a balance project of its
   own), with a line saying so at the roster, and revisit when loot pays coin.
8. **Is enchanting a first-hours feature, and how does the world get an enchanter?** There is none, and the class of that name is a caster. *Recommend:
   a "craft" archetype in the workshop that can enchant (one per city workshop), added in one explained re-record at the end of S6;* or leave
   enchanting out of the first hours and tell the player the workshop is closed. The first is a small world change; the second costs nothing.
9. **Can a player be a provider?** A player who picked blacksmith, healer, innkeeper or enchanter has the class and none of the customers.
   *Recommend: later (G10 and after);* in G4 their craft verbs work for themselves (S1), and they are not asked to serve NPCs.
10. **What stays of the Actions window in World mode?** It is the designer's tool there. *Recommend: keep it in World mode only, behind the
    designer switch, and drop it from adventure mode in S1.*
11. **Fights outside dungeons** (a road, a wild creature in the square): the skill verbs belong there and are listed nowhere useful today.
    *Recommend: out of G4;* a short design of "meeting something on the road" is its own slice (G5 or after).

## 8. Smaller things found on the way

- `places.yaml` services `sleep_at_inn`, `log_off`, `enlist_guild`, `train_guild`, `sell_loot` have `action: null`: five of nine services are signposts, not
  verbs. S2 to S5 give each an action, or drop the row.
- `recruit_commoner` is in the list twice for some classes (the archetype and the faction both give it).
- The "Where can I...?" chip for Heal has no service behind it (`services: []` in `screen_location.js`); it fills in with S4.
- `commission_enchant` lists the same verb for every enchanter, with no way to see the option or the essence chosen; `choices` has no page control.
- A village has no smithy, healer, trainers or temple, so a character who begins there finds only the inn, the market and the hall. That is
  the intended size ladder, and the "find one in another settlement" next step is already there; the first hour for a village start is worth a look by Lumi.

## Decisions (Daryl, 2026-12-05)

1. Players lose the realm and crime verbs (levy, tithe, temple-raising, extort, consolidate rule). They stay in World mode.
2. "Learn a class": previewed (level reset, stats kept, blessing, verbs), lesson-length, at trainer halls only, a hall in every town.
   **Exception: special classes** (today prince and princess). When the player meets a special class's requirement they are
   prompted at once to accept or decline, with the same preview, before anything changes.
3. Temple: a small "Pray" for faith experience now; blessings later.
4. **A market board** (buy and sell), in the market, trading against the region's treasury. The region takes a small tax on
   every trade (config). Loot goes to the player's pack and is sold there.
5. Healing: "Treat wounds" at the infirmary, and a potion can be drunk outside a fight.
6. A light guild sign-on before dungeon work.
7. Companions are free for now.
8. Enchanting: no crafter class can enchant today (only the enchanter, illusionist and spellbinder, all combat wizards). Dracene's
   pick, Daryl to confirm: the epic crafters **forgemaster** (weapons) and **master tailor** (armour) can also enchant, and a
   workshop in each larger town gets one.
9. Players as providers: later.
10. The old Actions window is World mode only.
11. **Wild-monster fights** are wanted, as their own milestone after G4 (design first): the player fights a representative drawn
    from the wild monster pool that drives the wild population, not the monster itself. Easy fights for early players, with the
    occasional surprise when a monster line has grown stronger by fighting other monsters or killing those sent against it.

## Build notes (S0 to S9, 2026-12-05)

What was built, slice by slice. Code is in `agents.py` (menu), `activities.py` (timed holds), `offers.py`, `sleeping.py`, `healing.py`, `counter.py`,
`retirees.py` (`seed_services`), `party.py` (candidates), with the settings in `config.yaml` (`menu`, `healing`, `prayer`, `companions`,
`location.rest_hour`, `guild.sign_on`, `market.board`, `retirees.regional`, `gear.enchantment.seeded`).

- **S0, S1.** Every menu entry has `where` and `group`. Adventure mode hides `menu.adventure_hides`; only `player_menu` is filtered. World mode keeps all.
- **S2.** `learn_class` (lesson of `progression.lesson_beats`, price to the master at once, class on the lesson's end, `preview` with verbs gained and lost).
  Special classes are offered, not done (`offers.py`, instant intent "offer", `state.offers`, `/api/player/offer`). A trainers' hall and two masters in every town.
- **S3.** `rest_at_inn` (action), and sleep, sleep at home and log off as `intent` rows appended in `session.player_view["menu"]`. A new timed choice replaces a bed time never run.
- **S4.** `treat_wounds` (price by missing hit points), `drink_potion`, one row per healing service (`menu.one_row_kinds`).
- **S5.** Market board: `sell_at_market` against the region's treasury less `market.board.tax` (kept by it). `sell_at_guild`, `sign_on_guild` (required before a
  dungeon, `guild.sign_on.required`), `rest_at_guild`, `buy_camp_kit`, `buy_essence` for everyone, the pack list (`numbers.pack`), loot choice "carry".
- **S6.** `commission_enchant` carries a `picker` (pieces, options with cost and chance, essences). The choices are kept on the piece (`Gear.job`, `Gear.wish`) and
  `work.crafter_intents` has the enchanter do the work and hand it back, as for a smith. The enchanter class list `gear.enchantment.enchanters` is the one switch (now
  enchanter, forgemaster, master tailor); `gear.enchantment.seeded` makes one master tailor per workshop and `retirees.regional` two masters per hall.
- **S7.** `pray` at a temple: two hours, `prayer.xp` experience once a day. Priests were not added (the temple is open day and night and a prayer needs none); blessings come later.
- **S8.** `ask_along` and `part_ways` at the guild hall and inn (`companions.places`), free (`companions.fee: 0`). They go through the instant log like any interaction.
- **S9.** `tests/test_service_tour.py` visits every service in order through the session calls the page makes, and checks that the adventure menu has nothing orphaned.

### The one re-record

World-building moved all three digests, as expected: new masters and enchanters change who is at which place when the CPU chooses. With the new
settings left out (a copy of the content with `retirees.regional`, `gear.enchantment.seeded` and the town `trainer_hall` removed, and the enchanter list back
to `[enchanter]`) the old values come back exactly, so nothing else moved them:

| check | before | now |
|---|---|---|
| 30-cycle playtest (`tests/playtest/scripted_playtest.py`) | `4e3a4128ab1b147e` | `e49d315290805e39` |
| dungeon playtest (`... dungeon demo 2000`) | `8bd3cffe4657aba4` | `f02fb81ca861afc3` (cleared at beat 792) |
| demo-seed age (`RUN_SLOW=1 pytest tests/test_determinism_pypy.py`) | `a67836ae03222574` | `97accb748e413b08` |

Each master the services needed takes the place of one villager of their region (`retirees.seed_services`), so no region starts fuller than its capacity.
The playtest scripts leave the new player services out of the verbs they pick (`SERVICES_SINCE_G4`), because they take the first eligible verb in the menu's order.
