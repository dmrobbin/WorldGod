# A goddess's trial (G14 T42)

Status: built 2026-12-29 (Daryl's decisions of the day; the names of the two hosts are pending: every label is a placeholder in content).
Code: `src/worldgod/trials.py`. Content: `content/config.yaml` `trials:`, `content/monsters.yaml` (`order_host`, `chaos_host`), `content/quests.yaml` (`holy_champion`). Tests: `tests/test_trials.py`.

## 1. What it is

The Sacred Rite (docs/CLASS_TREES_G14.md T39) no longer swears the character directly. It opens **her trial**; passing it swears them in (`sacred.swear`, unchanged).

A trial is a short, solo, linear run: **two fights, her rest area, her warden**. It is a labyrinth run in the sense of docs/LABYRINTHS.md: one `Dungeon` of rooms (start, fight, fight, camp, boss), an
instance of kind `"trial"` (`instance.py`: the character is away while it takes its beats; it is not in `world.dungeons`), played through `expedition.run` with the labyrinth policy. No new run system.

- **The rest area** is the labyrinth camp room: full hit points and full mana, no camp kit.
- **The warden's room is sealed** (`locked`): no retreat or flight once inside. The two fights offer the usual fight-or-retreat question; combat flee works too.
- **It pays nothing**: foes give no experience or loot (`xp_scale` 0, loot emptied), so a trial cannot be farmed; no coin, no chests.

## 2. Win and loss

- **Win** (the last room cleared): `quests.on_trial(passed=True)` meets the quest's `trial` goal and the quest ends, paying `swear`.
- **Anything else** (a loss, a retreat, a flight): she casts them out. **They live**: the run uses the labyrinth `fall: safe` policy, the character is carried out at one hit point, there is no death chance and no fall.
  The quest is kept; the rite goal is undone (`have` 0) and `quest.bound["retry_beat"]` is set a day (24 in-game hours, `trials.goddess.retry_days` x `schedule.day_beats`) ahead. Until then
  `quests.rite_refusal` says "She has cast you out. She will hear the rite again at <time>." and the journal goal line says the same. The System shows a **Cast out** notice (the quest notice
  window, kind `cast_out`, read with Continue). A win shows the existing Quest complete window.
- A rite done while something holds the character (a fall waiting) is not counted.

## 3. Who stands in it

Each side has a **host**: a monster line with `trial_only: true` and `side:` (config `trials.hosts`: `order` -> `order_host`, `chaos` -> `chaos_host`). Six stages each, F to A, category `divine`
(slots head, body, wings), exclusive parts on the A stage (two each). **A goddess's warden is her own side's host; the two fights are the other side's host.** No other line is retagged.

Scaled to the character's **level**, not rank:

- **The warden** is the host's stage at the character's ladder rating (F at levels 1 to 4, E from 5, D from 12, C from 22, B from 35, A from 50; `trials.rating_for_level`), built at the character's level, at
  a share of its strength (`warden_pace`, `warden_hp`, and `warden_tuning` by stage; the stages are tuned for a party of four and the trial is solo; section 7), alone. (Daryl's "top stage of her own host" is read as the top stage a character can meet: an A-rated warden for a level 10 would be a wall, its skills and parts are made for 50.)
- **The foes** are the other host's stages two and one ratings below the warden's (F is the floor), each at **its own stage's level** (`foe_level: stage`), not the character's, and a share of its strength (`foe_pace`, `foe_hp`, `foe_tuning`); section 7 says why.
- Her Chosen Foe (`her_foes`, skills.py) reads `person.sworn`, which is set only when the trial is won, so **it cannot apply inside the trial that wins the oath**. The `side:` tags matter for a sworn
  character later (Whims of the Goddess, a second trial for another reason) and are tested end to end in `tests/test_trials.py`.

A spec is `{kind, goddess, side, level, rooms}` (`trials.spec_for`); the legs of a kind of trial are config (`trials.goddess.legs`), so another trial (Whims) is another entry and a call to `trials.begin`.

## 4. What the player sees

No run card while it goes (`session.run_view` reads only `-party-` and `-halls-` runs). The fight screens carry the run, and a small result card ("You have passed her trial" or "She has cast you out of her trial", rooms cleared, the time away; no coin, experience or loot rows) is shown when it ends, before the Quest complete or Cast out window:

- Rooms are named in content (`trials.text`): "Her trial: the first test", "Her trial: the second test", "Her rest", "Her warden". The room question's header shows it, and the fight screen's "where" line.
- The fight question's Retreat says what it costs: "Ends the trial: she casts you out. You may return at <time>."
- Her rest asks one click ("Rest in her sanctuary", message "Her sanctuary mends your wounds and your mana. The warden waits beyond it.") so the player sees where they are; a character who is already at full hit points and mana is not asked (`expedition.party_is_fresh`).
- The warden's question is a single answer, "Enter the warden's hall", and the message "Her warden, <name>, waits within. The door seals behind you once you go in; there is no retreat."
- A foe keeps its own name in the question ("Chaos host 1: Fight or retreat?"); the room is named by the title.
- The header while away says "her trial".

The room question's extra keys (`title`, `note`, `message`, `option_text`) are the labyrinth `prompts` of `expedition.run` (`lab["prompts"]`, `lab["room_wheres"]`), added for this and general.

## 5. Save format 17

`saves.py` step 16 to 17 (`_adopt_trials`): the carried content gets the two hosts with their skills, the abilities, actions and exclusive parts they use, config `trials`, the divine category, and the Holy
Champion quest as it is now; a Holy Champion quest taken before (offered or active) gets its `trial` goal. No new field on a person: the retry time is on the quest's `bound`, the run is in the instance record.

## 6. Deferred

- Angelic drops, wild angels, the hosts in dungeons or in a player monster's start. Today the hosts are `trial_only` and nothing else draws them (the wild, age and LOD digests hold).
- "Whims of the Goddess" (IDEAS_PLAN.md): a goddess pulls a drifting Armsman into a solo trial. It would call `trials.begin` with another `kind` and `purpose`.
- Names, lore and looks of the hosts: Daryl names them; every label is in `monsters.yaml` and `config.yaml` `trials.text`.

## 7. Difficulty (measured 2026-12-30; 100 solo trials a cell for levels 10, 20 and 30)

### The level trend

The first build (every room built at the character's level, one pace for the foes and one for the warden) sank at every level: a kitted Fighter won 98, 96 and 82 percent at levels 10, 20 and 30 and a kitted Arcanist 60, 28 and 20.
The cause was **the two foes, not the warden**. A foe is a lower stage (E, D) built at the character's level, but a stage's `scale` is fitted at its own level: an E stage met at level 30 is 25 levels above the level it
was tuned for, and a stage's hit points, speed and armour grow with the level it is built at much faster than a fixed-gear character's damage (a level 10 to 30 Fighter in the shop kit: attack 16 to 27, armour 3 flat; the C warden
at level 30: 177 hit points to the level 10 E warden's 98, speed 46 against 30). Measured with the warden alone at a fixed pace the warden's win rate was flat across the levels (a Fighter
97, 92, 97 percent at the same pace). The rating step (E to D to C) was not a cause: the warden is always the stage of the character's own rating. Building the foes at their own stage's level (`foe_level: stage`) removed the
slope; what remains is a fit per stage.

### What the shop and starter kits can and cannot separate

The kits differ little in stats. A Fighter's starter kit has armour 0.6 and attack 14.7 (level 10); the shop kit armour 3.0 and attack 16.4. An Arcanist's two kits are the same to a decimal: a robe wearer takes no plate, and the
focus changes the spell's power through the stat, not the grade (attack 11.5 both, armour 0.4 against 0.6). So the Arcanist's two bands (45 to 65 for the shop kit, 25 to 45 for the starter kit) cannot be told apart by the game itself;
the two measure the same character, and the numbers below differ only by noise. The only mechanism that opens a gap for the Fighter is armour, and it counts for more against many small hits than against a few big ones, which
is also what hurts a caster most (a long fight spends the mana). Long and light favours the kit gap and costs the caster; short and heavy helps the caster and closes the gap. The settings below are a compromise that keeps the Arcanist
with the shop kit mostly inside 45 to 65, the Fighter with the shop kit close to 65 to 80, and gives up the starter bands by about 5 to 15 points.

### Where it landed

Settings (config `trials.goddess`): the foes at their own stage's level, pace 1.0 and hit points 0.9 (the F, C and B stages and Nyxara's D foe a lower pace), the warden at the character's level, pace 0.4 to 1.0 and hit points 0.9
(order C 1.7) by stage. The columns are the win rate of the first fight, the second, the warden after her rest (of those who reached it), and the whole trial.

Her side Halvetia (warden order host, foes chaos host):

    class    kit      level  warden stage        fight1  fight2  warden(rested)  whole trial
    fighter  shop      10   order/E L10     100%    100%        71%           71%
    fighter  shop      20   order/D L20     100%     98%        72%           71%
    fighter  shop      30   order/C L30     100%     93%        77%           72%
    fighter  starter   10   order/E L10     100%    100%        56%           56%
    fighter  starter   20   order/D L20     100%     98%        62%           61%
    fighter  starter   30   order/C L30     100%     95%        61%           58%
    arcanist shop      10   order/E L10     100%    100%        44%           44%
    arcanist shop      20   order/D L20     100%     99%        54%           53%
    arcanist shop      30   order/C L30     100%     99%        62%           61%
    arcanist starter   10   order/E L10     100%    100%        42%           42%
    arcanist starter   20   order/D L20     100%     98%        54%           53%
    arcanist starter   30   order/C L30     100%     99%        61%           60%

Her side Nyxara (warden chaos host, foes order host):

    class    kit      level  warden stage        fight1  fight2  warden(rested)  whole trial
    fighter  shop      10   chaos/E L10     100%    100%        86%           86%
    fighter  shop      20   chaos/D L20     100%    100%        78%           78%
    fighter  shop      30   chaos/C L30     100%     80%        85%           68%
    fighter  starter   10   chaos/E L10     100%    100%        64%           64%
    fighter  starter   20   chaos/D L20     100%    100%        60%           60%
    fighter  starter   30   chaos/C L30     100%     75%        73%           55%
    arcanist shop      10   chaos/E L10     100%    100%        45%           45%
    arcanist shop      20   chaos/D L20     100%    100%        41%           41%
    arcanist shop      30   chaos/C L30     100%     90%        57%           51%
    arcanist starter   10   chaos/E L10     100%    100%        38%           38%
    arcanist starter   20   chaos/D L20     100%    100%        54%           54%
    arcanist starter   30   chaos/C L30     100%     97%        62%           60%

Against the targets (Fighter shop 65-80, Fighter starter 40-60, Arcanist shop 45-65, Arcanist starter 25-45):

- Halvetia, levels 10 / 20 / 30: Fighter shop 71 / 71 / 72; Fighter starter 56 / 61 / 58; Arcanist shop 44 / 53 / 61; Arcanist starter 42 / 53 / 60.
- Nyxara: Fighter shop 86 / 78 / 68; Fighter starter 64 / 60 / 55; Arcanist shop 45 / 41 / 51; Arcanist starter 38 / 54 / 60.
- The two goddesses sit within 15 points of each other at every cell, most within 10 (the first build had Nyxara 22 points harder at level 30). Nyxara's D stage as a foe and her D and C wardens needed lower paces than Halvetia's.
- Fighter shop: 5 of 6 cells in 65 to 80 (Nyxara level 10 is 86). Fighter starter: 4 of 6 cells in 40 to 60 (the others 61 to 64). Arcanist shop: 4 of 6 in 45 to 65 (Halvetia level 10 is 44, Nyxara level 20 is 41). Arcanist starter: 3 of 6 are over 45 (levels 20 and 30, 53 to 60).
- The Arcanist's level 10 sits at the bottom of the band (mana 17 at level 10, 29 at level 30: a caster's odds rise with the level while a Fighter's stay flat, so one pace per stage cannot serve both across the range).
- Each stage's signature has to carry a status, an area or a summon (tests/test_g12_t6.py), so a few signatures are not the stage's plain hit: Order F ward, Order D veil, Order B condemn, Chaos E blink, Chaos C screech; Order E's lance burns and Chaos D's malison slows. Every host skill has its own ability (a copy under the skill's id).

Stages the level sweep does not cover (single runs, 60 trials a cell, less certain): F (levels 1 to 4, starter and shop kits) a Fighter 85 to 100 percent and an Arcanist 37 to 93 (level 1 is the hard one for a caster);
B and A at levels 40 and 50 with the **end** kit (grade A mythril, the gear a character of that rating has; the shop kit is far too weak for them), a Fighter 65 to 83 and an Arcanist 43 to 57:

    class    kit      level  warden stage        fight1  fight2  warden(rested)  whole trial
    arcanist shop       1   chaos/F L1      100%     58%        91%           53%
    arcanist shop       2   chaos/F L2      100%     87%        96%           83%
    arcanist shop       3   chaos/F L3      100%     93%        95%           88%
    arcanist shop       4   chaos/F L4      100%     93%       100%           93%
    fighter  shop       1   chaos/F L1      100%     98%        98%           97%
    fighter  shop       2   chaos/F L2      100%    100%       100%          100%
    fighter  shop       3   chaos/F L3      100%    100%        98%           98%
    fighter  shop       4   chaos/F L4      100%    100%       100%          100%
    arcanist shop       1   order/F L1       93%     50%        96%           45%
    arcanist shop       2   order/F L2      100%     83%        98%           82%
    arcanist shop       3   order/F L3      100%     90%       100%           90%
    arcanist shop       4   order/F L4      100%     93%       100%           93%
    fighter  shop       1   order/F L1      100%    100%       100%          100%
    fighter  shop       2   order/F L2      100%    100%       100%          100%
    fighter  shop       3   order/F L3      100%    100%       100%          100%
    fighter  shop       4   order/F L4      100%    100%       100%          100%
    arcanist starter    1   chaos/F L1      100%     47%       100%           47%
    arcanist starter    2   chaos/F L2      100%     78%        94%           73%
    arcanist starter    3   chaos/F L3      100%     92%        91%           83%
    arcanist starter    4   chaos/F L4      100%     93%        91%           85%
    fighter  starter    1   chaos/F L1      100%     93%        95%           88%
    fighter  starter    2   chaos/F L2      100%    100%        95%           95%
    fighter  starter    3   chaos/F L3      100%    100%        93%           93%
    fighter  starter    4   chaos/F L4      100%    100%        97%           97%
    arcanist starter    1   order/F L1      100%     38%        96%           37%
    arcanist starter    2   order/F L2      100%     70%        98%           68%
    arcanist starter    3   order/F L3       98%     80%        98%           77%
    arcanist starter    4   order/F L4      100%     93%        98%           92%
    fighter  starter    1   order/F L1      100%     85%       100%           85%
    fighter  starter    2   order/F L2      100%     98%       100%           98%
    fighter  starter    3   order/F L3      100%     98%       100%           98%
    fighter  starter    4   order/F L4      100%    100%       100%          100%

    class    kit      level  warden stage        fight1  fight2  warden(rested)  whole trial
    arcanist end       40   chaos/B L40     100%     98%        56%           55%
    arcanist end       50   chaos/A L50     100%    100%        55%           55%
    fighter  end       40   chaos/B L40     100%     90%        76%           68%
    fighter  end       50   chaos/A L50     100%     98%        76%           75%
    arcanist end       40   order/B L40     100%     93%        48%           45%
    arcanist end       50   order/A L50     100%     97%        45%           43%
    fighter  end       40   order/B L40     100%     92%        91%           83%
    fighter  end       50   order/A L50     100%    100%        83%           83%

`tests/balance/trial_sim.py` reproduces the tables (`python tests/balance/trial_sim.py 100 10 20 30 --class fighter --kit shop --goddess chaos`; `--set key=value` and `--tuning file.json` try other settings; `--kit end` for B and A).
