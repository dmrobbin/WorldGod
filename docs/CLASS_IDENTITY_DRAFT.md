# Class identity passives: first draft

One identity passive per combat class, unlocked at level 1. Every effect uses a key the enchantment system already knows
(`enchant_keys.py`), so each one can be validated the same way. All 30 are passives for now. Some could be actives (see
the end).

Rules used for this draft:
- Each effect is different from the class's current level-1 passive (most of those are crit, defence or dodge).
- Each effect fits the class's family and theme, and points at the class's later skills.
- Values stay small (5 to 12%), so level 1 is not a power spike.
- Effects that are not built yet need the engine to read them from skills as well as gear (see "Engine work").

## Martial (18)

| Class | Tier | Identity | Effect | Value | Description | Fits with |
|---|---|---|---|---|---|---|
| Brawler | basic | Haymaker | bludgeoning_bonus | 6% | Blows that bludgeon hit harder. | Brawler's Shove |
| Duelist | basic | Feint | fear_on_hit | 8% | Blows that land can leave the target afraid. | Duellist's Thrust |
| Pikeman | basic | Planted | root_on_struck | 10% | A foe that strikes the pikeman can be rooted, so it cannot retreat. | Pike Thrust |
| Reaver | basic | Rend | bleed_on_hit | 12% | Blows that land can open a bleed. | Reaver's Cut |
| Sentinel | basic | Watch | taunt_when_struck | 15% | When struck, the sentinel draws the next attacks to itself. | Sentinels Bash |
| Skirmisher | basic | Hit and Run | haste_when_struck | 10% | When struck, the skirmisher can move quicker in the next turn. | Skirmishers Cut |
| Swordsman | basic | Marked | mark_on_hit | 10% | Blows that land mark the target, so it takes more from the next. | Sword Strike |
| Blademaster | advanced | Cutting Edge | slashing_bonus | 8% | Slashing abilities hit harder. | Swift Cut |
| Fencing Master | advanced | Riposte | weaken_on_hit | 10% | Blows that land can weaken the target's attacks. | Measured Stance |
| Halberdier | advanced | Reach | piercing_bonus | 8% | Piercing abilities hit harder. | Halberd Hook |
| Juggernaut | advanced | Unstoppable | guard_when_struck | 10% | When struck, the juggernaut can gain a guard for a turn. | Juggernauts Momentum |
| Marauder | advanced | Plunder | lifesteal | 5% | Takes back a share of the damage it lands as hit points. | Looter |
| Shadowstalker | advanced | Ambush | blind_on_hit | 10% | Blows that land can blind the target. | Shadow Step |
| Shieldwall | advanced | Shield Wall | shield_when_struck | 12% | When struck, the shieldwall can gain a shield for a turn. | Iron Wall |
| Bastion (epic) | epic | Immovable | slow_on_struck | 10% | A foe that strikes the bastion can be slowed. | Stone Heart |
| Shadow Lord (epic) | epic | Lord of Shadow | fear_on_struck | 10% | A foe that strikes the shadow lord can be left afraid. | Unseen Hand |
| Titan (epic) | epic | Colossus | strength | 8% | Strength is 8% higher in every fight, which lifts the basic attack and every ability. | Mountain Frame |
| Warlord of Blades (epic) | epic | Commanding Strike | stun_on_hit | 6% | Blows that land can stun the target. | Command Of The Blade |

## Arcane (12)

| Class | Tier | Identity | Effect | Value | Description | Fits with |
|---|---|---|---|---|---|---|
| Conjurer | basic | Spark Mind | lightning_bonus | 6% | Lightning spells hit harder. | Spell Book |
| Enchanter | basic | Warm Voice | regenerate_when_struck | 10% | When struck, the enchanter can mend itself over a few turns. | Enchanters Hymn |
| Warder | basic | Wardstone | radiant_resist | 6% | Shrugs off part of any radiant damage taken. | Warder's Vigil |
| Illusionist | advanced | Phantasm | psychic_bonus | 6% | Psychic spells hit harder. | Mirror Image |
| Runesmith | advanced | Runed Edge | force_bonus | 6% | Force spells hit harder. | Runecraft |
| Spellbinder | advanced | Binding Word | silence_on_hit | 8% | Blows that land can silence the target. | Binding Oath |
| Spellblade | advanced | Blade and Spell | arcane_bonus | 6% | Arcane spells hit harder. | Arcane Sense |
| Ward Knight | advanced | Warden's Oath | fire_resist | 6% | Shrugs off part of any fire damage taken. | Ward Bulwark |
| Warlock | advanced | Pact | necrotic_bonus | 6% | Necrotic spells hit harder. | Corrupting Presence |
| Archmage (epic) | epic | Frost Mastery | frost_bonus | 8% | Frost spells hit harder. | Mana Sea |
| Voidweaver (epic) | epic | Silence Ward | silence_on_struck | 10% | A foe that strikes the voidweaver can be silenced. | Spell Book (focus) |
| Ward Sovereign (epic) | epic | Sovereign Aegis | radiant_bonus | 8% | Radiant spells hit harder. | Sovereign Bulwark |

## Coverage

- Damage types covered as bonuses: slashing, piercing, bludgeoning, fire, frost, lightning, arcane, force, radiant,
  necrotic, psychic. Void and poison are not covered yet.
- Statuses covered: bleed, fear, root, taunt, haste, guard, blind, slow, weaken, mark, silence, stun, shield, regenerate. Root works in combat (no retreat, no dodge).
  Burn, charm, vulnerable and poison are not covered yet.

## Engine work this needs

- Skill passives must be summed into the same places as gear for `<type>_bonus`, `<type>_resist`, lifesteal,
  `<status>_on_hit`, `<status>_on_struck`, `<status>_when_struck` and `stat_<X>`. Today only gear reads them.
- Each new key must be in `enchant_keys.py`, which the content check already enforces.

## Open questions

- Actives: some classes could take an active instead. An active must stay useful all level: scale it with a stat, and
  have it cost mana instead of running out. Which of these should be actives?
- Void and poison, plus burn, charm and vulnerable, are not covered. Should the next pass cover them?
