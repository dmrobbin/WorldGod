Proposed Arcane Combat class line
I’d build this as a battlefield-control caster: a combatant who wins through precision, debilitating magic, and sustained pressure rather than simply having the highest raw spell damage.

The progression would be:
Basic
Conjurer

A combat-trained caster who learns to shape arcane energy into reliable attacks and tactical effects.


Advanced
Warlock

A specialist in destructive and corrupting magic, trading flexibility for powerful debuffs and damage over time.


Epic
Voidweaver

A master of void and arcane manipulation who dismantles opponents through vulnerability, control, and concentrated magical force.


I’m treating the existing conjurer, warlock, and spellblade entries as important context, not assuming those classes should be overwritten. The line below is a proposed direction; the exact class names and skill IDs can be adjusted to fit your existing content.
1. Class identity and progression
The line uses the existing Arcane family and Combat caste. It also uses the existing INT-based caster model, staff/orb proficiency, and wizard archetype.
Field	Conjurer	Warlock	Voidweaver
Tier	Basic	Advanced	Epic
Family	Arcane	Arcane	Arcane
Caste	Combat	Combat	Combat
Archetype	wizard	wizard	wizard
Mana stat	INT	INT	INT
Mana multiplier	1.5	2	2.5
Side	None	Chaos	Chaos
Primary role	Damage and setup	Damage over time and debuffs	Control and burst damage

Stat grades
Stat	Conjurer	Warlock	Voidweaver
STR	D	D	E
DEX	C	D	D
CON	D	D	D
INT	B	A	A
WIS	C	C	B
CHA	D	C	C

The Voidweaver gets A INT and B WIS because it should be an exceptionally powerful caster without being quite as fragile as a pure academic mage.
Equipment
All three classes:
- Wear: right_hand, torso
- Proficient: staff, orb, robe, ring, bracelet, cloak
- Forbidden: heavy_armour, light_armour, shield, martial_weapon
- Mana stat: INT
This keeps the line distinct from the existing Spellblade, which can use martial weapons and light armour.
Class prerequisites
Conjurer — Basic

No prerequisites.

Warlock — Advanced
tier: advanced
training_cost: 40
prerequisites:
  level: 8
  stats: {INT: 14}
  skills: [firebolt]


This follows the existing Warlock prerequisite in your class data.

Voidweaver — Epic
tier: epic
training_cost: 100
prerequisites:
  level: 25
  stats: {INT: 18, WIS: 14}
  skills: [void_mastery]


Requires a living Arcane trainer. void_mastery will be the Warlock's unique core skill at level 80.

2. Combat identity
The line should have a recognizable mechanical identity at every tier.
Conjurer — Learn to shape magic
- Reliable single-target damage.
- Fire and arcane damage.
- Early access to burn and slow.
- A little defensive utility.


Warlock — Make magic linger
- Poison, burn, weaken, and vulnerability.
- Damage-over-time specialization.
- Stronger debuffs than the Conjurer.
- Sacrifices some immediate damage for longer fights.


Voidweaver — Control the battlefield
- Void and arcane damage.
- Powerful single-target attacks.
- Stun, silence, and vulnerability.
- Defensive shields and mana-efficient passives.


A key balance principle: the Warlock should be better at weakening an enemy over several turns, while the Voidweaver should be better at exploiting those weaknesses with concentrated damage.
3. Arcane family core skills
The class guide calls for roughly two thirds of a class's skills to come from its family, with the remaining third being class specialties. Family skills are retained on reclass, so these should represent the fundamentals of arcane magic rather than the signature mechanics of any one class.

The following are proposed additions to the Arcane family. arcane_bolt and firebolt are already referenced in your class data; the rest are new proposals.
Level	Skill ID	Kind	Effect
1	arcane_bolt	Active	Basic arcane attack
11	mana_sense	Passive	+5% strength
21	elemental_attunement	Passive	+5% fire damage
31	arcane_focus	Passive	+5% arcane damage
41	mana_efficiency	Passive	+5% strength
51	elemental_mastery	Passive	+5% frost damage
61	warding_runes	Passive	+5% ward
71	void_attunement	Passive	+5% void damage
81	greater_focus	Passive	+8% arcane damage
91	arcane_perfection	Passive	+10% strength

These are deliberately modest because family skills accumulate across reclasses. They should not make every Arcane character a specialist in every element.
Family active skill additions
These are useful shared abilities that can be learned by all three classes.
Skill	Ability	Mana	Target	Effect
firebolt	firebolt	5	one_enemy	INT fire damage, burn
frost_shard	frost_shard	6	one_enemy	INT frost damage, slow
arcane_burst	arcane_burst	10	one_enemy	INT arcane damage
mana_barrier	mana_barrier	8	self	Shield
lightning_lance	lightning_lance	12	one_enemy	INT lightning damage

These are family-level skills, not Warlock or Voidweaver specialties. The line's own skills will build on them.

4. Conjurer: Basic class
Role: An offensive caster who learns to combine elemental attacks with simple battlefield disruption.

The Conjurer should be a good entry point for a combat caster. It should have enough variety to make choices in battle, but should not yet have the powerful debuff combinations of the Warlock.
Conjurer skill progression
Level	Skill	Kind	Description
1	conjurer_training	Passive	+5% strength
3	arcane_missile	Active	Reliable single-target arcane damage
4	arcane_missile_ii	Upgrade	Improves Arcane Missile
6	flame_surge	Active	Fire damage with a chance to burn
8	flame_surge_ii	Upgrade	Improves damage and burn
9	elemental_guard	Passive	+5% ward
12	frost_bind	Active	Frost damage and slow
12	frost_bind_ii	Upgrade	Improves slow duration
15	spell_precision	Passive	+5% arcane damage
16	spell_precision_ii	Upgrade	Improves arcane damage bonus
18	charged_bolt	Active	Stronger arcane damage, higher mana cost
20	charged_bolt_ii	Upgrade	Improves damage
21	elemental_balance	Passive	+5% elemental damage
24	arcane_surge	Active	Strong arcane attack
24	arcane_surge_ii	Upgrade	Improves damage
27	mana_reserve	Passive	+5% strength
28	mana_reserve_ii	Upgrade	Improves strength bonus
30	scorching_ray	Active	Fire damage and burn
32	scorching_ray_ii	Upgrade	Improves burn damage
33	spell_hardening	Passive	+5% ward
36	shattering_bolt	Active	Arcane damage and vulnerability
36	shattering_bolt_ii	Upgrade	Improves vulnerability
39	elemental_mastery	Passive	+5% fire damage
40	elemental_mastery_ii	Upgrade	Improves fire damage bonus
42	glacial_spike	Active	Frost damage and slow
44	glacial_spike_ii	Upgrade	Improves damage
45	arcane_resilience	Passive	+5% strength
48	arcane_resilience_ii	Upgrade	Improves strength bonus
51	overcharged_spell	Active	High-damage arcane attack
52	overcharged_spell_ii	Upgrade	Improves damage
54	elemental_affinity	Passive	+5% fire damage
56	elemental_affinity_ii	Upgrade	Improves fire damage bonus
57	concentrated_blast	Active	Powerful single-target arcane attack
60	concentrated_blast_ii	Upgrade	Improves damage
63	spell_warding	Passive	+5% ward
64	spell_warding_ii	Upgrade	Improves ward bonus
66	burning_orbit	Active	Fire damage and burn
68	burning_orbit_ii	Upgrade	Improves burn
69	master_conjurer	Passive	+8% strength
72	mana_cascade	Active	Arcane damage with a high mana cost
72	mana_cascade_ii	Upgrade	Improves damage
75	elemental_saturation	Passive	+8% elemental damage
76	elemental_saturation_ii	Upgrade	Improves elemental damage bonus
78	frozen_collapse	Active	Frost damage and slow
80	frozen_collapse_ii	Upgrade	Improves damage
81	arcane_mastery	Passive	+8% arcane damage
84	arcane_mastery_ii	Upgrade	Improves arcane damage bonus
87	prismatic_bolt	Active	Powerful arcane damage
88	prismatic_bolt_ii	Upgrade	Improves damage
90	elemental_overload	Passive	+10% elemental damage
92	elemental_overload_ii	Upgrade	Improves elemental damage bonus
93	grand_conjuration	Active	Very strong single-target arcane damage
96	grand_conjuration_ii	Upgrade	Improves damage
99	conjurers_legacy	Legendary Passive	+12% strength
100	master_of_elements	Legendary Active	Powerful elemental attack

Important: This is a proposed full skill schedule, not a claim that all of these skills currently exist in your data. The upgrade entries are separate learnable skills, and each replaces the earlier version as described in the guide.
Conjurer ability concepts
The active abilities should use the following effects. The scale values are initial balance proposals, not values taken from your existing ability data.
Ability	Damage type	Stat	Scale	Target	Mana	Effects
arcane_missile	arcane	INT	0.8	one_enemy	4	—
flame_surge	fire	INT	0.9	one_enemy	6	burn
frost_bind	frost	INT	0.7	one_enemy	7	slow
charged_bolt	arcane	INT	1.2	one_enemy	9	—
arcane_surge	arcane	INT	1.4	one_enemy	12	—
scorching_ray	fire	INT	1.1	one_enemy	10	burn
shattering_bolt	arcane	INT	1.0	one_enemy	11	vulnerable
glacial_spike	frost	INT	1.2	one_enemy	12	slow
overcharged_spell	arcane	INT	1.7	one_enemy	17	—
concentrated_blast	arcane	INT	1.8	one_enemy	18	—
burning_orbit	fire	INT	1.5	one_enemy	17	burn
mana_cascade	arcane	INT	2.0	one_enemy	22	—
frozen_collapse	frost	INT	1.6	one_enemy	19	slow
prismatic_bolt	arcane	INT	2.1	one_enemy	23	—
grand_conjuration	arcane	INT	2.4	one_enemy	28	vulnerable
master_of_elements	fire	INT	2.5	one_enemy	30	burn

The Conjurer's active abilities are intentionally mostly single-target. This is consistent with your combat design's preference for martial and focused combat skills over widespread attacks.
5. Warlock: Advanced class
Role: A caster who specializes in curses, damage over time, and weakening enemies before finishing them.

The Warlock's signature mechanic is Corruption. It does not require a new combat resource or a new status effect. It is expressed through existing burn, poison, weaken, and vulnerable statuses.
Warlock signature passive
warlock_pact — Core Passive
- +10% strength.
- Reserves 8 mana while switched on.
- This is the Warlock's core passive, so it is retained as a core skill on reclass.
This should be the class's defining passive. Its higher mana reservation is the trade-off for the stronger bonuses.
Warlock skill progression
Level	Skill	Kind	Description
1	pact_training	Passive	+5% void damage
3	curse_bolt	Active	Arcane damage and weaken
4	curse_bolt_ii	Upgrade	Improves damage and weaken
6	soul_scorch	Active	Fire damage and burn
8	soul_scorch_ii	Upgrade	Improves burn
9	corrupting_presence	Passive	+5% strength
12	venomous_hex	Active	Poison damage and stacking poison
12	venomous_hex_ii	Upgrade	Improves poison
15	dark_insight	Passive	+5% void damage
16	dark_insight_ii	Upgrade	Improves void damage bonus
18	crippling_curse	Active	Arcane damage and weaken
20	crippling_curse_ii	Upgrade	Improves weaken
21	pact_of_power	Passive	+5% strength
24	blight	Active	Poison damage and stacking poison
24	blight_ii	Upgrade	Improves poison
27	siphon_essence	Active	Damage and self-regeneration
28	siphon_essence_ii	Upgrade	Improves damage and regeneration
30	hexed_wound	Passive	+5% poison damage
32	hexed_wound_ii	Upgrade	Improves poison damage bonus
33	nightfire	Active	Fire damage and burn
36	nightfire_ii	Upgrade	Improves burn
39	dread_curse	Passive	+5% strength
40	dread_curse_ii	Upgrade	Improves strength bonus
42	soul_rot	Active	Poison damage and weaken
44	soul_rot_ii	Upgrade	Improves damage and weaken
45	warlock_mastery	Passive	+8% void damage
48	warlock_mastery_ii	Upgrade	Improves void damage bonus
51	devouring_hex	Active	Arcane damage and vulnerability
52	devouring_hex_ii	Upgrade	Improves vulnerability
54	infernal_blood	Passive	+5% fire damage
56	infernal_blood_ii	Upgrade	Improves fire damage bonus
57	pestilence	Active	Poison damage and stacking poison
60	pestilence_ii	Upgrade	Improves poison
63	black_flame	Passive	+8% fire damage
64	black_flame_ii	Upgrade	Improves fire damage bonus
66	soul_collapse	Active	Arcane damage and vulnerability
68	soul_collapse_ii	Upgrade	Improves damage
69	pact_mastery	Passive	+8% strength
72	abyssal_plague	Active	Poison damage and weaken
72	abyssal_plague_ii	Upgrade	Improves damage and weaken
75	corruption_mastery	Passive	+8% poison damage
76	corruption_mastery_ii	Upgrade	Improves poison damage bonus
78	soul_flare	Active	Fire damage and burn
80	soul_flare_ii	Upgrade	Improves damage and burn
81	void_mastery	Core Passive	+10% void damage
84	void_mastery_ii	Upgrade	Improves void damage bonus
87	malefic_burst	Active	Powerful void damage and vulnerability
88	malefic_burst_ii	Upgrade	Improves damage
90	master_of_corruption	Passive	+10% poison damage
92	master_of_corruption_ii	Upgrade	Improves poison damage bonus
93	soul_annihilation	Active	Powerful void damage
96	soul_annihilation_ii	Upgrade	Improves damage
99	warlocks_legacy	Legendary Passive	+12% strength
100	pact_of_the_abyss	Advanced Legendary Active	Powerful void damage and vulnerability

void_mastery is the key skill for the Voidweaver prerequisite. It is a family-core skill and should remain available after reclassing.
Warlock ability concepts
Ability	Damage type	Stat	Scale	Target	Mana	Effects
curse_bolt	arcane	INT	0.9	one_enemy	7	weaken
soul_scorch	fire	INT	1.0	one_enemy	8	burn
venomous_hex	poison	INT	0.7	one_enemy	9	poison
crippling_curse	arcane	INT	1.1	one_enemy	10	weaken
blight	poison	INT	1.0	one_enemy	12	poison
siphon_essence	necrotic	INT	0.8	one_enemy	12	regenerate on self
nightfire	fire	INT	1.3	one_enemy	13	burn
soul_rot	poison	INT	1.2	one_enemy	15	poison, weaken
devouring_hex	void	INT	1.3	one_enemy	16	vulnerable
pestilence	poison	INT	1.4	one_enemy	18	poison
soul_collapse	arcane	INT	1.6	one_enemy	19	vulnerable
abyssal_plague	poison	INT	1.6	one_enemy	21	poison, weaken
soul_flare	fire	INT	1.8	one_enemy	22	burn
malefic_burst	void	INT	2.0	one_enemy	25	vulnerable
soul_annihilation	void	INT	2.3	one_enemy	28	—
pact_of_the_abyss	void	INT	2.6	one_enemy	32	vulnerable

The Warlock is deliberately not given many all-enemy attacks. Its strength comes from stacking effects on one dangerous target.

6. Voidweaver: Epic class
Role: A master of void magic who specializes in disabling and destroying powerful opponents.

The Voidweaver should feel like a major step up from the Warlock. It gains access to silence and stun, alongside the damage and vulnerability mechanics it already understands.
Voidweaver signature passive
voidweaver_resonance — Core Passive
- +12% void damage.
- Reserves 12 mana while switched on.
The Voidweaver's identity is built around void damage, but it should still have access to arcane damage to avoid becoming helpless against enemies with void resistance.
Voidweaver skill progression
Level	Skill	Kind	Description
1	voidweaver_training	Passive	+5% void damage
3	void_lance	Active	Single-target void damage
4	void_lance_ii	Upgrade	Improves damage
6	dimensional_cut	Active	Arcane damage and vulnerability
8	dimensional_cut_ii	Upgrade	Improves damage
9	void_guard	Passive	+5% ward
12	null_field	Active	Void damage and weaken
12	null_field_ii	Upgrade	Improves weaken
15	spatial_mastery	Passive	+5% void damage
16	spatial_mastery_ii	Upgrade	Improves void damage bonus
18	singularity	Active	Powerful void damage
20	singularity_ii	Upgrade	Improves damage
21	rift_resilience	Passive	+5% strength
24	void_chains	Active	Void damage and slow
24	void_chains_ii	Upgrade	Improves slow
27	spell_suppression	Active	Arcane damage and silence
28	spell_suppression_ii	Upgrade	Improves damage
30	dimensional_ward	Passive	+5% ward
32	dimensional_ward_ii	Upgrade	Improves ward bonus
33	gravity_well	Active	Void damage and slow
36	gravity_well_ii	Upgrade	Improves damage
39	void_attunement	Passive	+8% void damage
40	void_attunement_ii	Upgrade	Improves void damage bonus
42	black_hole	Active	Heavy void damage and vulnerability
44	black_hole_ii	Upgrade	Improves damage
45	arcane_dominion	Passive	+8% arcane damage
48	arcane_dominion_ii	Upgrade	Improves arcane damage bonus
51	reality_fracture	Active	Void damage and stun
52	reality_fracture_ii	Upgrade	Improves damage
54	void_reservoir	Passive	+8% strength
56	void_reservoir_ii	Upgrade	Improves strength bonus
57	dimensional_annihilation	Active	Powerful void damage
60	dimensional_annihilation_ii	Upgrade	Improves damage
63	nullification	Passive	+8% ward
64	nullification_ii	Upgrade	Improves ward bonus
66	event_horizon	Active	Void damage and vulnerability
68	event_horizon_ii	Upgrade	Improves damage
69	voidweaver_mastery	Passive	+10% void damage
72	world_rend	Active	Powerful void damage and weaken
72	world_rend_ii	Upgrade	Improves damage
75	perfect_concentration	Passive	+10% arcane damage
76	perfect_concentration_ii	Upgrade	Improves arcane damage bonus
78	abyssal_prison	Active	Void damage and stun
80	abyssal_prison_ii	Upgrade	Improves damage
81	voidweaver_resonance	Core Passive	+12% void damage
84	voidweaver_resonance_ii	Upgrade	Improves void damage bonus
87	collapse_reality	Active	Heavy void damage and vulnerability
88	collapse_reality_ii	Upgrade	Improves damage
90	master_of_the_void	Passive	+12% void damage
92	master_of_the_void_ii	Upgrade	Improves void damage bonus
93	absolute_zero	Active	Void damage and silence
96	absolute_zero_ii	Upgrade	Improves damage
99	voidweavers_legacy	Legendary Passive	+15% strength
100	the_final_rift	Advanced Legendary Active	Extremely powerful void damage and vulnerability

Voidweaver ability concepts
Ability	Damage type	Stat	Scale	Target	Mana	Effects
void_lance	void	INT	1.2	one_enemy	12	—
dimensional_cut	arcane	INT	1.1	one_enemy	12	vulnerable
null_field	void	INT	1.0	one_enemy	14	weaken
singularity	void	INT	1.7	one_enemy	18	—
void_chains	void	INT	1.2	one_enemy	16	slow
spell_suppression	arcane	INT	1.3	one_enemy	18	silence
gravity_well	void	INT	1.5	one_enemy	20	slow
black_hole	void	INT	2.0	one_enemy	24	vulnerable
reality_fracture	void	INT	1.8	one_enemy	24	stun
dimensional_annihilation	void	INT	2.2	one_enemy	28	—
event_horizon	void	INT	2.1	one_enemy	27	vulnerable
world_rend	void	INT	2.3	one_enemy	30	weaken
abyssal_prison	void	INT	2.0	one_enemy	30	stun
collapse_reality	void	INT	2.6	one_enemy	34	vulnerable
absolute_zero	void	INT	2.4	one_enemy	34	silence
the_final_rift	void	INT	3.0	one_enemy	40	vulnerable