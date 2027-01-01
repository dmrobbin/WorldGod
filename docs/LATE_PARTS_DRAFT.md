# Late parts draft (T55)

Status: **BUILT (T55, 2027-01-01), approved by Daryl as drafted, with both options and the extra slots.** The text below is the draft as it was reviewed; the numbers after the build are in docs/MONSTERS_G12.md section 22. Every number below comes from a script that reads the current content and checks the drafted parts against `monsters.mutation_problems` on an in-memory copy.

## 1. The problem

A body of six slots holds at most 12 parts (a tier-1 part, then its tier-2 improvement). A normal climb to the Gorgon grows 3 parts at each of 4 evolutions, which is 12, so a Gorgon arrives with a full body and a player's bio-mass has nothing to buy. B and A stages may be dealt tier 3 (config `monsters.part_tiers`), but the only ordinary tier-3 parts are 8 monstrosity parts and Bone fortress (undead), and 13 of the 38 B and A stages have no special part to add one either. Two fixes, both approved: every tier-2 category part gets a tier-3 improvement (part 1), and each of the 13 stages with no special gets two (part 2).

How a body fills (the same greedy fill used for every number here): a slot takes a base part, then its improvement, then the improvement's improvement, each one a grow; a part already held is not offered again, so two slots of one kind (the Medusa's forelimbs and arms) need two different chains; a special part takes an open slot of its kind or replaces an ordinary part, so specials do not add to the count. A stage's `capacity` is the most grows its body can hold. A climb's `arrival` is 3 grows (`mutations_per_evolution`) for each evolution from a player's starting line, counted on the shortest and the longest road.

## 2. Survey: tier-2 parts with no tier-3 improvement

Pools a B or A stage can draw from, with the stages that draw them. `t2 with t3` counts tier-2 parts that already have a tier-3 part above them; `missing` is the rest, less the two slot-granting grafts (Twin heads, Gland cluster), which are a different kind of part and are left as they are.

| Pool | t1 | t2 | t3 today | t2 with t3 | missing | B and A stages that draw it |
|---|---|---|---|---|---|---|
| abomination | 2 | 2 | 0 | 0 | **2** | abomination |
| beast / ape | 5 | 5 | 0 | 0 | **5** | monkey_king, fire_kong, great_kong, ice_kong, thunder_kong |
| beast (the common beast parts) | 5 | 5 | 0 | 0 | **5** | 20 stages |
| beast / bird | 5 | 5 | 0 | 0 | **5** | gorgon, medusa, abomination, chimera, dark_eagle, death_vulture |
| beast / bug | 3 | 3 | 0 | 0 | **3** | ant_general, queen |
| beast / cat | 4 | 4 | 0 | 0 | **4** | dire_cat |
| beast / serpent | 3 | 3 | 0 | 0 | **3** | gorgon, medusa, great_serpent, wyrm |
| dragon | 6 | 6 | 0 | 0 | **6** | ancient_dragon, dragon, elder_dragon, great_serpent, wyrm |
| elemental | 9 | 6 | 0 | 0 | **6** | 9 stages |
| monstrosity / brood | 16 | 22 | 8 | 7 | **13** | rockjaw, brood_sovereign, guardian, queens_guard, web_matriarch, reaper |
| ooze / ooze | 3 | 3 | 0 | 0 | **3** | gold_slime |
| ooze / slime | 3 | 3 | 0 | 0 | **3** | gold_slime |
| undead | 6 | 7 | 1 | 1 | **6** | skeleton_lord |
| **Total** | | | | | **64** | |

Left out, with the reason: **aberration** (3 missing; no B or A stage uses it); **divine** (the hosts have no category parts, only their exclusive ones); **general** (6 tier-2 parts, a general pool and not a category or family one: offered below as option 1c). The **wolves** have no parts of their own family: they draw the beast pool (and the shadow wolves the elemental one), so they are covered by the beast and elemental rows and get their wolf flavour from the specials in part 2.

## 3. The sizing rule

Tier 1 to tier 2 grows a part by one step, and tier 3 is one more of the same step (tier 2 plus the step tier 2 took over tier 1):

- A number a chain already had (a stat, a percentage, armour) rises by the step it took at tier 2: defence 5% to 8% to **11%**; Strength 2 to 3 to **4**; dodge 5% to 8% to **11%**.
- A number that first appeared at tier 2 is added again: Hardened hide added 0.4 armour at tier 2, so Basalt hide has **0.8** (Crushing forelimbs added Constitution 1, so Siege forelimbs has Constitution **2**).
- A status part's chance rises 5 to 10 points (capped at 50%); its turns rise by 1 if they rose at tier 2 (capped at 4); its damage rises by the step it took at tier 2. A slow or a haste reads as the fixed share combat gives every slow or haste (`STATUS_SPEED_SHARE`), so only its chance and time rise. A weaken is capped at 35%.
- Rounding: stats to whole numbers (at least +1 over tier 2), armour to 0.1, percentages to 1%.

Where the chains already have a tier-3 part (the eight brood ones, Bone fortress) the new parts use the same step and stay at or under them (Living carapace, the top brood torso, is 8% defence, 2 armour and Constitution 4; Glacier blubber is 4 Constitution and 30% resistances). Nothing here is a jump: every new part is about a third again over the part it improves.

## 4. Part 1: the tier-3 improvements (64 parts)

Each row is a part with `pool: category`, `tier: 3`, the listed `family` and `category`, and `upgrades` set, so it uses the existing improvement chain: it is offered in the slot that holds its parent, as every tier-2 part is today. `adjective` (the one-word form used in a creature's name) is written at build from the label, as for the other parts. Fact lines are what `mutation_words` prints, the house voice.

### abomination (2)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| hurricane_wings | Hurricane wings | wings | storm_wings (Storm wings) | dodge 0.11 | +11% dodge. |
| rending_midlimbs | Rending midlimbs | midlimbs | clawed_midlimbs (Clawed midlimbs) | attack 0.11 | +11% basic attack damage. |

### beast / ape (5)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| bonesplitter_jaw | Bonesplitter jaw | head | crushing_jaw (Crushing jaw) | attack 0.11 | +11% basic attack damage. |
| bastion_chest | Bastion chest | torso | iron_chest (Iron chest) | stat_CON 4, armour_flat 1.0 | +4 Constitution, +1 armour. |
| colossus_arms | Colossus arms | forelimbs | mighty_arms (Mighty arms) | stat_STR 4, attack 0.08 | +4 Strength, +8% basic attack damage. |
| catapult_legs | Catapult legs | hindlimbs | coiled_legs (Coiled legs) | stat_DEX 4, dodge 0.08 | +4 Dexterity, +8% dodge. |
| vise_tail | Vise tail | tail | gripping_tail (Gripping tail) | dodge 0.08, stat_DEX 2 | +8% dodge, +2 Dexterity. |

### beast (the common beast parts) (5)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| basalt_hide | Basalt hide | torso | hardened_hide (Hardened hide) | defence 0.11, armour_flat 0.8 | +11% defence, +0.8 armour. |
| siege_forelimbs | Siege forelimbs | forelimbs | crushing_forelimbs (Crushing forelimbs) | stat_STR 4, stat_CON 2 | +4 Strength, +2 Constitution. |
| thundering_haunches | Thundering haunches | hindlimbs | driving_haunches (Driving haunches) | stat_DEX 4, dodge 0.04 | +4 Dexterity, +4% dodge. |
| scourge_tail | Scourge tail | tail | barbed_tail (Barbed tail) | on_hit_landed: bleed chance 0.35, 2 turns, amount 2 | On hit: 35% chance to make the target bleed for 2 damage a turn for 2 turns. |
| butcher_fangs | Butcher fangs | head | rending_fangs (Rending fangs) | on_hit_landed: bleed chance 0.4, 2 turns, amount 2 | On hit: 40% chance to make the target bleed for 2 damage a turn for 2 turns. |

### beast / bird (5)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| stormglide_wings | Stormglide wings | forelimbs | gliding_wings (Gliding wings) | dodge 0.11 | +11% dodge. |
| shearing_beak | Shearing beak | head | hooked_beak (Hooked beak) | crit_chance 0.04; on_hit_landed: bleed chance 0.4, 2 turns, amount 2 | On hit: 40% chance to make the target bleed for 2 damage a turn for 2 turns. |
| gutting_talons | Gutting talons | hindlimbs | raking_talons (Raking talons) | attack 0.11 | +11% basic attack damage. |
| armoured_keel | Armoured keel | torso | heavy_keel (Heavy keel) | stat_CON 4, stat_STR 2 | +4 Constitution, +2 Strength. |
| plumed_train | Plumed train | tail | fanned_tail (Fanned tail) | dodge 0.1 | +10% dodge. |

### beast / bug (3)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| pincer_mandibles | Pincer mandibles | head | crushing_mandibles (Crushing mandibles) | attack 0.06; on_hit_landed: bleed chance 0.4, 2 turns, amount 2 | On hit: 40% chance to make the target bleed for 2 damage a turn for 2 turns. |
| vaulting_legs | Vaulting legs | hindlimbs | jumping_legs (Jumping legs) | dodge 0.11 | +11% dodge. |
| lance_stinger | Lance stinger | tail | venom_stinger (Venom stinger) | poison_on_hit 0.2 | On hit: 20% chance to poison the target for 1 damage a turn for 3 turns. |

### beast / cat (4)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| ripper_claws | Ripper claws | forelimbs | gashing_claws (Gashing claws) | on_hit_landed: bleed chance 0.5, 2 turns, amount 2 | On hit: 50% chance to make the target bleed for 2 damage a turn for 2 turns. |
| ghost_paws | Ghost paws | hindlimbs | silent_paws (Silent paws) | dodge 0.2 | +20% dodge. |
| predator_eyes | Predator eyes | head | hawk_eyes (Hawk eyes) | crit_chance 0.11, crit_damage 0.1 | +11% critical chance, +10% critical damage. |
| killing_pounce | Killing pounce | torso | coiled_pounce (Coiled pounce) | attack 0.1; battle_start: haste chance None, 3 turns, amount 0.3 | At the start of the fight: gains 30% more speed for 3 turns. |

### beast / serpent (3)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| cobra_fangs | Cobra fangs | head | viper_fangs (Viper fangs) | on_hit_landed: poison chance 0.45, 2 turns, amount 1 | On hit: 45% chance to poison the target for 1 damage a turn for 2 turns. |
| vice_coil | Vice coil | body | constricting_coil (Constricting coil) | defence 0.2 | +20% defence. |
| shadow_slither | Shadow slither | tail | serpent_dash (Serpent dash) | dodge 0.2 | +20% dodge. |

### dragon (6)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| tyrant_horns | Tyrant horns | head | crowned_horns (Crowned horns) | armour_flat 1.4, crit_damage 0.1 | +1.4 armour, +10% critical damage. |
| inferno_maw | Inferno maw | head | furnace_maw (Furnace maw) | on_hit_landed: burn chance 0.4, 4 turns, amount 1 | On hit: 40% chance to burn the target for 1 damage a turn for 4 turns. |
| obsidian_scales | Obsidian scales | body | adamant_scales (Adamant scales) | defence 0.14, armour_flat 1.0 | +14% defence, +1 armour. |
| cloudrender_wings | Cloudrender wings | wings | great_wings (Great wings) | dodge 0.14 | +14% dodge. |
| sundering_talons | Sundering talons | claws | ripping_talons (Ripping talons) | on_hit_landed: bleed chance 0.45, 2 turns, amount 4 | On hit: 45% chance to make the target bleed for 4 damage a turn for 2 turns. |
| wrecking_tail | Wrecking tail | tail | mace_tail (Mace tail) | on_hit_taken: weaken chance 0.4, 2 turns, amount 0.3 | When struck: 40% chance to weaken the attacker, cutting their damage by 30% for 2 turns. |

### elemental (6)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| sun_core | Sun core | core | inferno_core (Inferno core) | fire_resist 0.5 | +50% fire resistance. |
| permafrost_core | Permafrost core | core | glacial_core (Glacial core) | cold_resist 0.5 | +50% cold resistance. |
| tempest_heart | Tempest heart | core | storm_heart (Storm heart) | dodge 0.15, crit_chance 0.06 | +15% dodge, +6% critical chance. |
| searing_fist | Searing fist | limbs | blazing_fist (Blazing fist) | attack 0.1; on_hit_landed: burn chance 0.4, 2 turns, amount 1 | On hit: 40% chance to burn the target for 1 damage a turn for 2 turns. |
| avalanche_fist | Avalanche fist | limbs | glacial_fist (Glacial fist) | on_hit_landed: slow chance 0.4, 2 turns, amount 0.3 | On hit: 40% chance to slow the target by 30% for 2 turns. |
| thunderclap_fist | Thunderclap fist | limbs | thunder_fist (Thunder fist) | on_hit_landed: stagger chance 0.25, 1 turns, amount 1 | On hit: 25% chance to stagger the target for 1 turn. |

### monstrosity / brood (13)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| apex_mind | Apex mind | head | overmind (Overmind) | stat_INT 4, stat_WIS 4 | +4 Intelligence, +4 Wisdom. |
| adamant_skull | Adamant skull | head | iron_skull (Iron skull) | armour_flat 1.1, blind_resist 0.2 | +1.1 armour, +20% blind resistance. |
| swarm_eyes | Swarm eyes | head | hive_eyes (Hive eyes) | dodge 0.09, crit_chance 0.04 | +9% dodge, +4% critical chance. |
| barbed_carapace | Barbed carapace | torso | spined_chitin (Spined chitin) | armour_flat 1.2; on_hit_taken: poison chance 0.25, 2 turns, amount 1 | When struck: 25% chance to poison the attacker for 1 damage a turn for 2 turns. |
| glacier_blubber | Glacier blubber | torso | thick_blubber (Thick blubber) | fire_resist 0.3, cold_resist 0.3, stat_CON 4 | +30% fire resistance, +30% cold resistance, +4 Constitution. |
| surging_regeneration | Surging regeneration | torso | swift_regeneration (Swift regeneration) | half_health: regenerate chance None, 3 turns, amount 7 | At half hit points: regenerates 7 hit points a turn for 3 turns. Once per fight. |
| corded_muscle | Corded muscle | arms | thick_muscle (Thick muscle) | stat_STR 4 | +4 Strength. |
| fortress_joints | Fortress joints | arms | reinforced_joints (Reinforced joints) | defence 0.11, dodge 0.04 | +11% defence, +4% dodge. |
| pressure_fluid | Pressure fluid | legs | hydraulic_fluid (Hydraulic fluid) | stat_DEX 4; battle_start: haste chance None, 2 turns, amount 0.3 | At the start of the fight: gains 30% more speed for 2 turns. |
| hair_trigger_reflex | Hair-trigger reflex | legs | coiled_reflex (Coiled reflex) | dodge 0.08 | +8% dodge. |
| lethal_barbs | Lethal barbs | right_hand | toxic_barbs (Toxic barbs) | poison_on_hit 0.2; on_hit_landed: poison chance 0.35, 2 turns, amount 1 | On hit: 35% chance to poison the target for 1 damage a turn for 2 turns. |
| cleaving_claws | Cleaving claws | right_hand | razor_claws (Razor claws) | crit_damage 0.16 | +16% critical damage. |
| harpoon_spines | Harpoon spines | left_hand | barbed_spines (Barbed spines) | on_hit_taken: slow chance 0.45, 3 turns, amount 0.5 | When struck: 45% chance to slow the attacker by 30% for 3 turns. |

### ooze / ooze (3)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| rebound_membrane | Rebound membrane | membrane | rubbery_membrane (Rubbery membrane) | dodge 0.1 | +10% dodge. |
| leaden_nucleus | Leaden nucleus | core | heavy_nucleus (Heavy nucleus) | stat_CON 4, armour_flat 1.0 | +4 Constitution, +1 armour. |
| battering_pseudopod | Battering pseudopod | pseudopod | crushing_pseudopod (Crushing pseudopod) | attack 0.1 | +10% basic attack damage. |

### ooze / slime (3)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| trembling_gel | Trembling gel | core | quivering_gel (Quivering gel) | defence 0.09, dodge 0.04 | +9% defence, +4% dodge. |
| clinging_pseudopod | Clinging pseudopod | pseudopod | adhesive_pseudopod (Adhesive pseudopod) | on_hit_landed: weaken chance 0.35, 2 turns, amount 0.2 | On hit: 35% chance to weaken the target, cutting their damage by 20% for 2 turns. |
| vitriolic_secretion | Vitriolic secretion | membrane | acidic_secretion (Acidic secretion) | on_hit_landed: poison chance 0.4, 4 turns, amount 1 | On hit: 40% chance to poison the target for 1 damage a turn for 4 turns. |

### undead (6)

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| marble_plating | Marble plating | torso | ossified_plating (Ossified plating) | armour_flat 1.1 | +1.1 armour. |
| grave_freeze | Grave freeze | arms | deep_freeze (Deep freeze) | on_hit_landed: slow chance 0.25, 4 turns, amount 0.5 | On hit: 25% chance to slow the target by 30% for 4 turns. |
| deathless_flesh | Deathless flesh | head | undying_flesh (Undying flesh) | half_health: regenerate chance None, 4 turns, amount 7 | At half hit points: regenerates 7 hit points a turn for 4 turns. Once per fight. |
| tomb_cold | Tomb cold | aura | deathly_cold (Deathly cold) | on_hit_taken: slow chance 0.4, 3 turns, amount 0.4 | When struck: 40% chance to slow the attacker by 30% for 3 turns. |
| relentless_legs | Relentless legs | legs | tireless_legs (Tireless legs) | stat_CON 4, dodge 0.04 | +4 Constitution, +4% dodge. |
| terror_gaze | Terror gaze | head | dread_gaze (Dread gaze) | first_hit_landed: weaken chance 0.5, 2 turns, amount 0.35 | On hit: 50% chance to weaken the target, cutting their damage by 35% for 2 turns. Once per fight. |

## 5. Findings and options (not in part 1 unless you say so)

**1b. The elemental aura slot cannot be improved.** Heat shimmer, Ice mist and Static field are tier-1 parts with no tier-2 part above them, so an elemental body's aura slot holds one grow, not three. Three tier-2 and three tier-3 parts fix it (6 parts):

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| scorching_haze | Scorching haze | aura | heat_shimmer | on_hit_taken: burn chance 0.3, 3 turns, amount 1 | When struck: 30% chance to burn the attacker for 1 damage a turn for 3 turns. |
| furnace_haze | Furnace haze | aura | scorching_haze | on_hit_taken: burn chance 0.4, 4 turns, amount 1 | When struck: 40% chance to burn the attacker for 1 damage a turn for 4 turns. |
| freezing_mist | Freezing mist | aura | ice_mist | on_hit_taken: slow chance 0.3, 3 turns, amount 0.4 | When struck: 30% chance to slow the attacker by 30% for 3 turns. |
| whiteout_mist | Whiteout mist | aura | freezing_mist | on_hit_taken: slow chance 0.4, 4 turns, amount 0.4 | When struck: 40% chance to slow the attacker by 30% for 4 turns. |
| charged_field | Charged field | aura | static_field | on_hit_taken: stagger chance 0.16, 1 turns, amount 1 | When struck: 16% chance to stagger the attacker for 1 turn. |
| storm_field | Storm field | aura | charged_field | on_hit_taken: stagger chance 0.2, 1 turns, amount 1 | When struck: 20% chance to stagger the attacker for 1 turn. |

**1c. The general pool stops at tier 2.** The trait slot every body has takes one general part and its improvement. Six tier-3 parts (same rule) would lift every body by one grow (6 parts):

| id | label | slot | upgrades | effect | fact line |
|---|---|---|---|---|---|
| rabid | Rabid | trait | savage | attack 0.1, crit_damage 0.1 | +10% basic attack damage, +10% critical damage. |
| brilliant | Brilliant | trait | cunning | stat_INT 4, stat_WIS 3, crit_chance 0.04 | +4 Intelligence, +3 Wisdom, +4% critical chance. |
| indomitable | Indomitable | trait | resilient | stat_CON 4, armour_flat 1.2 | +4 Constitution, +1.2 armour. |
| lightning | Lightning | trait | fleet | dodge 0.1, stat_DEX 2 | +10% dodge, +2 Dexterity. |
| merciless | Merciless | trait | predatory | crit_chance 0.08, crit_damage 0.12 | +8% critical chance, +12% critical damage. |
| immovable | Immovable | trait | unyielding | defence 0.1, stat_CON 2 | +10% defence, +2 Constitution. |

**High chains.** The cat and serpent chains start high (dodge 10% at tier 1, 15% at tier 2), so the rule takes them to 20% dodge on one part (Ghost paws, Shadow slither) and a serpent body's Vice coil to 20% defence. A full cat body could stack 20% dodge on its paws and 11% on its eyes. Say if you want those two chains capped at +5% over tier 2 (they already are) or lower.

**Grafts.** Twin heads and Gland cluster are tier-2 parts that grant a slot. They have no improvement today and get none here.

**Pins and fits.** A computer-grown B or A creature draws parts up to tier 3, so its template gains tier-3 parts where it had none. Building this changes the wild and dungeon digests (specimen bodies) and moves a few ladder fits by a few points; the build task re-fits them and reports the numbers.

## 6. Part 2: two special parts for each of the 13 stages (26 parts)

Each is `pool: exclusive`, `tier: 3`, `exclusive: <line>/<stage>`, in a slot the stage has, sized against the specials that stages of the same rating have (B: Kong's chest and Rib shield at +8% defence, Titan fists at +3 Strength; A: Stone skin and Shadow coat at +10 to 12%), and a little under the top stage of the same line where it has some.

### marrow_brood/guardian (B)

The shield-bearer of the brood: armour and a strong arm.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| bulwark_shell | Bulwark shell | torso | armour_flat 1.4, defence 0.06 | +1.4 armour, +6% defence. |
| tower_arm | Tower arm | arms | stat_STR 2, stat_CON 2 | +2 Strength, +2 Constitution. |

### marrow_brood/queens_guard (A)

The queen's honour guard: a royal carapace and killing claws.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| royal_carapace | Royal carapace | torso | defence 0.1, armour_flat 1.2 | +10% defence, +1.2 armour. |
| honour_guard_claws | Honour-guard claws | right_hand | crit_damage 0.12, crit_chance 0.04 | +12% critical damage, +4% critical chance. |

### evil_chicken/gorgon (B)

Heavy, six-legged and flightless: pillar legs and a skull that rings.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| pillar_legs | Pillar legs | hindlimbs | stat_STR 3, armour_flat 1.0 | +3 Strength, +1 armour. |
| bell_skull | Bell skull | head | on_hit_landed: stagger chance 0.2, 1 turns, amount 1 | On hit: 20% chance to stagger the target for 1 turn. |

### murder_pigeon/dark_eagle (B)

A diving raptor: a sharp eye and stooping wings.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| eagles_eye | Eagle's eye | head | crit_chance 0.08 | +8% critical chance. |
| stoop_wings | Stoop wings | forelimbs | dodge 0.08, attack 0.04 | +8% dodge, +4% basic attack damage. |

### dragon/dragon (B)

A young dragon: an ember crest and scale plate that shrugs off fire.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| ember_crest | Ember crest | head | on_hit_landed: burn chance 0.3, 2 turns, amount 2 | On hit: 30% chance to burn the target for 2 damage a turn for 2 turns. |
| emberscale_plate | Emberscale plate | body | defence 0.08, fire_resist 0.3 | +8% defence, +30% fire resistance. |

### dragon/elder_dragon (A)

An elder dragon: a horned crown and gilded scale.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| greathorn_crown | Greathorn crown | head | armour_flat 1.4, attack 0.06 | +1.4 armour, +6% basic attack damage. |
| gilded_scales | Gilded scales | body | defence 0.1, armour_flat 1.2 | +10% defence, +1.2 armour. |

### serpent_line/great_serpent (B)

A serpent long enough to wrap a cart: hollow fangs and banded coils.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| hollow_fangs | Hollow fangs | head | on_hit_landed: poison chance 0.3, 3 turns, amount 1 | On hit: 30% chance to poison the target for 1 damage a turn for 3 turns. |
| banded_coils | Banded coils | body | defence 0.08, stat_CON 2 | +8% defence, +2 Constitution. |

### dark_wolf_warrior/wolf_chieftain (B)

The warrior side of the pack: a mane and a banner tail.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| chieftains_mane | Chieftain's mane | torso | defence 0.06, attack 0.03 | +6% defence, +3% basic attack damage. |
| war_banner_tail | War-banner tail | tail | attack 0.05, stat_STR 2 | +5% basic attack damage, +2 Strength. |

### dark_wolf_shadow/night_paw (B)

The shadow side of the pack: a coat of gloom and dusk eyes.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| gloom_coat | Gloom coat | torso | dodge 0.08, stat_INT 1 | +8% dodge, +1 Intelligence. |
| dusk_eyes | Dusk eyes | head | crit_chance 0.06, stat_INT 2 | +6% critical chance, +2 Intelligence. |

### elemental_line/storm_elemental (B)

A knot of wind and thunder: a gale veil and a thunderhead core.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| gale_veil | Gale veil | aura | dodge 0.08 | +8% dodge. |
| thunderhead_core | Thunderhead core | core | crit_chance 0.05, stat_DEX 2 | +5% critical chance, +2 Dexterity. |

### elemental_line/primal_elemental (A)

A primal elemental: a heart of every element and a mantle that saps the attacker.

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| primal_heart | Primal heart | core | fire_resist 0.3, cold_resist 0.3, stat_INT 2 | +30% fire resistance, +30% cold resistance, +2 Intelligence. |
| rending_mantle | Rending mantle | aura | on_hit_taken: weaken chance 0.3, 2 turns, amount 0.2 | When struck: 30% chance to weaken the attacker, cutting their damage by 20% for 2 turns. |

### order_host/order_host_b (B)

Radiant and ordered (trial only).

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| bright_diadem | Bright diadem | head | stat_WIS 2, defence 0.03 | +2 Wisdom, +3% defence. |
| ordered_plumage | Ordered plumage | wings | armour_flat 1.0, dodge 0.02 | +1 armour, +2% dodge. |

### chaos_host/chaos_host_b (B)

Void-touched and broken-winged (trial only).

| id | label | slot | effect | fact line |
|---|---|---|---|---|
| fractured_diadem | Fractured diadem | head | stat_WIS 2, crit_chance 0.03 | +2 Wisdom, +3% critical chance. |
| ragged_plumage | Ragged plumage | wings | dodge 0.05, armour_flat 0.5 | +5% dodge, +0.5 armour. |

The two host stages are trial-only (a player never plays them), so their parts only change the bodies of the trial's foes; they are kept in to finish the list.

## 7. What each body holds, before and after

`arrival` is the grows a normal climb has made on reaching the stage (3 per evolution, shortest to longest road from a player's starting line). `now` is the body's capacity today; `1` is after part 1; `1+1b+1c` adds the two options. `spare` is `1` minus the longest arrival: the grows left to buy with bio-mass when the stage is reached (negative means the body fills before the climb's last evolution finishes). Specials are not counted (they replace an ordinary part).

| Stage | Rating | Slots | Arrival | Now | After 1 | After 1+1b+1c | Spare after 1 | |
|---|---|---|---|---|---|---|---|---|
| marrow_brood/guardian | B | 7 | 12 | 21 | 26 | 27 | +14 (+15 with 1b+1c) |  |
| marrow_brood/queens_guard | A | 7 | 15 | 21 | 26 | 27 | +11 (+12 with 1b+1c) |  |
| marrow_brood/brood_sovereign | A | 7 | 18 | 21 | 26 | 27 | +8 (+9 with 1b+1c) |  |
| spinner_brood/web_matriarch | B | 7 | 12 | 21 | 26 | 27 | +14 (+15 with 1b+1c) |  |
| stalker_brood/reaper | B | 7 | 12 | 21 | 26 | 27 | +14 (+15 with 1b+1c) |  |
| burrower_brood/rockjaw | B | 7 | 12 | 21 | 26 | 27 | +14 (+15 with 1b+1c) |  |
| skeleton/skeleton_lord | B | 6 | 9 | 12 | 17 | 18 | +8 (+9 with 1b+1c) |  |
| ant_worker/queen | A | 6 | 9 | 12 | 17 | 18 | +8 (+9 with 1b+1c) |  |
| ant_soldier/ant_general | B | 6 | 6 | 12 | 17 | 18 | +11 (+12 with 1b+1c) |  |
| evil_chicken/gorgon | B | 6 | 9-12 | 12 (full) | 17 | 18 | +5 (+6 with 1b+1c) |  |
| evil_chicken/medusa | A | 8 | 12-15 | 16 | 23 | 24 | +8 (+9 with 1b+1c) |  |
| manticore/chimera | B | 6 | 12 | 12 (full) | 17 | 18 | +5 (+6 with 1b+1c) |  |
| manticore/abomination | A | 11 | 12-15 | 18 | 26 | 27 | +11 (+12 with 1b+1c) |  |
| murder_pigeon/dark_eagle | B | 6 | 9 | 12 | 17 | 18 | +8 (+9 with 1b+1c) |  |
| murder_pigeon/death_vulture | A | 6 | 12 | 12 (full) | 17 | 18 | +5 (+6 with 1b+1c) |  |
| armed_ape/monkey_king | A | 6 | 9 | 12 | 17 | 18 | +8 (+9 with 1b+1c) |  |
| gorilla/great_kong | B | 6 | 9 | 12 | 17 | 18 | +8 (+9 with 1b+1c) |  |
| thunder_kong/thunder_kong | A | 9 | 12 | 17 | 24 | 27 | +12 (+15 with 1b+1c) |  |
| fire_kong/fire_kong | A | 9 | 12 | 17 | 24 | 27 | +12 (+15 with 1b+1c) |  |
| ice_kong/ice_kong | A | 9 | 12 | 17 | 24 | 27 | +12 (+15 with 1b+1c) |  |
| dragon/dragon | B | 6 | 9 | 12 | 17 | 18 | +8 (+9 with 1b+1c) |  |
| dragon/elder_dragon | A | 6 | 12 | 12 (full) | 17 | 18 | +5 (+6 with 1b+1c) |  |
| dragon/ancient_dragon | A | 6 | 15 | 12 (full) | 17 | 18 | +2 (+3 with 1b+1c) | tight |
| red_slime/gold_slime | B | 6 | 6 | 11 | 15 | 18 | +9 (+12 with 1b+1c) |  |
| serpent_line/great_serpent | B | 4 | 6 | 8 | 11 | 12 | +5 (+6 with 1b+1c) |  |
| serpent_line/wyrm | A | 4 | 9 | 8 (full) | 11 | 12 | +2 (+3 with 1b+1c) | tight |
| cat_line/dire_cat | A | 6 | 9 | 12 | 17 | 18 | +8 (+9 with 1b+1c) |  |
| dark_wolf_warrior/wolf_chieftain | B | 6 | 12 | 12 (full) | 17 | 18 | +5 (+6 with 1b+1c) |  |
| dark_wolf_warrior/wolf_king | A | 6 | 15 | 12 (full) | 17 | 18 | +2 (+3 with 1b+1c) | tight |
| dark_wolf_shadow/night_paw | B | 6 | 12 | 12 (full) | 17 | 18 | +5 (+6 with 1b+1c) |  |
| dark_wolf_shadow/umbral_wolf | A | 6 | 15 | 12 (full) | 17 | 18 | +2 (+3 with 1b+1c) | tight |
| elemental_line/storm_elemental | B | 4 | 6 | 7 | 9 | 12 | +3 (+6 with 1b+1c) |  |
| elemental_line/primal_elemental | A | 4 | 9 | 7 (full) | 9 | 12 | +0 (+3 with 1b+1c) | **FULL** |
| elemental_line/elemental_sovereign | A | 4 | 12 | 7 (full) | 9 | 12 | -3 (+0 with 1b+1c) | **FULL** |

**Full today (12 of 34 playable B and A stages, on the longest road to each):** gorgon, chimera, death_vulture, elder_dragon, ancient_dragon, wyrm, wolf_chieftain, wolf_king, night_paw, umbral_wolf, primal_elemental, elemental_sovereign. (The Gorgon is 9 on the short road, through the Adder, and 12 on the long one.)

**Still full on arrival after part 1:** elemental_line/primal_elemental (capacity 9, arrival 9-9), elemental_line/elemental_sovereign (capacity 9, arrival 12-12).

**Tight after part 1 (2 grows or fewer to spend):** ancient_dragon (+2), wyrm (+2), wolf_king (+2), umbral_wolf (+2).

The elemental line is the one that stays short: it has four slots (core, aura, limbs, trait), so even with tier 3 everywhere and both options its capacity is 12 and the Elemental Sovereign arrives with 12. The serpent line (head, body, tail, trait) holds 11 and the Wyrm arrives with 9. Giving those two bodies a slot each (or letting the elemental draw the beast limb slots) is a body change, not a part change, and is left for you to decide.

## 8. If you approve: the build

- 64 category parts (part 1), 26 specials (part 2), plus 6 + 6 if you take 1b and 1c. New ids and labels are all unused (checked against every existing part). Adjectives follow at build.
- Tests: `mutation_problems` stays empty (checked on a copy with everything added); the pool-size tests of `tests/test_g12_t7.py` and the top-stage special-count test are re-read for the 13 new stages' specials; a new test asserts every tier-2 category part in a pool a B or A stage draws has a tier-3 part, and every B and A stage has a special.
- Save step: the carried content takes the new parts, as `_adopt_bird_serpent` did for the bird parts; a creature's held parts are unchanged.
- Re-fit: computer-grown B and A templates gain tier-3 parts, so the ladder scales of the B and A stages are re-checked (they are already fitted with parts in them) and the wild and dungeon digests move; both are reported as in T54.

## 9. Questions for you

1. Take options 1b (elemental aura chains) and 1c (general tier 3)? 1c adds one grow to every body; 1b adds two to every elemental body.
2. The elemental and serpent lines have four slots each. Add slots, or leave them as the short bodies they are?
3. Any label you want changed (they are mine: Basalt hide, Siege forelimbs, Bonesplitter jaw and so on), or any special whose theme is wrong for the monster?
