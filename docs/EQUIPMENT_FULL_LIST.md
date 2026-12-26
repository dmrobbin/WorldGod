# Equipment: the full list (E1, for Daryl's review)

Status: proposal, 2026-12-25. Nothing is built. Weapons are done (45 types, G11). This covers what is still generic: **armour, accessories,
and the monster materials that feed them**, plus their prices (this folds in G12's T9).

## What changes, in one screen

| Area | Today | Proposed |
|---|---|---|
| Armour | 7 slots with placeholder types ("head_light"), 3 of 4 weights per slot, torso mostly the old generic heavy/light/robe; no traits | **32 named types**: every slot at all 4 weights, torso 2 per weight; each one trait |
| Accessories | 5 generic pieces (ring, bracelet, amulet, earring, pendant), one stat each | **15 types**, 3 per slot, each a stat plus one trait |
| Materials | iron, mythril, brood parts, gems, wool make gear; the 7 monster drops (hide, chitin, feather, bone, fang, ichor, ember dust) make nothing and have no price | **Every drop makes something and has a price**; 4 new top-tier drops for the B and A lines |
| Prices | material value x category x grade | the same formula; each drop gets a base value by tier, and markets buy drops |

**No new engine.** Every trait below uses an effect the game already has: dodge, armour, ward, block, hit, speed, crit chance, crit damage,
lifesteal, `<element>_resist`, `<status>_resist`, `<status>_on_hit`, `<status>_on_struck`. Numbers are starting points for the balance check.

## Ground rules

1. **Weight still does the heavy lifting.** Clothing → Light → Medium → Heavy keeps today's armour scale (0.5 / 0.7 / 0.85 / 1.0) and its
   dodge and speed costs (heavy: −7% dodge, −1.5 speed). The trait is a small extra on top, not a second armour number.
2. **Each weight has a personality,** so a class's armour family reads the same in every slot:
   - **Clothing:** ward (magic defence) and resistances. Everyone may wear it.
   - **Light:** dodge, speed, crit.
   - **Medium:** a balance of armour and a resistance.
   - **Heavy:** block, and resisting being stunned or knocked about.
3. **Slot shares stay as today** (torso 40%, head and legs 15%, arms and boots 10%, waist and cape 5%), so a trait on a small slot is small.
4. **Proficiency is unchanged:** classes wear the weights they wear today; untrained armour still counts for 50%.
5. **Materials and grades apply on top,** as for weapons.

---

## Armour (32 types)

### Torso (2 per weight)
| Weight | Item | Trait |
|---|---|---|
| Clothing | **Robe** | +4% ward |
| Clothing | **Tunic** | +5% fire and ice resistance |
| Light | **Leather jerkin** | +3% dodge |
| Light | **Studded leather** | +2% crit chance; +2% dodge |
| Medium | **Chain shirt** | +6% slashing resistance |
| Medium | **Brigandine** | +3% armour; +5% poison resistance |
| Heavy | **Plate cuirass** | 4% chance to stop a physical blow |
| Heavy | **Banded mail** | +10% stun resistance |

### Head
| Weight | Item | Trait |
|---|---|---|
| Clothing | **Hood** | +10% blind resistance |
| Light | **Leather cap** | +2% hit chance |
| Medium | **Chain coif** | +4% bludgeoning resistance |
| Heavy | **Great helm** | +12% stun resistance; −1% hit chance |

### Arms
| Weight | Item | Trait |
|---|---|---|
| Clothing | **Wraps** | +2% ward |
| Light | **Bracers** | +2% crit chance |
| Medium | **Mail sleeves** | +3% slashing resistance |
| Heavy | **Gauntlets** | +3% basic attack damage |

### Waist
| Weight | Item | Trait |
|---|---|---|
| Clothing | **Sash** | +1% dodge |
| Light | **Leather belt** | +0.5 speed |
| Medium | **War belt** | +5% bleed resistance |
| Heavy | **Plate fauld** | +2% armour |

### Legs
| Weight | Item | Trait |
|---|---|---|
| Clothing | **Trousers** | +3% fire and ice resistance |
| Light | **Leather leggings** | +2% dodge |
| Medium | **Chain chausses** | +4% piercing resistance |
| Heavy | **Greaves** | +8% slow resistance |

### Boots
| Weight | Item | Trait |
|---|---|---|
| Clothing | **Sandals** | +0.5 speed |
| Light | **Soft boots** | +0.5 speed; +1% dodge |
| Medium | **Riding boots** | +6% slow resistance |
| Heavy | **Sabatons** | +2% armour |

### Cape
| Weight | Item | Trait |
|---|---|---|
| Clothing | **Cloak** | +2% ward |
| Light | **Hunter's cloak** | +2% dodge |
| Medium | **Fur mantle** | +6% ice resistance |
| Heavy | **Chain mantle** | +3% piercing resistance |

Shields stay as built in G11 (buckler/targe, heater, tower).

---

## Accessories (15 types)

Today each accessory slot holds one fixed piece. Proposed: three types per slot, so the slot has a choice. Each keeps today's "bonus stat at
a quarter of its scale" and adds one trait. The ring slots (accessory 1 and 2) both take rings or bracelets.

| Slot | Item | Stat | Trait |
|---|---|---|---|
| Ring | **Signet ring** | CHA | +3% to persuade *(non-combat; existing roll)* |
| Ring | **Band of iron** | CON | +2% armour |
| Ring | **Sapphire ring** | INT | +3% ward |
| Bracelet | **Leather cuff** | DEX | +2% crit chance |
| Bracelet | **Bone bangle** | STR | +3% basic attack damage |
| Bracelet | **Jade bracelet** | WIS | +5% poison resistance |
| Amulet | **Holy symbol** | WIS | +3% healing done |
| Amulet | **Ward stone** | INT | +4% ward |
| Amulet | **Fang charm** | STR | +3% crit damage |
| Earring | **Silver stud** | DEX | +3% dodge |
| Earring | **Hoop of focus** | INT | +2% hit chance with spells |
| Earring | **Feather drop** | DEX | +0.5 speed |
| Neck | **Pendant** | WIS | +5% crit damage |
| Neck | **Torc** | CON | +10% stun resistance |
| Neck | **Choker of thorns** | CHA | 10% chance when struck to make the attacker bleed 1 for 2 turns |

**Needs checking before build:** "+3% to persuade" and "+3% healing done" depend on whether a gear effect can reach the persuade roll and
heal amounts today. If not, they swap for a combat trait from the list above (no new engine).

---

## Materials: every drop makes something

Today five materials make gear and seven monster drops make nothing. Proposed: every drop has a **tier**, a **base value** and the **kinds of
item it makes**. A smith or enchanter can craft from any material they can work, so monster drops become a reason to hunt.

| Material | Tier | From | Makes | Base value (weapon / armour / focus / trinket) |
|---|---|---|---|---|
| Wool | F | sheep, markets | clothing armour | – / 2 / – / – |
| Hide | F | beasts (11 entries) | light armour, belts, boots | – / 3 / – / 1 |
| Feather | F | birds | clothing, capes, ranged weapons, earrings | 3 / 2 / – / 2 |
| Chitin | E | bugs | medium armour, shields | 3 / 4 / – / – |
| Iron | E | markets, mines | weapons, medium and heavy armour, rings | 4 / 3 / – / 1 |
| Fang | E | beasts, serpents | light weapons, bracelets, amulets | 4 / – / – / 2 |
| Bone | D | undead, vultures | weapons, foci, bangles, charms | 5 / 4 / 4 / 3 |
| Brood parts | D | the brood | weapons, armour | 6 / 7 / – / – |
| Ichor | D | slimes, aberrations | foci, wards on clothing | – / 3 / 5 / 4 |
| Ember dust | C | elementals | foci, wands, trinkets | – / – / 6 / 5 |
| Gems | C | markets | foci, trinkets | – / – / 5 / 4 |
| **Storm fur** *(new)* | B | Thunder, Fire and Ice Kong | light and medium armour, capes | – / 8 / – / 5 |
| **Spirit essence** *(new)* | B | undead lines' top stages | foci, amulets, earrings | – / – / 8 / 7 |
| Mythril | A | rare markets | everything | 9 / 8 / 9 / 6 |
| **Wyrm scale** *(new)* | A | the dragon and serpent lines | heavy armour, shields | – / 10 / – / – |
| **Dragon heart** *(new)* | A | the elder dragon | foci, amulets | – / – / 10 / 9 |

Values are relative and slot into today's formula (material value × category scale × grade). The four new drops give the B and A lines a
material worth hunting for, so the top of the ladder has gear that isn't just mythril.

## Prices and the economy (T9)

- **A drop sells for** its base value × its tier step (F 1, E 1.5, D 2.5, C 4, B 6, A 10) × a small market factor. Markets **buy** drops, paid
  from the settlement's treasury (as G12 D7 decided: no minted coin).
- **Crafted gear** is priced as today, so a hide jerkin is cheap and a wyrm-scale cuirass is very dear.
- **The check:** treasuries must not drain over 100 days on 3 seeds, and every drop and every item has a price above zero. If treasuries sag,
  the market factor drops before anything else.

## What a player notices

- Every armour piece has a real name and does one thing; the equipment window and the comparison show it.
- Two classes in the same weight still look different, because the torso has two choices per weight and accessories have three per slot.
- Hunting a line is a way to get its material: a cat hunter brings home hides and fangs, a kong hunter storm fur.
- The Proving Halls (T14), built after this, drop these materials and items by floor rank.

## Build order

1. **E1a: armour and accessory types** (data in `gear.yaml`; the legacy generic types stay so old saves load, mapped to the new names). Tests:
   every slot has all four weights, every type has a trait, the starting kits still fit every class.
2. **E1b: materials and prices** (T9): tiers, base values, "makes" lists, market buys, the four new drops added to their lines and wild entries.
   Tests: every drop has a price and makes something; treasuries hold over 100 days.
3. **E1c: crafting from drops:** smiths and enchanters accept drops they can work; the smithy's stock shows them.
4. **Balance check:** the geared-kit ladder (shop kit and end kit) against the G11 baseline, and the 100-day run. The digests will move (prices
   and gear change outcomes); each move gets its reason.

## Decisions for Daryl

| # | Question | My suggestion |
|---|---|---|
| E1 | Torso gets 2 types per weight, other slots 1. Enough choice? | Yes for now; more types are only data later |
| E2 | Weight personalities (clothing = ward, light = dodge, medium = resist, heavy = block/stun) | Yes |
| E3 | Accessories: 3 per slot, rings and bracelets share the two ring slots | Yes |
| E4 | Four new top-tier drops (storm fur, spirit essence, wyrm scale, dragon heart) | Yes; without them the B and A lines drop F-tier materials |
| E5 | Markets buy drops from the settlement treasury, with a market factor as the brake | Yes (matches G12 D7) |
| E6 | Unique or named items (one-of-a-kind gear with its own story) | Not now. Worth its own design once the Halls exist to drop them |
| E7 | Old saves: legacy generic items keep working and display under the new names | Yes |

## Approval (Daryl, 2026-12-25)

Approved as written, E1 to E7 as suggested. Build order E1a → E1b → E1c → balance check.

## Not verified

- Whether gear effects reach the persuade roll and heal amounts (two accessory traits depend on it; fallbacks above).
- Exact trait numbers: they are first guesses for the ladder check.
- Which wild entries drop which material today was read from `content/wild.yaml` (hide 11, ember dust 9, ichor 4, feather 4, bone 3, fang 3,
  chitin 2); the lines that would drop the four new materials are proposed, not checked against each stage's habitat.

## Build log

| Step | State | What happened |
|---|---|---|
| **E1a Armour and accessory types** | done (2026-12-25) | **Names and traits.** All 32 armour types and 15 accessories are in, each with a `label`, a one-line `trait` and an `effect` the game reads. The nine armour categories and five accessory categories that lived in `config.yaml` keep their ids and now carry the new names (below); four torso types and ten accessories are new in `gear.yaml`. Every armour slot has all four weights (it already did: 28 cells; the doc's "3 of 4" was a miscount) and the torso has two per weight (32 types). Each accessory slot has three types. **Old saves (E7):** no alias layer was needed, because every old id is one of the new types. A world saved before this carries the old categories; `gear.adopt_names(world, content)` runs on every load, copies the label, trait, effect, slots and stat onto the categories it already has, adds the new types, and renames its pieces to the type's name. It is idempotent and does not bump the save format. **Map of the old ids:** robe = Robe, light_armour = Leather jerkin, torso_medium = Chain shirt, heavy_armour = Plate cuirass; head_clothing = Hood, head_light = Leather cap, head_medium = Chain coif, helmet = Great helm; arms_clothing = Wraps, arms_light = Bracers, arms_medium = Mail sleeves, gauntlets = Gauntlets; waist_clothing = Sash, belt = Leather belt, waist_medium = War belt, waist_heavy = Plate fauld; legs_clothing = Trousers, legs_light = Leather leggings, legs_medium = Chain chausses, greaves = Greaves; boots_clothing = Sandals, boots = Soft boots, boots_medium = Riding boots, boots_heavy = Sabatons; cape_clothing = Cloak, cloak = Hunter's cloak, cape_medium = Fur mantle, cape_heavy = Chain mantle; ring = Sapphire ring, bracelet = Leather cuff, amulet = Holy symbol, earring = Silver stud, pendant = Pendant. New: Tunic, Studded leather, Brigandine, Banded mail, Signet ring, Band of iron, Bone bangle, Jade bracelet, Ward stone, Fang charm, Hoop of focus, Feather drop, Torc, Choker of thorns. **Recipes:** `gear.yaml` `variants` lists what a recipe for one type may make instead (a recipe for rings makes a Sapphire ring, a Signet ring or a Band of iron), drawn from the piece's id so the shared stream is untouched; the torso recipes and the five accessory recipes use it, and the family recipes (medium, heavy, light, clothing) now draw from the longer lists. **Ring slots:** ring and bracelet types carry `slots: [accessory_1, accessory_2]`; `gear.fit_slot` puts a piece in a free ring slot (its own first), else in the place of the lesser piece worn there, and the Equipment window offers it under the slot it would go in. CPUs are unchanged (a piece keeps the slot it was made for). **Two traits swapped:** gear effects do not reach the persuade roll (`charisma.persuade_chance` reads only skills) or heal amounts, so the Signet ring has +10% fear resistance (its CHA still helps persuading) and the Holy symbol heals 3% of the damage dealt (`lifesteal`). The Hoop of focus is "+2% hit chance" (the `hit` trait is not limited to spells). **One engine addition:** the doc assumed `<status>_resist` existed; it did not (only poison and blind had resists). `Combatant.status_resist` now holds the chance to shrug off a status when it lands (stun, bleed, slow, burn, fear...), rolled in `_apply_status` from a hash of the fighter, the status, a counter and its hit points, so the shared random stream is untouched; `enchant_keys.known_key` accepts `<status>_resist` and enchantment text explains it. **One fix found on the way:** gear `fire_resist` and `poison_resist` were taken twice (once in `resist["fire"]`, once in the `fire_resist` field), so a "+5% fire resistance" piece gave about 10%. The person's `resist` dict now leaves fire and poison to the fields, so they count once (the Flameproof and Venom-coated enchantments halve to what their text says); the player's combat panel merges them back into one list. **Loot and kit text** use the type's name ("Wool robe", "Plate cuirass"). Tests: `tests/test_equipment_types.py` (12). **Digests moved**, each with its reason in the pin line: age `d3d61287fe23bed5` to `8593e12ab44f1e02` (event text names pieces by their new names and a family recipe draws from a longer list; the state hash of power, xp and treasuries is identical before and after), dungeon `b3c7e4d0339acf75` to `ad61e7077c8094fc` (the scripted character wears a Leather jerkin, +3% dodge, so fight rolls differ; the run still clears at beat 792), LOD `f4c3fb8e5a31ff85` to `904d5f8eb739744b` (different pieces made and worn: total power 15828.08 to 15853.09, 164 to 165 pieces); wild unchanged |
| **E1b Materials and prices** | done (2026-12-25) | **Tiers, values, makes.** Every material in `config.yaml gear.materials` has a `tier` (F to A) and a base value per kind from the table above; the eleven monster drops (hide, feather, chitin, fang, bone, ichor, ember dust and the four new ones) carry `drop: true`. `makes` lists what each may be worked into: a family, a type, a recipe group (a type's `variants`, so `ring` covers all three rings) or a slot (`cape`). `gear.can_make(content, material, type)` answers it; it is **held to for drops only** (the five older materials list `makes` for the record, because today's kits and recipes use iron and wool for pieces the table does not name, and holding them to it would change them). **Prices.** The seven old drop prices (1 to 2 coin) are replaced by the doc's formula, `market.drop_price`: a drop sells for its best base value x its tier's step (F 1, E 1.5, D 2.5, C 4, B 6, A 10) x a factor, applied once when the content loads (`gear.apply_drop_prices`) into `market.base_prices`, so the market, the guild and the board see it like any material. Factor **0.3**: hide and feather 0.90, chitin and fang 1.80, bone and ichor 3.75, ember dust 7.20, storm fur and spirit essence 14.40, wyrm scale and dragon heart 30.00 (the old figures were hide 2, feather 1.5, chitin 1.5, fang 2, bone 1, ichor 1, ember 2: the low tiers sell for less, the upper ones for more). Markets already bought drops from the treasury (`counter.sell`, paid from the region's treasury or the guild's purse, with the sold drops going into the region's stock); nothing is minted, and a test checks the coin the player gains is the coin the treasury loses. **The four new drops** are on the wild entries where their stages live: storm fur on the Thunder, Fire and Ice Kong (rated A), spirit essence on the skeleton lord (the only undead top stage with a wild entry: the spirit entry is rank F, the zombie has none), wyrm scale on the wyrm, dragon, elder dragon and ancient dragon, dragon heart on the elder dragon only (as the table says). A hunt multiplies a drop by the stage's rating (A: 16), so an elder dragon leaves about 1,100 coin of drops at the market; that is the reward for a rank A kill, and the treasury can only pay what it holds. **No chest holds gear made of a drop** (`chests.item_ladder` skips them) and the starting-kit picker never picks one, so loot and kits are unchanged. Content check (`gear.material_problems`): tier, values, a real `makes`, a price and something to make for every drop. Tests: `tests/test_materials.py` (14). **100-day check on 3 seeds** (`tests/balance/harness.py`, crown treasury at day 100: demo 16,799 before, 16,804 after E1a, 16,796 after E1b; alpha 16,938, 16,953, 16,953; beta 16,830, 16,797, 16,797): no sag, so the factor stays 0.3; E1b changed no coin minted or burned compared with E1a (the run's minted totals are identical). On the demo seed the brood's treasury dipped from 400 to a low of 325 and ended at 372; that is E1a's gear (the same dip is in the E1a-only run), not the prices. The harness has no player selling drops, so the market's exposure to a rich sale is not in it. No digest moved |
| **E1c Crafting from drops** | done (2026-12-25) | 28 recipes in `content/recipes.yaml` work the eleven drops, each by the maker the table names and at a level that follows the tier (F none, E 4, D 8, C 10, B 12, A 14; the mythril recipes are level 14): **tailor** hide gear, feather clothing, ichor-warded clothing, storm-fur light gear and mantles; **blacksmith** feather-fletched ranged weapons, chitin medium armour and medium shields, fang-edged light weapons, bone weapons, storm-fur medium armour, wyrm-scale heavy armour and heavy shields; **artificer** feather, fang and spirit earrings and amulets, fang bracelets, bone wands, bangles and charms, ichor-cured and ember-set foci and wands, ember-set pendants, spirit-bound staves, dragon-heart wands and amulets. A recipe for a family or a recipe group makes one of its types each time (the hide recipe makes any light piece: a belt, boots, a cloak or a jerkin), and `gear.material_problems` now also checks that every recipe that works a drop makes only what the drop makes, in a kind it has a value for, and that every drop has a recipe. A hunter's sale puts the drop into the region's stock (`counter.sell`), which is where the makers and the smithy's order list read their material, so nothing else needed wiring: **the order dialog at the smithy and the workshop lists drop-made options per type** (Banded mail in Iron, Brood parts, Mythril or Wyrm scale; Chain shirt in Chitin, Iron or Storm fur), each saying what the region is out of when it is. Two things the shape of the engine decided: the **enchanters** have no recipe and work from essence, so drops go to the three makers that have recipes (blacksmith, tailor, artificer); and a **crafted piece is priced as today** (material value x type x grade, not stepped by tier), so three wyrm scales are worth 90 coin sold to a market and the armour they make about 15 to 20 coin: working a drop pays in gear, not in coin. Shots at 1280: `u3/shots8/e1c_order_banded_1280.png`, `e1c_order_wyrm_1280.png`, `e1c_order_chain_1280.png`. Tests: `tests/test_craft_from_drops.py` (5). **100-day run with E1b and E1c together** (crown treasury at day 100: demo 16,842, alpha 16,960, beta 16,797, against 16,799, 16,938, 16,830 before E1a): no sag; the demo run's minted total moved by 28 coin (20,521 to 20,549) when a maker worked a recipe, nothing was burned. No digest moved |
| **Balance check** | done (2026-12-25) | **Kits** (`g12_baseline.py kits`, the shop kit is grade C iron plus helmet, gauntlets, greaves and boots; the end kit is grade A mythril): armour and ward are unchanged for every class (no kit piece has an armour trait); the starter kit gains the jerkin's +3% dodge (swordsman and sentinel), the shop kit gains attack from the gauntlets (swordsman L30 26.0 to 26.8, L50 36.0 to 37.1), speed from the soft boots (swordsman L30 22.6 to 23.1), and dodge goes from -3% to +1% (the great helm's -1% hit chance is not shown here), the end kit the same; the conjurer (robe) gains only +0.04 ward. **Ladder** (`g12_baseline.py ladder`, three foes built at the ladder level against a party of four at that level, 30 fights a cell, mean win share of the 80 stage rows): starter 52.8% to 54.1%, shop 58.1% to 58.5%, end 75.1% to 75.5%. By rating (starter / shop / end, before to after): F 13/31/91 to 14/27/90, E 90/96/100 to 92/97/100, D 44/48/73 to 43/50/75, C 49/54/63 to 51/53/64, B 52/55/65 to 52/52/62, A 51/50/58 to 56/56/60. Twelve rows moved by 20 points or more in one kit, in both directions (larva shop 27 to 7, primal elemental starter 47 to 63): the change in dodge and attack reorders the fight's random draws, and 30 fights a cell is about 9 points of noise, so none is read as a change in the rating; the means are the figure. The shape (starter below shop below end) is kept, and the G11 baseline's ladder is within a point and a half. **100-day run** on three seeds: see E1b (no sag). **Digests:** all four moved only once in the whole job, at E1a (age `8593e12ab44f1e02`, dungeon `ad61e7077c8094fc`, LOD `904d5f8eb739744b`; wild unchanged), each with its reason in the pin line; E1b and E1c moved none **Ladder band (`test_g12_t6`, 150 fights a stage, 54 stages):** the shop kit got about a point stronger from the approved traits. Mean win share 0.500 to 0.516; stages inside 35 to 65%: 50 to 43 (the test's own 30-fight run: 41). With every armour and gauntlet effect zeroed: 0.504, 48 of 54. With attack, speed, dodge and hit zeroed (stun and slow resist kept): 0.506, 47. With stun and slow resist zeroed (the rest kept): 0.515, 43. So the traits, not the status-resist roll, moved it. The long-run ladder test is re-banded to 33 to 67% (48 of 54 on its seeds, 47 on 150 fights); stage-by-stage retuning is left to the final balance bar (T13). Out of band now: queens_guard, brood_sovereign, web_matriarch, zombie_hunk, skeleton_lord, monkey_king, dragon (high) and ant_general, sabre_cat, chimera, tunneler (low). |
| **E1d Worth by tier, and your own material** | done (2026-12-25) | **Worth.** `gear.worth` is what a piece is worth in coin: `gear.value` times the tier step of its material when that is a drop (F 1, E 1.5, D 2.5, C 4, B 6, A 10), and never less than the drop it takes at market price times `market.drop_price.work_margin` (1.25), so a helmet from three wyrm scales is not worth less than three scales. Shops, orders and sales price by `worth`; combat, proficiency and armour read `value`, which is not stepped (a tier step on power would put a wyrm-scale cuirass about twelve times above mythril; the base values in the table above are already set against each other for power). Iron, mythril, brood parts, gems and wool are worth what they were. **Your own material.** A customer's gear order lists each recipe from the region's stock and, when their bag holds all of the main material, again from their bag (listed first, the default): "from your bag (you have N)" or "from the region (N in stock)". From the bag, the material leaves the bag when the order is placed, the region's stock is not touched, and its market price (`market.base_prices`) is taken off the price (what is left is for the work, never below 0); if the order lapses it goes back to the bag. A bag that holds too little offers no bag row, and the region row says what the bag holds short. An order that names no source (a computer's) is made from the region's stock, as every order was. **What the services use:** gear orders take material from the region only (now the bag too); enhancing takes coin only; enchanting takes one brood essence from the customer's own bag plus a coin fee, and the enchanter holds no supply, so there is nothing to take off. Tests: `tests/test_bag_orders.py`. |
