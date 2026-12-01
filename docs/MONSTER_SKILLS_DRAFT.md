# Monster skills: draft

Target: every monster line has at least 10 skills in total (passive and active together). A class has 26 to 35 at level 100, so a third of that is about 10.

This draft covers the four single-stage lines first (undead spirit, blue slime, yellow slime, ant larva). Each line gets nine new skills, on top of its current one, so it reaches ten. Nothing here is in `content/` yet.

Notes on the draft:
- **Passives** use monster effect keys (`defence`, `dodge`, `attack`, `crit_chance`), at values in the range of existing monster passives.
- **Actives** reuse existing abilities where possible. Each new active also needs an action in `actions.yaml`, named after the skill, following the pattern of the existing ones.
- **Ids** are prefixed by the line, so they don't clash.
- **Mana costs** match the ability cost, which keeps them within a line's essence pool.

## Undead spirit (1 stage, rating F, essence 6)

Current: `hex` (active, mp 3).

| Skill | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|
| undead_shroud | passive | dodge +0.05 | | A shroud that slips past blows. |
| undead_chill | passive | defence +0.02 | | A cold that numbs the edges of a blow. +2% defence. |
| undead_fading | passive | dodge +0.04 | | Fades out of the way of a swing. |
| undead_restless | passive | attack +0.03 | | Restless energy in every blow. +3% attack. |
| undead_wail | active | dissonance | 3 | A wail that jars the hearing of the foes in the fight. |
| undead_grave_cold | active | garrote | 2 | A cold grip that strangles the foe. |
| undead_haunting | passive | crit_chance +0.03 | | Strikes from unseen angles. +3% critical chance. |
| undead_spectral_hold | passive | defence +0.03 | | A spectral hold on the body. +3% defence. |
| undead_unfinished | passive | attack +0.02 | | Refuses to be laid to rest. +2% attack. |

## Blue slime (1 stage, rating F, essence 6)

Current: `blue_slime` passive (gel skin).

| Skill | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|
| blue_ooze | active | quick_knife | 2 | A quick, sticky cut. 2 mana per use. |
| blue_soothe | active | mend | 3 | A cool ooze that heals an ally. 3 mana per use. |
| blue_slick | passive | dodge +0.03 | | Slides out of the way of blows. +3% dodge. |
| blue_thick | passive | defence +0.03 | | A thicker, wetter skin. +3% defence. |
| blue_engulf | passive | attack +0.02 | | Gathers a little more weight into each blow. +2% attack. |
| blue_cling | passive | defence +0.02 | | Clings to what hits it. +2% defence. |
| blue_wobble | passive | dodge +0.02 | | Hard to pin down. +2% dodge. |
| blue_bloat | passive | attack +0.03 | | Swells with each hit taken. +3% attack. |
| blue_drip | passive | crit_chance +0.02 | | Drips into the cracks of armour. +2% critical chance. |

## Yellow slime (1 stage, rating E, essence 10)

Current: `garrote` (active, mp 2).

| Skill | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|
| yellow_sting | active | power_strike | 3 | A heavy slap of acid. 3 mana per use. |
| yellow_acid | passive | attack +0.03 | | Acid in every blow. +3% attack. |
| yellow_spread | passive | defence +0.03 | | Spreads out to take the force of a blow. +3% defence. |
| yellow_shine | passive | crit_chance +0.03 | | Glints where the light hits it. +3% critical chance. |
| yellow_thin | passive | dodge +0.03 | | Thin enough to slip past a swing. +3% dodge. |
| yellow_rot | passive | attack +0.02 | | Rots through the armour of the foe. +2% attack. |
| yellow_puddle | passive | defence +0.02 | | Settles and steadies. +2% defence. |
| yellow_hiss | passive | crit_chance +0.02 | | A hiss that finds the weak point. +2% critical chance. |
| yellow_slurp | passive | dodge +0.02 | | Drags the blow aside. +2% dodge. |

## Black slime (1 stage, rating C, essence 24)

Current: `dissonance` (active, mp 4).

| Skill | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|
| black_pulse | active | shove | 2 | A heavy push of dark slime. 2 mana per use. |
| black_dense | passive | defence +0.05 | | Dense and hard to cut through. +5% defence. |
| black_drain | passive | attack +0.03 | | Pulls strength from what it touches. +3% attack. |
| black_smother | passive | dodge +0.03 | | Smothers the blow before it lands. +3% dodge. |
| black_deep | passive | crit_chance +0.03 | | Strikes from the dark. +3% critical chance. |
| black_void_skin | passive | defence +0.03 | | A skin that drinks light. +3% defence. |
| black_ichor | passive | attack +0.02 | | Stains each blow. +2% attack. |
| black_sink | passive | dodge +0.02 | | Sinks away from danger. +2% dodge. |
| black_cling | passive | defence +0.02 | | Clings to armour. +2% defence. |
| black_gorge | passive | attack +0.02 | | Gorges on what it hits. +2% attack. |

## Ant larva (1 stage, rating F, essence 6)

Current: `quick_knife` (active, mp 2).

| Skill | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|
| larva_nip | active | quick_knife | 2 | A quick nip that bleeds. 2 mana per use. |
| larva_wriggle | passive | dodge +0.03 | | Wriggles out of the way. +3% dodge. |
| larva_shell | passive | defence +0.03 | | A soft shell that hardens. +3% defence. |
| larva_hunger | passive | attack +0.02 | | Hungry for every blow. +2% attack. |
| larva_coil | passive | defence +0.02 | | Curls into a tight ball. +2% defence. |
| larva_quick | passive | dodge +0.02 | | Moves fast for its size. +2% dodge. |
| larva_grip | passive | attack +0.02 | | A grip that holds on. +2% attack. |
| larva_sense | passive | crit_chance +0.02 | | Senses the soft spots. +2% critical chance. |
| larva_tough | passive | defence +0.02 | | Toughens with each meal. +2% defence. |

## White slime (1 stage, rating C, essence 24)

Current: 2 skills (`mend` active and a passive). Add 8.

| Skill | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|
| white_glow | passive | defence +0.03 | | A pale sheen that turns blows. +3% defence. |
| white_purify | active | mend | 3 | A cleansing ooze that mends an ally. 3 mana per use. |
| white_chill | passive | dodge +0.03 | | Cool and hard to hold. +3% dodge. |
| white_pale | passive | attack +0.03 | | Pale power in each blow. +3% attack. |
| white_drift | passive | dodge +0.02 | | Drifts out of reach. +2% dodge. |
| white_hush | passive | defence +0.02 | | Quiets the blow. +2% defence. |
| white_gleam | passive | crit_chance +0.03 | | Finds the light in a foe. +3% critical chance. |
| white_soak | passive | defence +0.02 | | Soaks up a hit. +2% defence. |
| white_bloom | passive | attack +0.02 | | Blooms with each kill. +2% attack. |

## Ant scout (1 stage, rating D, essence 16)

Current: 2 skills (`ambush` active and a passive). Add 8.

| Skill | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|
| scout_sprint | passive | dodge +0.04 | | Quick over open ground. +4% dodge. |
| scout_sight | passive | crit_chance +0.03 | | Spots the weak point. +3% critical chance. |
| scout_nip | active | quick_knife | 2 | A quick, bleeding bite. 2 mana per use. |
| scout_lurk | passive | dodge +0.03 | | Keeps out of sight. +3% dodge. |
| scout_lunge | active | pounce | 2 | A short, quick leap. 2 mana per use. |
| scout_feeler | passive | attack +0.03 | | Feels out the foe first. +3% attack. |
| scout_shell | passive | defence +0.02 | | A light shell. +2% defence. |
| scout_run | passive | dodge +0.02 | | Runs off a blow. +2% dodge. |
| scout_jaw | passive | attack +0.02 | | Strong jaws. +2% attack. |

Note: `pounce` belongs to the cat line, so it would need sharing or replacing with a scout ability before use.

## Zombie (2 stages: zombie E, zombie hunk D; essence 12 and 18)

Current: 3 skills (`shamble` passive, `hunk_bulk` passive, `hunk_slam` active). Add 7, split across the two stages.

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| zombie_drag | zombie | active | shove | 2 | A slow drag that knocks the foe back. 2 mana per use. |
| zombie_rot | zombie | passive | attack +0.02 | | Rotting flesh strikes harder. +2% attack. |
| zombie_sway | zombie | passive | dodge +0.02 | | Sways out of a blow. +2% dodge. |
| zombie_hunk_stomp | zombie_hunk | active | power_strike | 3 | A heavy stomp. 3 mana per use. |
| zombie_hunk_stretch | zombie_hunk | passive | defence +0.03 | | Thick, tough flesh. +3% defence. |
| zombie_hunk_lurch | zombie_hunk | passive | attack +0.03 | | Lurches into each blow. +3% attack. |
| zombie_hunk_stiff | zombie_hunk | passive | defence +0.02 | | Stiffens on impact. +2% defence. |

## Worm (2 stages: worm D, bully worm A; essence 18 and 36)

Current: 3 skills (`raid_cut` and `shove` actives, one passive). Add 7, split across the two stages.

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| worm_coil | worm | passive | defence +0.02 | | Coils tight around a blow. +2% defence. |
| worm_tunnel | worm | passive | dodge +0.02 | | Slips underground. +2% dodge. |
| worm_bite | worm | active | quick_knife | 2 | A quick, bleeding bite. 2 mana per use. |
| worm_bulk | bully_worm | passive | defence +0.04 | | A thick, heavy body. +4% defence. |
| worm_crush | bully_worm | active | crushing_shove | 4 | Crushes the foe underground. 4 mana per use. |
| worm_thresh | bully_worm | passive | attack +0.03 | | Thrashes into each blow. +3% attack. |
| worm_thick | bully_worm | passive | crit_chance +0.02 | | Hard to pierce. +2% critical chance. |

## Grasshopper (2 stages: grasshopper C, devil hopper D; essence 26 and 18)

Current: 3 skills (`power_strike` active, two passives). Add 7.

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| hop_leap | grasshopper | passive | dodge +0.03 | | Springs out of the way. +3% dodge. |
| hop_kick | grasshopper | active | pounce | 2 | A leaping kick. 2 mana per use. |
| hop_wing | grasshopper | passive | attack +0.02 | | Sharp wings for each blow. +2% attack. |
| hop_devil | devil_hopper | passive | crit_chance +0.03 | | Strikes from unexpected angles. +3% critical chance. |
| hop_spring | devil_hopper | passive | dodge +0.03 | | Springs away from danger. +3% dodge. |
| hop_slam | devil_hopper | active | savage_leap | 4 | A heavy leap that stuns. 4 mana per use. |
| hop_hard | devil_hopper | passive | defence +0.03 | | Hardened shell. +3% defence. |

Note: `savage_leap` belongs to the cat line, so it would need sharing or replacing with a grasshopper ability.

## Red slime (2 stages: red slime C, gold slime B; essence 26 and 36)

Current: 3 skills (`firebolt` and `soul_scorch` actives, one passive). Add 7.

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| red_ember | red_slime | passive | attack +0.03 | | Burning in every blow. +3% attack. |
| red_glow | red_slime | passive | defence +0.02 | | A hot skin that turns blows. +2% defence. |
| red_flicker | red_slime | passive | dodge +0.02 | | Flickers out of reach. +2% dodge. |
| red_blaze | gold_slime | active | fire_bolt | 4 | A bolt of fire. 4 mana per use. |
| red_scald | gold_slime | passive | attack +0.03 | | Scalds whatever it touches. +3% attack. |
| red_molten | gold_slime | passive | defence +0.03 | | Molten skin. +3% defence. |
| red_cinder | gold_slime | passive | crit_chance +0.02 | | Finds the hot spot. +2% critical chance. |

Note: `fire_bolt` is the new elemental ability, so this line needs it wired up before the skill works.

## Green slime (2 stages: green slime C, silver slime C; essence 26 and 26)

Current: 3 skills (`frost_lance` and `quick_knife` actives, one passive). Add 7.

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| green_drip | green_slime | passive | defence +0.02 | | A slick green coat. +2% defence. |
| green_poke | green_slime | active | quick_knife | 2 | A quick jab. 2 mana per use. |
| green_slide | green_slime | passive | dodge +0.02 | | Slides off a blow. +2% dodge. |
| green_frost | silver_slime | active | frost_lance | 4 | A lance of cold. 4 mana per use. |
| green_chill | silver_slime | passive | defence +0.03 | | Cold armour. +3% defence. |
| green_mirror | silver_slime | passive | crit_chance +0.02 | | Reflects the light into a foe. +2% critical chance. |
| green_shine | silver_slime | passive | attack +0.03 | | Shines through each blow. +3% attack. |

## Ant soldier (2 stages: ant soldier B, ant general C; essence 36 and 26)

Current: 3 skills (`scythe_swing` active, two passives). Add 7.

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| soldier_guard | ant_soldier | passive | defence +0.03 | | A guarding stance. +3% defence. |
| soldier_jaw | ant_soldier | active | power_strike | 3 | A heavy bite. 3 mana per use. |
| soldier_march | ant_soldier | passive | attack +0.02 | | Marches into each blow. +2% attack. |
| soldier_general | ant_general | active | crushing_shove | 4 | A shove that stuns the foe. 4 mana per use. |
| soldier_iron | ant_general | passive | defence +0.04 | | Hard, iron-like armour. +4% defence. |
| soldier_command | ant_general | passive | attack +0.03 | | Strikes with a commander's force. +3% attack. |
| soldier_rally | ant_general | passive | dodge +0.02 | | Keeps out of reach in the press. +2% dodge. |

## Skeleton (3 stages; 5 skills now, add 5)

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| skel_rattle | skeleton | passive | dodge +0.02 | | Rattles out of a blow. +2% dodge. |
| skel_bone | skeleton | passive | defence +0.02 | | Bone that deflects. +2% defence. |
| skel_strike | skeleton_lord | passive | attack +0.03 | | A lord's strength in each blow. +3% attack. |
| skel_grip | skeleton_lord | passive | crit_chance +0.02 | | A bony grip. +2% critical chance. |
| skel_bash | skeleton_lord | active | shove | 2 | A bony shove. 2 mana per use. |

## Ant worker (3 stages, essence 60 at the top; 5 skills now, add 5)

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| worker_carry | ant_worker | passive | attack +0.02 | | Strong from carrying. +2% attack. |
| worker_dig | ant_worker | passive | defence +0.02 | | Tough from digging. +2% defence. |
| worker_bite | ant_worker | active | quick_knife | 2 | A quick, bleeding bite. 2 mana per use. |
| worker_tend | queen | passive | defence +0.03 | | Guards the nest. +3% defence. |
| worker_drive | queen | passive | attack +0.03 | | Drives the colony on. +3% attack. |

## Evil chicken (4 stages; 7 skills now, add 3)

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| chicken_peck | evil_chicken | passive | dodge +0.02 | | Pecks off a blow. +2% dodge. |
| chicken_flock | chimera | passive | attack +0.03 | | Strength of the flock. +3% attack. |
| chicken_talon | chimera | active | quick_knife | 2 | A raking talon cut. 2 mana per use. |

## Spinner brood (4 stages; 7 skills now, add 3)

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| spinner_thread | web_drone | passive | dodge +0.02 | | Hangs on a thread to slip a blow. +2% dodge. |
| spinner_silk | silk_spinner | passive | defence +0.03 | | Layers of silk. +3% defence. |
| spinner_web_snare | web_matriarch | active | hex | 3 | A web of hexes that weakens the foe. 3 mana per use. |

## Stalker brood (4 stages; 7 skills now, add 3)

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| stalker_shade | lurker | passive | dodge +0.03 | | Keeps to the shadows. +3% dodge. |
| stalker_hush | ambusher | passive | crit_chance +0.03 | | Strikes unseen. +3% critical chance. |
| stalker_prey | reaper | active | mark_for_death | 4 | Marks the foe for a deadly strike. 4 mana per use. |

## Burrower brood (4 stages; 7 skills now, add 3)

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| burrower_dig | burrow_grub | passive | defence +0.02 | | Hardened by digging. +2% defence. |
| burrower_mound | mound_back | passive | attack +0.03 | | Bursts up under a foe. +3% attack. |
| burrower_surge | rockjaw | active | pick_strike | 3 | A heavy strike from below. 3 mana per use. |

## Serpent (4 stages; 7 skills now, add 3)

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| serpent_hiss | hatchling | passive | crit_chance +0.02 | | A hiss that finds the weak point. +2% critical chance. |
| serpent_sting | adder | active | venom_fang | 2 | A quick venomous bite. 2 mana per use. |
| serpent_wind | great_serpent | passive | dodge +0.03 | | Coils and slips. +3% dodge. |

## Cat (4 stages; 8 skills now, add 2)

| Skill | Stage | Kind | Effect or ability | mp | Description |
|---|---|---|---|---|---|
| cat_stretch | kitten | passive | attack +0.02 | | A young cat's first strike. +2% attack. |
| cat_stalk | sabre_cat | passive | dodge +0.03 | | Creeps close unseen. +3% dodge. |
| cat_dire_sprint | dire_cat | passive | dodge +0.02 | | Sprints out of a blow. +2% dodge. |

## Checklist before anything goes into content

1. Check every effect key against `EFFECT_KEYS` in `monsters.py`.
2. Add an action for each new active in `actions.yaml`, named after the skill.
3. Keep skill ids unique across all monster lines.
4. Some abilities are shared between lines (`pounce`, `savage_leap`, `fire_bolt`), so check each one is reachable from its line.
5. Re-count skills per line, then re-run the power study.

## What the engine needs for these skills (checked)

- **Passives** use the keys `defence`, `dodge`, `attack`, `crit_chance`, `strength`, `ward` and `per_ally`. All of them are in the engine's monster effect list (`EFFECT_KEYS` in `monsters.py`). Nothing new is needed for these.
- **Actives** each name an ability and an action. All 87 active monster skills point at an ability and an action that exist in the content. Actions were added to `actions.yaml` alongside the skills.
- **Shared abilities** (`pounce`, `savage_leap`, `fire_bolt`) are reachable from any line that lists them, as Yanagi confirmed.
- **Passive switching:** a monster's passives only count once they are switched on. This is handled when a monster is built, but the path that switches them on after each evolution is still being checked by Yanagi. Until that is confirmed, the new passives may not count in the simulation.

No engine change is needed for the drafted skills beyond that check.
