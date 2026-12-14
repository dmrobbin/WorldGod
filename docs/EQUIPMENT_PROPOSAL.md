# Equipment proposal (for Daryl's review)

Status: proposal, 2026-12-14. Nothing is built. Today's gear has 18 generic categories ("martial weapon", "light armour", "robe"...).
This proposal replaces them with real item types, grouped into **families** that classes are proficient in.

## Ground rules

1. **Every class can fill every slot.** There is a **Clothing** weight in every armour slot that *everyone* may wear with no penalty, and every
   class has at least one weapon or focus family. Classes differ by which *better* families they are proficient in.
2. **Weights for armour:** Clothing → Light → Medium → Heavy. Heavier gives more armour, but less dodge and speed.
3. **Weapons come in families:** Light martial, Medium martial, Heavy martial (two-handed), Ranged, Off-hand, and for casters Wands and rods,
   Staves (two-handed), and Off-hand foci. Shields are Light, Medium or Heavy.
4. **Each item type gets its own small identity:** the stat it scales with, its damage type, and one trait. Materials (iron, mythril, brood
   parts, gems, wool...) and quality grades still apply on top, as today.
5. **Two-handed items** (heavy martial, staves, bows) fill both hands. Nothing goes in the off hand.
6. **Unskilled use stays allowed** at today's penalty (a weapon counts 70%, armour 50%), so nothing is ever unwearable.

Traits are a starting point for tuning. The numbers in brackets are rough proposals.

---

## Weapons

### Light martial (one hand · STR or DEX, whichever is higher)
| Item | Damage | Trait |
|---|---|---|
| Dagger | piercing | +crit chance (10%); fast |
| Rapier | piercing | +crit damage (+25%) |
| Short sword | slashing | +hit chance (5%) |
| Knuckles | bludgeoning | strikes twice per blow at 55% each |
| Claws | slashing | chance to cause bleed (15%) |
| Whip | slashing | reaches past a guard (ignores Protect/taunt) |
| War fan | slashing | +dodge (5%) |

### Medium martial (one hand · STR)
| Item | Damage | Trait |
|---|---|---|
| Longsword | slashing | balanced: +hit (3%) and +crit (3%) |
| Sabre | slashing | +speed (1) |
| Hand axe | slashing | chance to cause bleed (10%) |
| Mace | bludgeoning | ignores some armour (25%) |
| Flail | bludgeoning | ignores shields' block |
| Spear | piercing | strikes first in round 1 |
| War pick | piercing | +crit damage against armoured foes |

### Heavy martial (two hands · STR)
| Item | Damage | Trait |
|---|---|---|
| Greatsword | slashing | high damage; +crit (5%) |
| Greataxe | slashing | cleave: 40% of the blow to a second foe |
| Maul | bludgeoning | chance to stun (10%) |
| Halberd | slashing / piercing | +hit, strikes first in round 1 |
| Glaive | slashing | cleave: 30% to a second foe, +speed (1) |
| Pike | piercing | reach: foes that attack you take a counter (15%) |
| War scythe | slashing | chance to cause fear (10%) |

### Ranged (two hands unless noted · DEX)
| Item | Damage | Trait |
|---|---|---|
| Shortbow | piercing | fast; +hit (5%) |
| Longbow | piercing | high damage; slow |
| Crossbow | piercing | ignores some armour (30%) |
| Sling (one hand) | bludgeoning | cheap; chance to stun (5%) |
| Throwing knives (one hand) | piercing | +crit (10%) |
| Javelins (one hand) | piercing | heavy opening throw in round 1 |
| Blowgun (one hand) | piercing | chance to poison (20%) |

### Off-hand weapons (left hand · STR or DEX)
| Item | Damage | Trait |
|---|---|---|
| Parrying dagger | piercing | +dodge (5%), counter on a dodge |
| Main gauche | piercing | +block of a blow (10%) |
| Off-hand hatchet | slashing | adds 30% of its value to your blow |
| Sai | piercing | chance to disarm (lower the foe's attack 1 turn) |

### Shields (left hand)
| Weight | Items | Trait |
|---|---|---|
| Light | Buckler, Targe | +dodge (3%), +block (5%) |
| Medium | Round shield, Heater shield, Kite shield | +block (10%), armour |
| Heavy | Tower shield, Pavise | +block (15%), big armour, −speed |

### Caster foci
| Family | Items | Stat | Trait |
|---|---|---|---|
| Wands and rods (one hand) | Wand, Rod, Scepter, Ritual knife | INT | +spell power; ritual knife adds necrotic to the basic blow |
| Staves (two hands) | Staff, Quarterstaff, Greatstaff, Crook | INT (WIS for crook) | big spell power; quarterstaff also strikes as bludgeoning |
| Off-hand foci (left hand) | Orb, Tome, Holy symbol, Censer, Crystal, Lantern | INT / WIS | Orb +power, Tome +MP, Holy symbol +ward and healing, Censer +healing to allies, Crystal +crit on spells, Lantern +hit and ward vs darkness |

---

## Armour (one table per slot: Clothing / Light / Medium / Heavy)

| Slot | Clothing (everyone) | Light | Medium | Heavy |
|---|---|---|---|---|
| **Head** | Cap, Hood, Hat, Headband, Circlet, Wizard's hat | Leather cap, Padded coif | Chain coif, Kettle hat, Open helm | Great helm, Sallet, Close helm |
| **Torso** | Tunic, Shirt, Dress, Vest, Robe, Vestments | Padded jerkin, Leather armour, Studded leather | Chain shirt, Scale mail, Brigandine, Breastplate | Plate armour, Splint mail, Banded mail, Full plate |
| **Arms** | Gloves, Wraps, Bracers (cloth) | Leather gloves, Leather vambraces | Chain gauntlets, Splinted vambraces | Plate gauntlets, Plate vambraces |
| **Waist** | Sash, Rope belt, Cloth girdle | Leather belt, Tool belt | Studded belt, War belt | Plate tassets, Faulds |
| **Legs** | Trousers, Breeches, Skirt, Leggings | Leather leggings, Padded trousers | Chain chausses, Scale leggings | Plate cuisses, Plate greaves |
| **Feet** | Shoes, Sandals, Slippers | Soft boots, Leather boots | Reinforced boots, Chain boots | Sabatons, Plate boots |
| **Cape** | Cloak, Shawl, Scarf, Mantle | Travel cloak, Hooded cloak | Fur mantle, Lined cloak | War cloak, Tabard |

Mage and priest "armour" is Clothing with magical value: robes, vestments and wizard's hats keep today's ward and MP bonuses, so casters don't need weight.

## Accessories (everyone, no proficiency)
| Slot | Items |
|---|---|
| Ring (×2 accessory slots) | Band, Signet ring, Seal ring, Gem ring |
| Bracelet (accessory slots) | Bangle, Cuff, Chain bracelet, Charm bracelet |
| Amulet | Amulet, Talisman, Locket, Prayer beads |
| Earring | Stud, Hoop, Drop earring |
| Neck | Pendant, Torc, Choker, Necklace |

---

## Proficiencies by class line

Every class is also proficient in **Clothing** in every slot, and in **all accessories**. Advanced and epic classes keep their basic line's
proficiencies and add what is listed.

| Line (basic → advanced → epic) | Weapons | Armour weight | Shields |
|---|---|---|---|
| Swordsman → Blademaster → Warlord of Blades | Light, Medium, Heavy martial | up to Heavy | — |
| Brawler → Juggernaut → Titan | Knuckles, Claws, Medium martial (mace, flail), Heavy martial (maul) | up to Heavy | — |
| Pikeman → Halberdier | Spear, Pike, Halberd, Glaive, Medium martial | up to Heavy | Medium |
| Sentinel → Shieldwall → Bastion | Medium martial | up to Heavy | Light, Medium, Heavy |
| Reaver → Marauder | Light and Medium martial, Hand axe, Greataxe, Throwing knives | up to Medium | — |
| Duelist → Fencing Master | Rapier, Short sword, Dagger, War fan, Off-hand weapons | up to Light | Light |
| Skirmisher → Shadowstalker → Shadow Lord | Light martial, Ranged, Off-hand weapons | up to Light | — |
| Conjurer → Warlock / Spellblade → Voidweaver / Archmage | Wands and rods, Staves, Off-hand foci (Spellblade adds Light and Medium martial and up to Medium armour) | Clothing | — |
| Enchanter → Illusionist / Spellbinder | Wands and rods, Staves, Off-hand foci | Clothing | — |
| Warder → Runesmith / Ward Knight → Ward Sovereign | Wands and rods, Staves, Off-hand foci (Ward Knight adds Medium martial) | Clothing (Ward Knight up to Heavy) | Ward Knight: Medium, Heavy |
| Priest lines (priest, acolyte, shrine keeper, preacher, missionary, cantor → high priest, inquisitor, evangelist → saint, grand inquisitor) | Staves, Holy symbol, Censer, Mace, Wands and rods | Clothing, Light (Inquisitor up to Medium) | Inquisitor: Light |
| Noble lines (bard, herald, courtier, scholar, steward, young noble, court page → troubadour, spymaster, magistrate, prince/princess → …) | Rapier, Dagger, War fan, Tome; Spymaster adds Throwing knives, Blowgun | Clothing, Light | — |
| Landed squire | Longsword, Sabre, Spear | up to Medium | Light, Medium |
| Villager | Dagger, Sling, Quarterstaff, Crook, Hand axe | Clothing, Light | — |
| Farmer → Estate Master | Hand axe, War scythe, Crook, Sling, Quarterstaff | Clothing, Light | — |
| Hunter → Huntmaster | Light martial, Ranged, Spear | up to Light | — |
| Blacksmith → Forgemaster | Medium martial, Maul | up to Heavy | Medium |
| Healer → Physician | Staves, Holy symbol, Censer, Wands | Clothing | — |
| Innkeeper → Tavern Lord | Mace, Dagger, Quarterstaff | Clothing, Light | — |
| Tailor → Master Tailor | Dagger, Rapier, Wands | Clothing, Light | — |

## What this needs to build (for later)
- Content: the item types above (about 130), with their family, slot, weight, stat, damage type and trait, plus starting kits per class.
- Engine: weight classes on armour (armour, dodge and speed by weight), two-handed items, off-hand weapons, the few new traits (cleave, double
  strike, reach, disarm, block).
- Smithing and recipes: which crafter makes which family (smith: martial, shields, medium and heavy armour; tailor: clothing, light armour,
  cloaks; enchanter or gem cutter: foci and accessories).
- Saves: old items map to the nearest new type (martial weapon → longsword, light weapon → short sword, staff → staff, robe → robe...).
