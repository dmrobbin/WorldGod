"""The designer: one page for drafting classes, skills and abilities, which exports a YAML draft for review.

The page is generated from the current content, so its lists (stats, archetypes, abilities, skills, effect keys) are the
real ones. Open reports/designer/index.html in a browser. Drafts are kept in the browser, and exported as a YAML file.
The draft is not loaded by the game; it is for review before anything is written to content/.

    python simulate.py designer
"""
from __future__ import annotations

import json
from pathlib import Path

from .combat import DAMAGE_TYPES

STATS = ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
GRADES = ["A", "B", "C", "D", "E", "F"]
CASTES = [("", "No caste (monsters)"), ("laborer", "Laborer"), ("noble", "Noble"), ("combat", "Combat")]
TIERS = ["basic", "advanced", "epic", "hybrid"]
SIDES = [("", "None"), ("order", "Order"), ("chaos", "Chaos"), ("neutral", "Neutral")]
GEAR = [("any", "Any gear"), ("none", "No gear needed"), ("focus", "A focus (staff or orb)"),
        ("heavy_armour", "Heavy armour"), ("light_weapon", "A light weapon"), ("shield", "A shield")]
TARGETS = ["one_enemy", "all_enemies", "one_ally", "all_allies", "self"]
STATUSES = [
    ("stun", "Loses the next action"), ("bleed", "Damage at the start of each turn"),
    ("burn", "Damage at the start of each turn, and extra from fire"),
    ("poison", "Damage at the start of each turn, stacking"), ("slow", "Speed reduced"),
    ("haste", "Speed raised"), ("weaken", "Attack reduced"), ("vulnerable", "Takes more damage from every type"),
    ("shield", "Absorbs damage before hit points"), ("regenerate", "Heals at the start of each turn"),
    ("fear", "Cannot attack; may only defend or flee"), ("charm", "Attacks its own side"),
    ("silence", "Cannot use abilities"), ("blind", "The hit chance is reduced"),
    ("taunt", "Must be attacked, and must attack, the taunter"), ("mark", "The next hit does more damage"),
    ("guard", "Takes the damage aimed at an ally"),
]
EFFECTS = [
    ("strength", "Strength", "Adds to strength in every battle, whatever the role."),
    ("attack", "Attack", "Adds to attack when the fighter attacks. For martial classes and spellblades only."),
    ("defence", "Defence", "Adds to defence when the fighter defends. Dodging is defence."),
    ("per_ally", "Shield wall", "Adds defence for each other defender who has the same skill."),
    ("rally", "Rally", "Lifts their side when they lead. Scales with charisma above 15."),
    ("craft", "Craft", "Raises the grade of what they make, some of the time."),
    ("recruit", "Recruit", "Adds to the chance a commoner joins them."),
    ("persuade", "Persuade", "Adds to the chance a persuasion works."),
    ("ward", "Ward", "Adds to the ward against magic."),
    ("dodge", "Dodge", "Chance to avoid a blow that would have landed."),
    ("crit_chance", "Critical chance", "Adds to the chance each blow is critical. The base is 5%."),
    ("crit_damage", "Critical damage", "Adds to the extra damage of a critical blow. The base is 50%."),
    ("yield", "Yield", "Raises what the land around them produces, up to the cap for the region."),
    ("provision", "Provision", "Covers this share of their food from their region's own stock, for free."),
] + [(t, t.title(), f"Adds to the damage of their {t} abilities.") for t in DAMAGE_TYPES]


# Starter drafts for every kind of entry. Load them with "Load examples" on the page, then edit them like any other draft.
# They use the same shape the draft stores: a class, a skill (owned by a class, a family, or a monster line and stage),
# an ability, and a monster line whose stages each list the requirements and growth they start with.
EXAMPLES = {
    "classes": {
        "fighter": {
            "tier": "basic", "caste": "combat", "family": "martial", "side": "neutral", "mana_stat": "WIS",
            "training_cost": 10, "archetype": "guard",
            "grades": {"STR": "C", "DEX": "C", "CON": "C", "INT": "E", "WIS": "E", "CHA": "D"},
            "wear": ["right_hand", "left_hand", "torso"],
            "proficient": ["martial_weapon", "shield", "light_armour"],
            "learns": [{"level": 3, "skill": "shield_stance"}],
            "notes": "Example basic class. The first step for anyone who wants to fight.",
        },
        "knight": {
            "tier": "advanced", "caste": "combat", "family": "martial", "side": "order", "mana_stat": "WIS",
            "training_cost": 40, "archetype": "guard",
            "grades": {"STR": "B", "DEX": "D", "CON": "B", "INT": "E", "WIS": "D", "CHA": "D"},
            "wear": ["right_hand", "left_hand", "torso", "head"],
            "proficient": ["martial_weapon", "shield", "heavy_armour", "helmet"],
            "prereq": {"level": 8, "stats": {"STR": 14}, "classes": {"swordsman": 3}},
            "learns": [{"level": 8, "skill": "oath_strike"}],
            "notes": "Example advanced class. Needs to have reached level 3 as a swordsman, and a strong STR.",
        },
        "swordsmaster": {
            "tier": "epic", "caste": "combat", "family": "martial", "side": "order", "mana_stat": "WIS",
            "training_cost": 80, "archetype": "guard",
            "grades": {"STR": "A", "DEX": "C", "CON": "B", "INT": "D", "WIS": "E", "CHA": "D"},
            "wear": ["right_hand", "left_hand", "torso"],
            "proficient": ["martial_weapon", "light_weapon", "shield"],
            "prereq": {"level": 16, "stats": {"STR": 16, "DEX": 14}, "classes": {"swordsman": 8}},
            "learns": [{"level": 16, "skill": "sword_mastery"}],
            "notes": "Example epic class. Needs the knight's Oath Strike and high STR and DEX.",
        },
    },
    "skills": {
        "shield_stance": {
            "label": "Shield Stance", "kind": "passive", "class": "fighter", "level": 3, "effect": {"defence": 0.05},
            "gear": "shield", "description": "Holding a shield steady, the fighter takes less from each blow.",
            "notes": "Example skill for the fighter. A passive: works while a shield is worn.",
        },
        "oath_strike": {
            "label": "Oath Strike", "kind": "active", "class": "knight", "level": 8, "ability": "oath_strike",
            "action": "oath_strike", "mp": 3, "gear": "any",
            "description": "A heavy blow that makes the target turn on the knight. 3 mana per use.",
            "notes": "Example active skill. Its ability is the new one below, so edit both together.",
        },
        "sword_mastery": {
            "label": "Sword Mastery", "kind": "passive", "class": "swordsmaster", "level": 16, "effect": {"attack": 0.1},
            "gear": "any", "description": "Years at the blade make every stroke land harder.",
            "notes": "Example skill for the swordsmaster. Attack bonuses belong to martial classes.",
        },
        "nibble": {
            "label": "Nibble", "kind": "active", "monster": "brood", "stage": "larva", "ability": "quick_knife",
            "mp": 2, "gear": "any", "description": "A quick, piercing bite from a larva. 2 essence per use.",
            "notes": "Example monster skill, taught at the larva stage. Uses an existing ability.",
        },
        "chitin_skin": {
            "label": "Chitin Skin", "kind": "passive", "monster": "brood", "stage": "broodling",
            "effect": {"defence": 0.05}, "gear": "any",
            "description": "Pale chitin hardens over the broodling's body and turns a blow.",
            "notes": "Example monster passive, taught at the broodling stage.",
        },
        "spit_venom": {
            "label": "Spit Venom", "kind": "active", "monster": "brood", "stage": "brood", "ability": "spit_venom",
            "mp": 3, "gear": "any", "description": "Spits venom at one enemy. It poisons them for three turns.",
            "notes": "Example monster active, taught at the brood stage. Its ability is the new one below.",
        },
        "carapace": {
            "label": "Carapace", "kind": "passive", "monster": "brood", "stage": "highbrood",
            "effect": {"defence": 0.1}, "gear": "any",
            "description": "A thick carapace covers the highbrood and turns most blows.",
            "notes": "Example monster passive, taught at the highbrood stage.",
        },
        "brood_roar": {
            "label": "Brood Roar", "kind": "active", "monster": "brood", "stage": "broodlord",
            "ability": "brood_roar", "mp": 6, "gear": "any",
            "description": "A roar that frightens every enemy in the fight for a turn. 6 essence per use.",
            "notes": "Example monster active, taught at the broodlord stage. Its ability is the new one below.",
        },
    },
    "abilities": {
        "oath_strike": {
            "label": "Oath Strike", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.2,
            "target": "one_enemy", "mp": 3, "effects": [{"status": "taunt", "turns": 2}],
        },
        "spit_venom": {
            "label": "Spit Venom", "kind": "damage", "type": "poison", "stat": "INT", "scale": 1.0,
            "target": "one_enemy", "mp": 3, "effects": [{"status": "poison", "turns": 3, "amount": 1.0}],
        },
        "brood_roar": {
            "label": "Brood Roar", "kind": "damage", "type": "psychic", "stat": "CHA", "scale": 0.8,
            "target": "all_enemies", "mp": 6, "effects": [{"status": "fear", "turns": 1}],
        },
    },
    "lines": {
        "brood": {
            "label": "Brood", "description": "Example monster line: a brood creature grows from a larva into a broodlord.",
            "stages": [
                {"id": "larva", "label": "Larva", "cost": 0, "essence": 6},
                {"id": "broodling", "label": "Broodling", "cost": 3, "essence": 10,
                 "requires": {"level": 2, "age": 2, "stats": {"STR": 5}, "skills": ["nibble"]},
                 "growth": {"STR": 2}},
                {"id": "brood", "label": "Brood", "cost": 6, "essence": 16,
                 "requires": {"level": 4, "age": 3, "skills": ["chitin_skin"]},
                 "growth": {"STR": 3, "CON": 2}},
                {"id": "highbrood", "label": "Highbrood", "cost": 10, "essence": 24,
                 "requires": {"level": 6, "age": 4, "stats": {"CON": 12}, "skills": ["spit_venom"]},
                 "growth": {"CON": 3, "WIS": 2}},
                {"id": "broodlord", "label": "Broodlord", "cost": 16, "essence": 40,
                 "requires": {"level": 9, "age": 6, "stats": {"STR": 15, "CHA": 10}, "skills": ["carapace"]},
                 "growth": {"STR": 4, "CHA": 3}},
            ],
        },
    },
}


def _data(content) -> dict:
    classes = {}
    for cid, c in content.classes.items():
        classes[cid] = {"caste": c.get("caste") or "", "family": c.get("family") or "", "tier": c.get("tier", "basic")}
    skills = {}
    for sid, s in content.skills.items():
        skills[sid] = {"label": s.get("label", sid), "class": s.get("class") or "", "family": s.get("family") or "",
                       "kind": s.get("kind", ""), "level": s.get("level"), "ability": s.get("ability") or ""}
    abilities = {aid: {"label": a.get("label", aid), "kind": a["kind"], "type": a.get("type", ""), "stat": a["stat"],
                       "target": a["target"], "scale": a["scale"], "mp": a.get("mp", 0)}
                 for aid, a in content.abilities.items()}
    return {
        "stats": STATS, "grades": GRADES, "castes": CASTES, "tiers": TIERS, "sides": SIDES, "gear": GEAR,
        "targets": TARGETS, "statuses": STATUSES, "effects": EFFECTS, "damageTypes": list(DAMAGE_TYPES),
        "slots": list(content.config["gear"]["slots"]),
        "proficient": sorted(content.config["gear"]["categories"]),
        "families": sorted({c.get("family") for c in content.classes.values() if c.get("family")}),
        "archetypes": sorted(content.archetypes),
        "classes": classes, "skills": skills, "abilities": abilities,
        "examples": EXAMPLES,
    }


def build(content, out_path: Path) -> Path:
    """Write the designer page to out_path. Returns the path."""
    data = json.dumps(_data(content), ensure_ascii=False).replace("</", "<\\/")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(TEMPLATE.replace("__DATA__", data), encoding="utf-8")
    return out_path


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>WorldGod designer</title>
<style>
:root{--bg:#f6f6f4;--fg:#1d1d1f;--muted:#6b6b72;--card:#fff;--line:#e2e2de;--accent:#2563eb;--ok:#15803d;--warn:#b45309;--bad:#b91c1c;--field:#f3f3f0}
@media (prefers-color-scheme: dark){:root{--bg:#131316;--fg:#ededf0;--muted:#9c9ca6;--card:#1c1c21;--line:#2e2e36;--accent:#7aa2ff;--ok:#4ade80;--warn:#fbbf24;--bad:#f87171;--field:#131316}}
*{box-sizing:border-box}
body{font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--fg);margin:0}
header{max-width:1240px;margin:0 auto;padding:18px 18px 4px}
h1{font-size:24px;margin:0 0 4px}
h2{font-size:15px;margin:0 0 10px}
.lede{color:var(--muted);margin:0 0 12px}
main{max-width:1240px;margin:0 auto;padding:8px 18px 40px;display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:16px;align-items:start}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:14px}
.tabs{display:flex;gap:8px;margin-bottom:14px}
.tab{font:inherit;padding:8px 16px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}
.tab[aria-selected="true"]{background:var(--accent);border-color:var(--accent);color:#fff}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 14px}
.grid .wide{grid-column:1/-1}
label.f{display:flex;flex-direction:column;gap:5px;font-size:13px;color:var(--muted)}
label.f > span.hint{font-size:12px;color:var(--muted);opacity:.85}
input,select,textarea{font:inherit;font-size:14px;color:var(--fg);background:var(--field);border:1px solid var(--line);border-radius:8px;padding:8px 10px;width:100%;min-width:0}
textarea{min-height:70px;resize:vertical}
input:focus-visible,select:focus-visible,textarea:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.check{display:flex;flex-wrap:wrap;gap:6px}
.check label{display:inline-flex;align-items:center;gap:5px;border:1px solid var(--line);border-radius:999px;padding:3px 10px;font-size:13px;color:var(--fg);background:var(--field);cursor:pointer}
.check input{width:auto;margin:0}
.radios{display:flex;gap:6px;flex-wrap:wrap}
.radios label{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:8px;padding:6px 10px;font-size:14px;color:var(--fg);cursor:pointer}
.radios input{width:auto;margin:0}
.rep{display:flex;flex-direction:column;gap:6px}
.rep-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;gap:6px;align-items:center}
.rep-row.three{grid-template-columns:minmax(0,1fr) 90px minmax(0,1fr) auto}
.rep-head{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;gap:6px;font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.03em;padding:0 2px}
button{font:inherit;font-size:14px;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:7px 12px;cursor:pointer}
button:hover{border-color:var(--accent)}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff}
button.danger{color:var(--bad)}
button.small{padding:4px 9px;font-size:13px}
.chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center;background:var(--field);border:1px solid var(--line);border-radius:8px;padding:6px}
.chip{display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:2px 4px 2px 10px;background:var(--card);border:1px solid var(--line);font-size:13px}
.chip button{border:0;background:none;padding:0 6px;font-size:15px;line-height:1;color:var(--muted)}
.chips input{flex:1 1 140px;border:0;background:transparent;padding:4px;width:auto}
.hidden{display:none !important}
.help{font-size:13px;color:var(--muted);margin:8px 0 0}
.preview{position:sticky;top:12px}
pre{margin:0;white-space:pre-wrap;word-break:break-word;font:12.5px/1.5 ui-monospace,Consolas,monospace;background:var(--field);border:1px solid var(--line);border-radius:8px;padding:12px;max-height:440px;overflow:auto}
.issues{list-style:none;padding:0;margin:10px 0 0;font-size:13px}
.issues li{padding:5px 0 5px 22px;position:relative;border-bottom:1px solid var(--line)}
.issues li::before{content:"";position:absolute;left:4px;top:11px;width:9px;height:9px;border-radius:50%}
.issues li.warn::before{background:var(--warn)}
.issues li.bad::before{background:var(--bad)}
.issues li.ok::before{background:var(--ok)}
.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.draft{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px}
.item{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--field)}
.item small{display:block;color:var(--muted)}
.item .row{display:flex;justify-content:space-between;align-items:center;gap:6px;margin-top:8px}
.tag{display:inline-block;font-size:12px;border-radius:6px;padding:0 7px;border:1px solid var(--line);margin-bottom:4px}
.tag-class{color:var(--accent)} .tag-skill{color:var(--ok)} .tag-ability{color:var(--warn)} .tag-monster{color:var(--bad)}
.empty{color:var(--muted);font-style:italic;margin:0}
.stage-item{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-bottom:6px;background:var(--field)}
.stage-item .row-btns{display:flex;gap:6px}
.stage-item.editing{border-color:var(--accent);box-shadow:0 0 0 2px color-mix(in srgb,var(--accent) 25%,transparent)}
@media (max-width:900px){main{grid-template-columns:1fr}.preview{position:static}}
@media (max-width:620px){.grid{grid-template-columns:1fr}.rep-row,.rep-row.three{grid-template-columns:1fr 1fr}.rep-row button{grid-column:1/-1}.rep-row.three{grid-template-columns:1fr 1fr}}
</style>
</head>
<body>
<header>
  <h1>Designer</h1>
  <p class="lede">Draft classes, skills and abilities here. Each draft is kept in this browser. When you are done, export the draft as YAML and send it over for review. The game does not read the draft.</p>
</header>
<main>
  <div>
    <div class="tabs" role="tablist">
      <button class="tab" role="tab" aria-selected="true" data-tab="class" title="Design a class: its tier, caste, family, growth, gear and prerequisites.">Class</button>
      <button class="tab" role="tab" aria-selected="false" data-tab="skill" title="Design a skill: a passive or an active, for a class, a family, or a monster line.">Skill</button>
      <button class="tab" role="tab" aria-selected="false" data-tab="monster" title="Design a monster line: its stages, bio-mass costs and essence.">Monster line</button>
    </div>

    <!-- CLASS -->
    <section class="card" data-panel="class">
      <h2>Class</h2>
      <p class="help">A class is what a person of the realm becomes. Its tier, caste and family decide what it can grow into and which skills it shares.</p>
      <div class="grid">
        <label class="f" title="The class's id in the data: lower case with underscores, such as spell_singer. It is how the game, the codex and other classes refer to it. It must be unique.">Id <span class="hint">Lower case with underscores, e.g. spell_singer</span>
          <input data-key="id" data-role="id" placeholder="spell_singer" autocomplete="off"></label>
        <label class="f" title="Basic: anyone who meets the general rules can take it. Advanced: needs the prerequisites below and a trainer of the family. Epic: the top tier, reached from advanced classes. Hybrid: spans two families.">Tier <span class="hint">Basic is open to most. Advanced and epic need prerequisites.</span>
          <select data-key="tier" data-options="tiers"></select></label>
        <label class="f" title="The broad group a person belongs to. Laborer: the land and trades. Noble: rule, faith and learning. Combat: fighting for coin or power. No caste is for monsters, which are not people of the realm.">Caste <span class="hint">Laborer, noble or combat. Monsters have none.</span>
          <select data-key="caste" data-options="castes"></select></label>
        <label class="f" title="The family this class belongs to. Classes in one family share core skills, and those core skills are kept when a person changes class. Pick None only for monsters.">Family <span class="hint">Classes in a family share core skills, kept on a class change.</span>
          <select data-key="family" data-options="families"></select></label>
        <label class="f" title="Which way the class leans in the order and chaos balance: order, chaos, or neutral. Goddesses use this when they choose whom to favour.">Side <span class="hint">Leans toward order, chaos, or neither.</span>
          <select data-key="side" data-options="sides"></select></label>
        <label class="f" title="The stat that sets this class's mana pool (its maximum mana): the bigger the stat, the bigger the pool. Leave blank to use WIS.">Mana stat <span class="hint">Sets the mana pool. Blank uses WIS.</span>
          <select data-key="mana_stat" data-options="stats"></select></label>
        <label class="f" title="Coin a trainer charges to change a person into this class. Costs are in coin, the same money as wages and purchases.">Training cost <span class="hint">Coin charged to change into this class.</span>
          <input type="number" min="0" step="1" data-key="training_cost"></label>
        <label class="f wide" title="The archetype is the job this class does in the world: its drives (what the people want) and the actions they may take. Pick an existing one. Leave blank if the class does no work of its own yet.">Archetype <span class="hint">The job it does in the world: its drives and actions.</span>
          <input data-key="archetype" list="dl-archetypes" autocomplete="off" placeholder="guard"></label>
      </div>

      <h2 style="margin-top:16px">Growth</h2>
      <p class="help" title="A grade sets how fast each stat grows every level. A is the fastest and F the slowest. The rate for each grade is set in config.yaml under character.grade_rate.">Each stat grows every level at its grade's rate: A is fastest, F slowest. The rates are in config.yaml.</p>
      <div class="grid" data-group="grades" style="margin-top:8px">
        <label class="f" title="Strength: the power of blows and abilities that scale with it.">STR <span class="hint">Strength</span><select data-key="grades.STR" data-options="grades"></select></label>
        <label class="f" title="Dexterity: speed, to-hit, and ranged physical damage.">DEX <span class="hint">Dexterity</span><select data-key="grades.DEX" data-options="grades"></select></label>
        <label class="f" title="Constitution: sets hit points.">CON <span class="hint">Constitution, sets hit points</span><select data-key="grades.CON" data-options="grades"></select></label>
        <label class="f" title="Intelligence: arcane and void damage, and the mana pool for casters.">INT <span class="hint">Intelligence</span><select data-key="grades.INT" data-options="grades"></select></label>
        <label class="f" title="Wisdom: healing, wards, and part of speed.">WIS <span class="hint">Wisdom</span><select data-key="grades.WIS" data-options="grades"></select></label>
        <label class="f" title="Charisma: rally, morale, recruiting and persuading.">CHA <span class="hint">Charisma</span><select data-key="grades.CHA" data-options="grades"></select></label>
      </div>

      <h2 style="margin-top:16px">Gear</h2>
      <label class="f" title="The gear slots this class's people wear. Gear for a slot that is not ticked cannot be worn by this class.">Wears <span class="hint">The slots this class's people wear gear in.</span></label>
      <div class="check" data-check="wear" data-source="slots" style="margin-top:6px"></div>
      <label class="f" style="margin-top:12px" title="The gear categories this class is trained in. Gear outside these is used at an unskilled rate (weapons count for 70% of their value, armour for 50%, from config.yaml).">Proficient with <span class="hint">Gear used without an unskilled penalty.</span></label>
      <div class="check" data-check="proficient" data-source="proficient" style="margin-top:6px"></div>

      <h2 style="margin-top:16px">Prerequisites</h2>
      <p class="help">What a person needs before this class accepts them. Leave all of this empty for a basic class.</p>
      <div class="grid" style="margin-top:8px">
        <label class="f" title="The level a person must reach before the class accepts them.">Level needed
          <input type="number" min="1" max="99" step="1" data-key="prereq.level"></label>
        <div></div>
        <div class="wide"><span class="hint" title="Each row is a stat the person must be strictly above. 'STR above 14' means 15 or more." style="font-size:13px;color:var(--muted)">Stats above: the person must be strictly above each value</span>
          <div class="rep" data-rep="prereq.stats" data-as="map" data-cols="stat:stats,value:number"></div></div>
        <div class="wide"><span class="hint" title="A level the person must have reached in another class at any time in their life, or be in that class now. Pick the class, then the level." style="font-size:13px;color:var(--muted)">Classes reached: the level a person must have reached in each class</span>
          <div class="rep" data-rep="prereq.classes" data-as="map" data-cols="class:classnames,value:number"></div></div>
        <div class="wide"><span class="hint" title="A gear category the person must be holding in their right hand. The check is for the category, not a particular item (for example, a light weapon of any kind)." style="font-size:13px;color:var(--muted)">Held in the right hand: a gear category they must carry</span>
          <div class="chips" data-chips="prereq.equipped" data-list="dl-proficient" data-placeholder="gear category, then Enter"></div></div>
        <div class="wide"><span class="hint" title="How many kills the person must have made with each weapon category. Kills are counted over their life, per category." style="font-size:13px;color:var(--muted)">Kills: the number of kills with each weapon category</span>
          <div class="rep" data-rep="prereq.kills" data-as="map" data-cols="category:proficient,value:number"></div></div>
      </div>

      <h2 style="margin-top:18px">Skills by level</h2>
      <p class="help" title="Each row is a skill this class teaches, and the level at which it is learned. The skill's own level must match this one; the designer warns if it does not, because the game reads the level from the skill. Rows are saved in the order you enter them.">Which skill is learned at which level. Each row is one skill. A skill's own level must match its row, or the designer warns you.</p>
      <div class="rep-head" aria-hidden="true"><span>Level</span><span>Skill id</span><span></span></div>
      <div class="rep" data-rep="learns" data-as="list" data-cols="level:number,skill:text" style="margin-top:6px"></div>

      <label class="f" style="margin-top:16px" title="Notes for yourself. They are saved as comments above the class in the YAML. The game does not read them.">Design notes <span class="hint">For you. Saved as comments, not read by the game.</span>
        <textarea data-key="notes" rows="3"></textarea></label>
    </section>

    <!-- SKILL -->
    <section class="card hidden" data-panel="skill">
      <h2>Skill</h2>
      <p class="help">A skill is something a person learns. A passive works all the time while it is on. An active is used in a fight, through an ability. Fill in who learns it, then what it does.</p>
      <div class="grid" style="margin-top:8px">
        <label class="f" title="The skill's id: lower case with underscores, unique across every skill. The codex, the reports and the other skills refer to it by this id.">Id <span class="hint">Lower case with underscores, unique</span>
          <input data-key="id" data-role="id" placeholder="firebolt" autocomplete="off"></label>
        <label class="f" title="The name people see in the codex and in reports.">Name <span class="hint">Shown in the codex and reports</span>
          <input data-key="label" placeholder="Firebolt"></label>
        <div class="f wide" title="Who learns this skill. A class: only that class. A family: every class in the family, as a core skill, kept through class changes. A monster line: the monsters on that line, when they reach the stage you choose below."><span>Taught to <span class="hint">Who can learn it</span></span>
          <div class="radios" data-radio="owner">
            <label><input type="radio" name="owner" value="class" checked> A class</label>
            <label><input type="radio" name="owner" value="family"> A whole family (core)</label>
            <label><input type="radio" name="owner" value="monster"> A monster line</label>
          </div></div>
        <label class="f wide hidden" data-owner="class" title="The class that learns this skill. Pick from the classes already in the content or in your draft.">Class <span class="hint">The class that learns it</span>
          <input data-key="class" list="dl-classes" autocomplete="off" placeholder="apprentice"></label>
        <label class="f wide hidden" data-owner="family" title="The family whose classes all learn this skill as a core skill. Core skills are kept when a person changes class.">Family <span class="hint">Every class in it learns this as core</span>
          <select data-key="family" data-options="families"></select></label>
        <label class="f hidden" data-owner="monster" title="The monster line this skill belongs to. Lines are designed in the Monster line tab.">Monster line <span class="hint">A line from the Monster line tab</span>
          <input data-key="monster" list="dl-lines" autocomplete="off" placeholder="ash_brood"></label>
        <label class="f hidden" data-owner="monster" title="The stage on that line at which the monster learns this skill. The stage's id, as you named it in the Monster line tab.">Stage <span class="hint">The stage at which it is learned</span>
          <input data-key="stage" list="dl-stages" autocomplete="off" placeholder="drone"></label>
        <div class="f wide" title="Passive: works all the time while it is switched on, reserving any mana it names. Active: used as an action in a fight, spending mana each time, and it needs an ability."><span>Kind <span class="hint">Passive works all the time. Active is used in fights.</span></span>
          <div class="radios" data-radio="kind">
            <label><input type="radio" name="kind" value="passive" checked> Passive</label>
            <label><input type="radio" name="kind" value="active"> Active</label>
          </div></div>
        <label class="f" title="The level at which the person learns this skill. Not used for monster skills, whose level comes from their stage.">Learned at level <span class="hint">Not used for monster skills</span>
          <input type="number" min="1" max="99" step="1" data-key="level"></label>
        <label class="f" title="Passive: mana kept back while it is on, so it cannot be spent on actives. Active: mana spent each time it is used. 0 means it costs nothing.">Mana <span class="hint">Passive: reserved while on. Active: spent per use.</span>
          <input type="number" min="0" step="1" data-key="mp"></label>
        <label class="f" title="The gear that must be worn for the skill to work. Any: no condition. None: no gear needed at all. Focus: a staff or an orb. Light weapon, shield and heavy armour: the wearer must have that kind of gear on.">Gear condition <span class="hint">What must be worn for it to work</span>
          <select data-key="gear" data-options="gear"></select></label>
        <label class="f" title="Specialty: forgotten when a person changes class. Core: kept through a class change. Family skills are core; a class's own skills are usually specialties.">Role <span class="hint">Core is kept on a class change</span>
          <select data-key="role" data-options="roles"></select></label>
        <label class="f wide" title="The skill this one replaces once it is learned. The base skill stops applying and only this version counts. Used for II and III versions, so a person never has two of the same skill at once.">Upgrade of <span class="hint">The base skill this replaces once learned</span>
          <input data-key="upgrade_of" list="dl-skills" autocomplete="off" placeholder="firebolt"></label>
        <label class="f" title="Skills that share a choice slot are alternatives. A person learns one of them, and the others close to them. Use the same slot name on each alternative.">Choice slot <span class="hint">Skills sharing a slot are alternatives</span>
          <input data-key="choice" placeholder="e.g. capstone_27"></label>
        <label class="f" title="Advanced classes have one core passive: the skill that is their signature. Mark it here.">Core passive <span class="hint">The signature passive of an advanced class</span>
          <select data-key="core_passive" data-options="yesno"></select></label>
      </div>

      <h2 style="margin-top:16px">Needs</h2>
      <p class="help">What the person must have before they can learn this skill.</p>
      <div class="grid" style="margin-top:8px">
        <div class="wide"><span class="hint" title="Each row is a stat the person must be strictly above before learning this skill. 'INT above 12' means 13 or more." style="font-size:13px;color:var(--muted)">Stats above: strictly above each value</span>
          <div class="rep" data-rep="requires" data-as="map" data-cols="stat:stats,value:number"></div></div>
        <div class="wide"><span class="hint" title="Other skills the person must know first. This is how skills form a chain: each one needs the one before it." style="font-size:13px;color:var(--muted)">Other skills known first: a chain of skills</span>
          <div class="chips" data-chips="requires_skills" data-list="dl-skills" data-placeholder="skill id, then Enter"></div></div>
      </div>

      <div data-kindpanel="passive">
        <h2 style="margin-top:16px">Effect</h2>
        <p class="help">Each row is one effect and its size. A size is a share: 0.05 means 5%. All the passives a person has switched on add together for each effect.</p>
        <div class="rep" data-rep="effect" data-as="map" data-cols="key:effects,value:number" data-step="0.01" style="margin-top:8px"></div>
        <p class="help" data-effect-help></p>
      </div>

      <div data-kindpanel="active">
        <h2 style="margin-top:16px">Ability</h2>
        <p class="help">The ability is what the skill does in a fight. Use one that already exists, or make a new one here.</p>
        <div class="radios" data-radio="ability_mode" style="margin-top:8px">
          <label title="Use an ability that is already in abilities.yaml."><input type="radio" name="ability_mode" value="existing" checked> Use an existing ability</label>
          <label title="Make a new ability here. It is written to the draft's abilities section."><input type="radio" name="ability_mode" value="new"> Make a new ability</label>
        </div>
        <div data-abilmode="existing" style="margin-top:10px">
          <label class="f" title="The id of an ability in abilities.yaml. Its kind, damage type, stat, scale, target and mana are read from there.">Ability id <span class="hint">An ability from abilities.yaml</span>
            <input data-key="ability" list="dl-abilities" autocomplete="off" placeholder="arcane_bolt"></label>
          <p class="help" data-ability-preview></p>
        </div>
        <div data-abilmode="new" class="hidden" style="margin-top:10px">
          <div class="grid">
            <label class="f" title="The ability's name as it appears in fights and reports.">Ability name <span class="hint">Shown in fights and reports</span>
              <input data-key="new_label" placeholder="Firebolt"></label>
            <label class="f" title="Damage: hurts the target. Heal: restores hit points to an ally.">Kind <span class="hint">Damage hurts a target. Heal restores an ally.</span>
              <select data-key="new_kind" data-options="abilityKinds"></select></label>
            <label class="f" title="The kind of damage. Slashing, piercing and bludgeoning are physical, cut by armour. The others (fire, frost, lightning, arcane, and so on) are cut by ward. Element bonuses from passives raise damage of their own type.">Damage type <span class="hint">Physical is cut by armour; the rest by ward</span>
              <select data-key="new_type" data-options="damageTypes"></select></label>
            <label class="f" title="The stat the damage is built from. A caster's ability scales with INT, a fighter's with STR, and so on.">Stat it scales with <span class="hint">The stat the damage is built from</span>
              <select data-key="new_stat" data-options="stats"></select></label>
            <label class="f" title="The damage is the stat times this number, times the user's strength and element bonuses. A scale of 1.0 is one times the stat; 2.0 is double. Compare with existing abilities before choosing one.">Scale <span class="hint">Damage = stat x scale (before bonuses)</span>
              <input type="number" min="0" step="0.1" data-key="new_scale"></label>
            <label class="f" title="Who the ability can affect: one enemy, all enemies, one ally, all allies, or the user.">Target <span class="hint">Who it can hit or help</span>
              <select data-key="new_target" data-options="targets"></select></label>
            <label class="f" title="The mana spent each time the ability is used.">Mana per use <span class="hint">Spent each time it is used</span>
              <input type="number" min="0" step="1" data-key="new_mp"></label>
          </div>
          <h2 style="margin-top:14px">Statuses it applies on a hit</h2>
          <p class="help" title="Turns: how many turns the status lasts. Amount: how strong it is. For burn, bleed, poison and regenerate, the amount is damage or healing each turn. For slow, weaken, vulnerable and mark, the amount is a share, so 0.3 means 30%. For shield, the amount is the damage it absorbs. Stun, fear, taunt, silence and charm use only the turns.">Turns: how long it lasts. Amount: how strong. Burn, bleed, poison and regenerate: damage or healing per turn. Slow, weaken, vulnerable and mark: a share, 0.3 is 30%. Shield: damage it absorbs. Stun and the rest use only turns.</p>
          <div class="rep" data-rep="new_effects" data-as="list" data-cols="status:statuses,turns:number,amount:number" data-step="0.1"></div>
        </div>
      </div>

      <label class="f" style="margin-top:16px" title="What the skill does, in plain words. The codex and reports show this text, so keep it true to the effect and the ability. A reader should be able to tell what happens in a fight or in the world.">Description <span class="hint">Shown in the codex and reports. Keep it true to the effect.</span>
        <textarea data-key="description" rows="3"></textarea></label>
      <label class="f" style="margin-top:12px" title="Notes for yourself. Saved as comments above the skill in the YAML. The game does not read them.">Design notes <span class="hint">For you. Saved as comments, not read by the game.</span>
        <textarea data-key="notes" rows="2"></textarea></label>
    </section>

    <!-- MONSTER LINE -->
    <section class="card hidden" data-panel="monster">
      <h2>Monster line</h2>
      <p class="help">A line is the path a monster takes as it evolves. Stages come in order, and the first is where a hatchling starts. Each stage's skills are drafted in the Skill tab, with this line and that stage as the owner.</p>
      <div class="grid" style="margin-top:8px">
        <label class="f" title="The line's id: lower case with underscores. Skills and the stage list refer to the line by this id.">Line id <span class="hint">Lower case with underscores</span>
          <input data-key="id" data-role="id" placeholder="ash_brood" autocomplete="off"></label>
        <label class="f" title="The name shown in reports and the codex.">Name <span class="hint">Shown in reports and the codex</span>
          <input data-key="label" placeholder="Ash brood"></label>
        <label class="f wide" title="What the line is and how it plays, for you and for the codex.">Description <span class="hint">What the line is, for you and the codex</span>
          <textarea data-key="description" rows="2"></textarea></label>
      </div>

      <h2 style="margin-top:18px">Add a stage</h2>
      <p class="help">Each stage is one step of evolution. Fill in the stage, then press Add stage. The list below keeps them in order.</p>
      <div class="grid" style="margin-top:8px">
        <label class="f" title="The stage's id: lower case with underscores, unique within the line. Skills refer to a stage by this id.">Stage id <span class="hint">Unique within the line</span>
          <input data-skey="id" placeholder="larva" autocomplete="off"></label>
        <label class="f" title="The name people see when a monster reaches this stage.">Name <span class="hint">What people see at this stage</span>
          <input data-skey="label" placeholder="Larva"></label>
        <label class="f" title="Bio-mass spent to reach this stage. Monsters gain bio-mass when the brood eats (monsters.biomass_per_food in config.yaml). The first stage costs nothing.">Bio-mass cost <span class="hint">Spent to reach it. The first stage costs 0.</span>
          <input type="number" min="0" step="0.5" data-skey="cost"></label>
        <label class="f" title="The monster's essence at this stage: its pool of mana. Active skills spend it, and passives reserve part of it.">Essence <span class="hint">The mana pool at this stage</span>
          <input type="number" min="0" step="1" data-skey="essence"></label>
        <label class="f" title="The monster must be at least this level before it can evolve into this stage.">Level needed <span class="hint">Monster level before evolving</span>
          <input type="number" min="1" step="1" data-skey="level"></label>
        <label class="f" title="Age: how many cycles the monster must spend at the stage before this one before it can evolve. It stops monsters rushing through the line.">Cycles at the stage before <span class="hint">Age: stops a monster rushing</span>
          <input type="number" min="0" step="1" data-skey="age"></label>
        <div class="wide"><span class="hint" title="Each row is a stat the monster must be strictly above before it can evolve into this stage. 'STR above 5' means 6 or more." style="font-size:13px;color:var(--muted)">Stats above: strictly above each value</span>
          <div class="rep" data-srep="stats" data-cols="stat:stats,value:number"></div></div>
        <div class="wide"><span class="hint" title="Added once to each stat the moment the monster reaches this stage. Not repeated later. Use it for the stat gains that come with the new form." style="font-size:13px;color:var(--muted)">Growth: added once to each stat when reached</span>
          <div class="rep" data-srep="growth" data-cols="stat:stats,value:number" data-step="0.5"></div></div>
        <div class="wide"><span class="hint" title="Skills the monster must already know, from earlier stages, before it can evolve into this one. Press Enter after each one." style="font-size:13px;color:var(--muted)">Skills known first: from an earlier stage</span>
          <div class="chips" data-chips="stage_skills" data-list="dl-skills" data-placeholder="skill id, then Enter"></div></div>
      </div>
      <div class="actions">
        <button class="primary" id="add-stage" type="button" title="Adds the stage you filled in to the list below. While you are editing a stage, this button saves the change instead.">Add stage</button>
        <button id="cancel-stage" type="button" class="hidden" title="Stops editing the stage and clears the form, without changing the stage.">Cancel edit</button>
        <button id="clear-stage" type="button" title="Empties the stage fields, without touching the list.">Clear stage fields</button>
      </div>
      <h2 style="margin-top:18px">Stages in order</h2>
      <p class="help">The first stage is where a hatchling starts. Each monster moves one stage at a time.</p>
      <ol id="stage-list" class="stage-list" style="padding-left:0;list-style:none;margin:0"></ol>
    </section>
  </div>

  <aside class="preview">
    <section class="card">
      <h2>YAML for this item</h2>
      <pre id="preview">Start with an id.</pre>
      <ul class="issues" id="issues"></ul>
      <div class="actions">
        <button class="primary" id="save">Add to draft</button>
        <button id="clear">Clear form</button>
      </div>
    </section>
  </aside>
</main>

<main style="padding-top:0">
  <section class="card" style="grid-column:1/-1">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
      <h2 style="margin:0">Draft <span class="muted" id="draft-count" style="color:var(--muted)"></span></h2>
      <div class="actions" style="margin:0">
        <button id="examples" title="Adds a starter class, skill, ability and monster line to the draft, so you have something to edit. Entries already in the draft with the same id are left alone.">Load examples</button>
        <button id="copy">Copy YAML</button>
        <button class="primary" id="export">Download draft.yaml</button>
        <button class="danger" id="wipe">Clear draft</button>
      </div>
    </div>
    <div class="draft" id="draft" style="margin-top:12px"></div>
    <p class="empty" id="draft-empty">Nothing in the draft yet. Press Load examples to start from a template: a fighter, knight and swordsmaster, and a brood line with one skill per stage.</p>
  </section>
</main>

<datalist id="dl-classes"></datalist>
<datalist id="dl-skills"></datalist>
<datalist id="dl-abilities"></datalist>
<datalist id="dl-archetypes"></datalist>
<datalist id="dl-proficient"></datalist>
<datalist id="dl-lines"></datalist>
<datalist id="dl-stages"></datalist>

<script>
const D = __DATA__;
const KEY = "worldgod-design-draft-v1";
const ID_RE = /^[a-z][a-z0-9_]*$/;

// ---------- lists ----------
const LISTS = {
  stats: D.stats.map(s => [s, s]),
  classnames: Object.keys(D.classes).sort().map(c => [c, c]),
  grades: D.grades.map(g => [g, g]),
  castes: D.castes,
  tiers: D.tiers.map(t => [t, t]),
  sides: D.sides,
  gear: D.gear,
  targets: D.targets.map(t => [t, t]),
  statuses: D.statuses.map(([k, h]) => [k, k + " (" + h.toLowerCase() + ")"]),
  effects: D.effects.map(([k, l]) => [k, l]),
  damageTypes: D.damageTypes.map(t => [t, t]),
  abilityKinds: [["damage", "Damage"], ["heal", "Heal"]],
  slots: D.slots.map(s => [s, s]),
  proficient: D.proficient.map(s => [s, s]),
  families: [["", "None"]].concat(D.families.map(f => [f, f])),
  roles: [["", "Specialty (lost on a class change)"], ["core", "Core (kept on a class change)"]],
  yesno: [["yes", "Yes"]],
};

function fillSelect(sel, list) {
  sel.innerHTML = "";
  const items = (list || []).slice();
  if (!items.some(([v]) => v === "")) items.unshift(["", "Choose"]);
  items.forEach(([v, t]) => {
    const o = document.createElement("option");
    o.value = v; o.textContent = t; sel.appendChild(o);
  });
}

// ---------- building the form ----------
function rowControl(kind, list) {
  if (kind === "number") {
    const i = document.createElement("input");
    i.type = "number"; i.step = "any"; i.dataset.col = "value"; return i;
  }
  const s = document.createElement("select");
  s.dataset.col = "x";
  fillSelect(s, LISTS[list]);
  return s;
}
function addRepRow(rep, values) {
  const cols = rep.dataset.cols.split(",").map(c => c.split(":"));
  const row = document.createElement("div");
  row.className = "rep-row" + (cols.length === 3 ? " three" : "");
  cols.forEach(([name, kind]) => {
    const c = kind === "number" ? (() => { const i = document.createElement("input"); i.type = "number"; i.step = rep.dataset.step || "any"; i.min = "0"; return i; })()
      : kind === "text" ? (() => { const i = document.createElement("input"); i.type = "text"; i.setAttribute("list", "dl-skills"); i.autocomplete = "off"; i.placeholder = "skill id"; return i; })()
      : (() => { const s = document.createElement("select"); fillSelect(s, LISTS[kind]); return s; })();
    c.dataset.col = name;
    if (values && values[name] !== undefined) c.value = values[name];
    row.appendChild(c);
  });
  const rm = document.createElement("button");
  rm.type = "button"; rm.className = "small danger"; rm.textContent = "Remove"; rm.setAttribute("aria-label", "Remove row");
  rm.addEventListener("click", () => { row.remove(); refresh(); });
  row.appendChild(rm);
  rep.querySelector(".rep-rows") ? rep.querySelector(".rep-rows").appendChild(row) : rep.appendChild(row);
  row.addEventListener("input", refresh); row.addEventListener("change", refresh);
}
function buildRepeaters() {
  document.querySelectorAll(".rep").forEach(rep => {
    const rows = document.createElement("div");
    rows.className = "rep-rows"; rows.style.display = "flex"; rows.style.flexDirection = "column"; rows.style.gap = "6px";
    rep.appendChild(rows);
    const add = document.createElement("button");
    add.type = "button"; add.className = "small"; add.textContent = "+ Add";
    add.style.alignSelf = "flex-start";
    add.addEventListener("click", () => addRepRow(rep));
    rep.appendChild(add);
  });
}
function buildChips() {
  document.querySelectorAll("[data-chips]").forEach(box => {
    const input = document.createElement("input");
    input.placeholder = box.dataset.placeholder || "Add";
    input.setAttribute("list", box.dataset.list || "");
    input.autocomplete = "off";
    box.appendChild(input);
    input.addEventListener("keydown", e => {
      if (e.key === "Enter" || e.key === ",") {
        e.preventDefault();
        addChip(box, input.value.trim());
        input.value = "";
      }
    });
    input.addEventListener("change", () => { if (input.value.trim()) { addChip(box, input.value.trim()); input.value = ""; } });
  });
}
function addChip(box, value) {
  if (!value) return;
  if (chipValues(box).includes(value)) return;
  const chip = document.createElement("span");
  chip.className = "chip"; chip.dataset.value = value;
  chip.textContent = value;
  const x = document.createElement("button");
  x.type = "button"; x.textContent = "×"; x.setAttribute("aria-label", "Remove " + value);
  x.addEventListener("click", () => { chip.remove(); refresh(); });
  chip.appendChild(x);
  box.insertBefore(chip, box.querySelector("input"));
  refresh();
}
function chipValues(box) { return [...box.querySelectorAll(".chip")].map(c => c.dataset.value); }
function buildChecks() {
  document.querySelectorAll("[data-check]").forEach(box => {
    (LISTS[box.dataset.source] || []).forEach(([v, t]) => {
      const label = document.createElement("label");
      const cb = document.createElement("input");
      cb.type = "checkbox"; cb.value = v; cb.dataset.checkFor = box.dataset.check;
      cb.addEventListener("change", refresh);
      label.appendChild(cb); label.appendChild(document.createTextNode(" " + t));
      box.appendChild(label);
    });
  });
}
function buildSelects() {
  document.querySelectorAll("select[data-options]").forEach(sel => {
    const list = LISTS[sel.dataset.options];
    fillSelect(sel, list);
  });
}
function fillDatalists() {
  const fill = (id, items) => {
    const dl = document.getElementById(id); dl.innerHTML = "";
    items.forEach(([v, t]) => { const o = document.createElement("option"); o.value = v; if (t && t !== v) o.label = t; dl.appendChild(o); });
  };
  const d = drafts();
  fill("dl-skills", [...Object.entries(D.skills).map(([k, s]) => [k, s.label]), ...Object.keys(d.skills).map(k => [k, "draft"])]);
  fill("dl-classes", [...Object.keys(D.classes).map(k => [k, "existing"]), ...Object.keys(d.classes).map(k => [k, "draft"])]);
  fill("dl-abilities", [...Object.entries(D.abilities).map(([k, a]) => [k, a.label]), ...Object.keys(d.abilities).map(k => [k, "draft"])]);
  fill("dl-archetypes", D.archetypes.map(a => [a, ""]));
  fill("dl-proficient", D.proficient.map(a => [a, ""]));
  fill("dl-lines", Object.keys(d.lines).map(k => [k, "draft"]));
  const stages = [];
  Object.values(d.lines).forEach(L => (L.stages || []).forEach(s => stages.push([s.id, L.label || ""])));
  fill("dl-stages", stages);
}

// ---------- reading and writing the form ----------
function setPath(obj, path, value) {
  const parts = path.split(".");
  let o = obj;
  parts.slice(0, -1).forEach(p => { o[p] = o[p] || {}; o = o[p]; });
  o[parts[parts.length - 1]] = value;
}
function getPath(obj, path) {
  return path.split(".").reduce((o, p) => (o == null ? undefined : o[p]), obj);
}
function clean(v) {
  if (v === undefined || v === null || v === "" || (typeof v === "number" && isNaN(v))) return undefined;
  if (Array.isArray(v)) { const a = v.map(clean).filter(x => x !== undefined); return a.length ? a : undefined; }
  if (typeof v === "object") {
    const o = {};
    Object.entries(v).forEach(([k, x]) => { const c = clean(x); if (c !== undefined) o[k] = c; });
    return Object.keys(o).length ? o : undefined;
  }
  return v;
}
function readForm(panel) {
  const out = {};
  panel.querySelectorAll("[data-key]").forEach(el => {
    if (el.closest(".hidden")) return;
    let v = el.type === "number" ? (el.value === "" ? undefined : Number(el.value)) : el.value.trim();
    if (el.tagName === "SELECT" && el.value === "") v = undefined;
    if (el.dataset.key === "core_passive") v = el.value === "yes" ? true : undefined;
    setPath(out, el.dataset.key, v);
  });
  panel.querySelectorAll("[data-check]").forEach(box => {
    const vals = [...box.querySelectorAll("input:checked")].map(i => i.value);
    setPath(out, box.dataset.check, vals);
  });
  panel.querySelectorAll("[data-chips]").forEach(box => setPath(out, box.dataset.chips, chipValues(box)));
  panel.querySelectorAll(".rep[data-rep]").forEach(rep => {
    const rows = [...rep.querySelectorAll(".rep-row")].map(row => {
      const o = {};
      row.querySelectorAll("[data-col]").forEach(c => {
        o[c.dataset.col] = c.type === "number" ? (c.value === "" ? undefined : Number(c.value)) : c.value;
      });
      return o;
    });
    if (rep.dataset.as === "map") {
      const cols = rep.dataset.cols.split(",").map(c => c.split(":")[0]);
      const m = {};
      rows.forEach(r => { if (r[cols[0]]) m[r[cols[0]]] = r[cols[1]]; });
      setPath(out, rep.dataset.rep, m);
    } else {
      setPath(out, rep.dataset.rep, rows.filter(r => r[Object.keys(r)[0]]));
    }
  });
  return out;
}
function writeForm(panel, obj) {
  panel.querySelectorAll("[data-key]").forEach(el => {
    let v = getPath(obj, el.dataset.key);
    if (el.dataset.key === "core_passive") v = v ? "yes" : "";
    el.value = v === undefined || v === null ? "" : v;
  });
  panel.querySelectorAll("[data-check]").forEach(box => {
    const vals = getPath(obj, box.dataset.check) || [];
    box.querySelectorAll("input").forEach(i => { i.checked = vals.includes(i.value); });
  });
  panel.querySelectorAll("[data-chips]").forEach(box => {
    box.querySelectorAll(".chip").forEach(c => c.remove());
    (getPath(obj, box.dataset.chips) || []).forEach(v => addChip(box, v));
  });
  panel.querySelectorAll(".rep[data-rep]").forEach(rep => {
    rep.querySelectorAll(".rep-row").forEach(r => r.remove());
    const v = getPath(obj, rep.dataset.rep);
    if (rep.dataset.as === "map") {
      Object.entries(v || {}).forEach(([k, x]) => {
        const cols = rep.dataset.cols.split(",").map(c => c.split(":")[0]);
        addRepRow(rep, { [cols[0]]: k, [cols[1]]: x });
      });
    } else {
      (v || []).forEach(x => addRepRow(rep, x));
    }
  });
}

// ---------- YAML ----------
const PLAIN = /^[A-Za-z_][A-Za-z0-9_]*$/;
function scalar(v) {
  if (typeof v === "number") return String(v);
  if (typeof v === "boolean") return v ? "true" : "false";
  if (PLAIN.test(v) && !["true", "false", "yes", "no", "on", "off", "null"].includes(v.toLowerCase())) return v;
  return JSON.stringify(v);
}
function yamlLines(v, ind) {
  const pad = " ".repeat(ind);
  const out = [];
  if (Array.isArray(v)) {
    v.forEach(x => {
      if (typeof x === "object" && x !== null) {
        const sub = yamlLines(x, ind + 2);
        out.push(pad + "- " + sub[0].slice(ind + 2));
        out.push(...sub.slice(1));
      } else out.push(pad + "- " + scalar(x));
    });
    return out;
  }
  Object.entries(v).forEach(([k, x]) => {
    const key = PLAIN.test(k) ? k : JSON.stringify(k);
    if (Array.isArray(x) && x.length === 0) out.push(pad + key + ": []");
    else if (typeof x === "object" && x !== null && !Array.isArray(x)) {
      if (Object.keys(x).length === 0) out.push(pad + key + ": {}");
      else { out.push(pad + key + ":"); out.push(...yamlLines(x, ind + 2)); }
    } else if (Array.isArray(x)) { out.push(pad + key + ":"); out.push(...yamlLines(x, ind + 2)); }
    else out.push(pad + key + ": " + scalar(x));
  });
  return out;
}
function comments(text) {
  return (text || "").split("\n").filter(Boolean).map(l => "# " + l);
}
function sectionYaml(kind, id, obj) {
  const inner = {};
  Object.entries(obj).forEach(([k, v]) => { if (!["notes", "id"].includes(k)) inner[k] = v; });
  const lines = [];
  comments(obj.notes).forEach(l => lines.push("  " + l));
  lines.push("  " + id + ":");
  yamlLines(clean(inner) || {}, 4).forEach(l => lines.push(l));
  return lines.join("\n");
}

// ---------- validation ----------
function draftIds(kind) { const d = drafts(); return Object.keys(d[kind] || {}); }
function draftSkillIds() { return draftIds("skills"); }
function drafts() {
  try { return Object.assign(emptyDraft(), JSON.parse(localStorage.getItem(KEY)) || {}); }
  catch (e) { return emptyDraft(); }
}
function emptyDraft() { return { classes: {}, skills: {}, abilities: {}, lines: {} }; }
function saveDrafts(d) { localStorage.setItem(KEY, JSON.stringify(d)); }
function knownClass(id) { return !!(D.classes[id] || drafts().classes[id]); }
function classInfo(id) { return D.classes[id] || drafts().classes[id] || null; }
function knownSkill(id) { return !!(D.skills[id] || drafts().skills[id]); }
function knownAbility(id) { return !!(D.abilities[id] || drafts().abilities[id]); }
function skillFamily(id) {
  const s = drafts().skills[id] || D.skills[id];
  if (!s) return null;
  if (s.family) return s.family;
  const cls = classInfo(s.class);
  return cls ? cls.family : null;
}

function validate(kind, id, obj, panelTag) {
  const issues = [];
  const add = (level, msg) => issues.push([level, msg]);
  if (!id) { add("bad", "Give it an id."); return issues; }
  if (!ID_RE.test(id)) add("bad", "The id must be lower case letters, digits and underscores, starting with a letter.");
  const existing = kind === "classes" ? D.classes[id] : kind === "skills" ? D.skills[id] : D.abilities[id];
  if (existing) add("warn", "This id already exists in the content. Saving here would replace it when the draft is merged.");
  if (kind === "classes") {
    if (obj.tier && obj.tier !== "basic" && !obj.prereq) add("warn", "Advanced and epic classes should name prerequisites.");
    const required = Object.keys(obj.prereq && obj.prereq.classes || {});
    const missingClasses = required.filter(c => !D.classes[c]);
    if (missingClasses.length) add("bad", "Prerequisite class not found: " + missingClasses.join(", "));
    const grades = obj.grades || {};
    if (Object.keys(grades).length < 6) add("warn", "Set a grade for every stat (STR, DEX, CON, INT, WIS, CHA).");
    if (!obj.family) add("warn", "No family: the class will share no core skills.");
    (obj.learns || []).forEach(row => {
      if (!row.skill) { add("bad", "A row in Skills by level has no skill."); return; }
      if (!knownSkill(row.skill)) { add("bad", "Skill " + row.skill + " (level " + row.level + ") is not in the content or the draft."); return; }
      const s = drafts().skills[row.skill] || D.skills[row.skill];
      if (s && s.class === id && s.level !== undefined && s.level !== row.level) {
        add("warn", row.skill + " is listed at level " + row.level + " but its own level is " + s.level + ". Make them match.");
      }
    });
  }
  if (kind === "skills") {
    if (!obj.kind) add("bad", "Choose passive or active.");
    if (!obj.class && !obj.family && !obj.monster) add("bad", "Choose the class, the family, or the monster line that learns it.");
    if (obj.monster) {
      const line = drafts().lines[obj.monster];
      if (!line) add("warn", "Line " + obj.monster + " is not in the draft yet. Add it in the Monster line tab.");
      else if (!(line.stages || []).some(s => s.id === obj.stage)) add("bad", "Stage " + (obj.stage || "(none)") + " is not a stage of " + obj.monster + ".");
    }
    if (obj.class && !knownClass(obj.class)) add("warn", "Class " + obj.class + " is not in the content or the draft yet.");
    if (obj.family && !D.families.includes(obj.family)) add("warn", "Unknown family " + obj.family + ".");
    if (!obj.level && !obj.monster) add("bad", "Set the level it is learned at.");
    if (obj.upgrade_of && !knownSkill(obj.upgrade_of)) add("bad", "Upgrade target not found: " + obj.upgrade_of);
    if (!obj.description) add("warn", "Write a description, in plain words.");
    if (obj.kind === "passive") {
      const keys = Object.keys(obj.effect || {});
      if (!keys.length) add("bad", "A passive needs at least one effect.");
      const family = obj.family || (obj.class && classInfo(obj.class) ? classInfo(obj.class).family : null);
      if (keys.includes("attack") && !["martial"].includes(family) && obj.class !== "spellblade") {
        add("warn", "Attack bonuses are for martial classes and spellblades. Use an element or a matching effect here.");
      }
      keys.forEach(k => { if (!D.effects.some(([e]) => e === k)) add("bad", "Unknown effect " + k + "."); });
    }
    if (obj.kind === "active") {
      if (obj.ability_mode === "new") {
        if (!obj.new_label) add("bad", "Name the new ability.");
        if (obj.new_kind === "damage" && !obj.new_type) add("bad", "Choose the damage type.");
        if (!obj.new_scale) add("warn", "Set the scale: the ability's power is the stat times the scale.");
      } else if (!obj.ability) add("bad", "Choose an ability, or make a new one.");
      else if (!knownAbility(obj.ability)) add("bad", "Ability not found: " + obj.ability);
    }
    (obj.requires_skills || []).forEach(s => { if (!knownSkill(s)) add("bad", "Needed skill not found: " + s); });
  }
  if (kind === "abilities") {
    if (!obj.type && obj.kind === "damage") add("bad", "Choose the damage type.");
  }
  if (!issues.length) add("ok", "Looks complete. Add it to the draft.");
  return issues;
}

// ---------- the current item ----------
let currentKind = "class";
function currentPanel() { return document.querySelector('[data-panel="' + currentKind + '"]'); }
function readCurrent() {
  const panel = currentPanel();
  const obj = readForm(panel);
  if (currentKind === "skill") {
    obj.kind = (panel.querySelector('[data-radio="kind"] input:checked') || {}).value;
    const owner = (panel.querySelector('[data-radio="owner"] input:checked') || {}).value;
    if (owner === "family") { delete obj.class; delete obj.monster; delete obj.stage; }
    else if (owner === "monster") { delete obj.class; delete obj.family; }
    else { delete obj.family; delete obj.monster; delete obj.stage; }
    obj.ability_mode = (panel.querySelector('[data-radio="ability_mode"] input:checked') || {}).value;
    if (obj.kind === "passive") delete obj.ability;
    if (obj.kind === "active") {
      delete obj.effect;
      if (obj.ability_mode === "new") obj.ability = obj.id;
    }
  }
  return obj;
}
function newAbilityFromForm(obj) {
  const a = { label: obj.new_label, kind: obj.new_kind, stat: obj.new_stat, scale: obj.new_scale, target: obj.new_target, mp: obj.new_mp };
  if (obj.new_kind === "damage") a.type = obj.new_type;
  if (obj.new_effects && obj.new_effects.length) a.effects = obj.new_effects.map(e => clean(e));
  return clean(a);
}
function showPreview(text, issues) {
  document.getElementById("preview").textContent = text;
  const list = document.getElementById("issues");
  list.innerHTML = "";
  issues.forEach(([level, msg]) => {
    const li = document.createElement("li"); li.className = level; li.textContent = msg; list.appendChild(li);
  });
}
// The fields of a skill as they are written to the draft (no form-only keys, no notes).
function skillBody(obj) {
  const skip = ["id", "notes", "ability_mode", "new_label", "new_kind", "new_type", "new_stat", "new_scale",
    "new_target", "new_mp", "new_effects", "owner_kind"];
  const b = {};
  Object.entries(obj).forEach(([k, v]) => { if (!skip.includes(k)) b[k] = v; });
  if (obj.kind === "active") {
    b.ability = obj.ability_mode === "new" ? obj.id : obj.ability;
    if (!obj.monster) b.action = obj.id;  // the world action takes the skill's id, as the content does
  }
  if (obj.monster) delete b.level;  // a monster skill's level is its stage's
  return b;
}
function skillPreview(id, obj) {
  const body = clean(skillBody(obj)) || {};
  const parts = [];
  if (obj.notes) parts.push(comments(obj.notes).join("\n"));
  if (obj.monster) {
    parts.push("# under " + obj.monster + ", stage " + obj.stage + ", as a skill of that stage");
    parts.push(yamlLines([Object.assign({ id: id }, body)], 0).join("\n"));
  } else {
    parts.push("skills:\n  " + id + ":\n" + yamlLines(body, 4).join("\n"));
  }
  if (obj.kind === "active" && obj.ability_mode === "new") {
    const a = newAbilityFromForm(obj);
    parts.push("abilities:\n  " + id + ":\n" + yamlLines(a || {}, 4).join("\n"));
  }
  return parts.join("\n");
}
function updatePreview() {
  if (currentKind === "monster") {
    const obj = lineObject();
    const issues = validateLine(obj);
    const text = obj.id ? "lines:\n" + yamlLines({ [obj.id]: lineExport(obj.id, obj) }, 2).join("\n") : "Start with an id.";
    showPreview(text, issues);
    return { obj, id: obj.id, issues };
  }
  const obj = readCurrent();
  const id = (obj.id || "").trim();
  const issues = validate(currentKind === "class" ? "classes" : "skills", id, obj);
  let text;
  if (!id) text = "Start with an id.";
  else if (currentKind === "class") {
    const c = clean(Object.fromEntries(Object.entries(obj).filter(([k]) => !["id", "notes"].includes(k))));
    text = (obj.notes ? comments(obj.notes).join("\n") + "\n" : "") + "classes:\n  " + id + ":\n" + yamlLines(c || {}, 4).join("\n");
  } else {
    text = skillPreview(id, obj);
  }
  showPreview(text, issues);
  return { obj, id, issues };
}
function refresh() {
  updateVisibility();
  updatePreview();
}
function updateVisibility() {
  const panel = currentPanel();
  const owner = (panel.querySelector('[data-radio="owner"] input:checked') || {}).value || "class";
  panel.querySelectorAll("[data-owner]").forEach(el => el.classList.toggle("hidden", el.dataset.owner !== owner));
  const kind = (panel.querySelector('[data-radio="kind"] input:checked') || {}).value || "passive";
  panel.querySelectorAll("[data-kindpanel]").forEach(el => el.classList.toggle("hidden", el.dataset.kindpanel !== kind));
  const mode = (panel.querySelector('[data-radio="ability_mode"] input:checked') || {}).value || "existing";
  panel.querySelectorAll("[data-abilmode]").forEach(el => el.classList.toggle("hidden", el.dataset.abilmode !== mode));
  const ability = panel.querySelector('[data-key="ability"]');
  const preview = panel.querySelector("[data-ability-preview]");
  if (ability && preview) {
    const a = D.abilities[ability.value] || drafts().abilities[ability.value];
    preview.textContent = a ? (a.label + ": " + a.kind + (a.type ? " (" + a.type + ")" : "") + ", " + a.stat + " x" + a.scale + ", " + a.target + ", " + a.mp + " mana.") : (ability.value ? "Not found yet." : "");
  }
  const effectKeys = panel.querySelectorAll('[data-rep="effect"] select[data-col="key"]');
  const helpBox = panel.querySelector("[data-effect-help]");
  if (helpBox) {
    const shown = [...effectKeys].map(s => D.effects.find(([k]) => k === s.value)).filter(Boolean).map(([k, l, h]) => l + ": " + h);
    helpBox.textContent = shown.join(" ");
  }
}

// ---------- tabs ----------
function setTab(kind) {
  currentKind = kind;
  document.querySelectorAll(".tab").forEach(t => t.setAttribute("aria-selected", String(t.dataset.tab === kind)));
  document.querySelectorAll("[data-panel]").forEach(p => p.classList.toggle("hidden", p.dataset.panel !== kind));
  refresh();
}

// ---------- draft list ----------
function renderDraft() {
  const d = drafts();
  const box = document.getElementById("draft");
  box.innerHTML = "";
  const all = [
    ...Object.entries(d.classes).map(([id, o]) => ["classes", id, o]),
    ...Object.entries(d.skills).filter(([id, o]) => !o.monster).map(([id, o]) => ["skills", id, o]),
    ...Object.entries(d.abilities).map(([id, o]) => ["abilities", id, o]),
    ...Object.entries(d.lines).map(([id, o]) => ["lines", id, o]),
  ];
  document.getElementById("draft-empty").classList.toggle("hidden", all.length > 0);
  document.getElementById("draft-count").textContent = all.length ? "(" + all.length + ")" : "";
  const tags = { classes: ["tag-class", "Class"], skills: ["tag-skill", "Skill"], abilities: ["tag-ability", "Ability"], lines: ["tag-monster", "Monster line"] };
  all.forEach(([kind, id, o]) => {
    const card = document.createElement("div");
    card.className = "item";
    const sub = kind === "lines" ? (o.stages || []).length + " stages"
      : kind === "classes" ? [o.tier, o.family].filter(Boolean).join(" · ")
      : kind === "skills" ? [o.kind, o.class || (o.family ? o.family + " family" : "")].filter(Boolean).join(" · ")
      : [o.kind, o.type].filter(Boolean).join(" · ");
    card.innerHTML = '<span class="tag ' + tags[kind][0] + '">' + tags[kind][1] + '</span><strong></strong><small></small>';
    card.querySelector("strong").textContent = (o.label || id) + " (" + id + ")";
    card.querySelector("small").textContent = sub;
    const row = document.createElement("div"); row.className = "row";
    const edit = document.createElement("button"); edit.type = "button"; edit.className = "small"; edit.textContent = "Edit";
    edit.addEventListener("click", () => editItem(kind, id));
    const del = document.createElement("button"); del.type = "button"; del.className = "small danger"; del.textContent = "Delete";
    del.addEventListener("click", () => {
      const dd = drafts(); delete dd[kind][id]; saveDrafts(dd); renderDraft(); fillDatalists();
    });
    row.appendChild(edit); row.appendChild(del); card.appendChild(row);
    box.appendChild(card);
  });
}
function editItem(kind, id) {
  const d = drafts();
  const o = d[kind][id];
  if (!o) return;
  if (kind === "lines") {
    setTab("monster");
    writeForm(currentPanel(), { id: id, label: o.label, description: o.description });
    lineStages = JSON.parse(JSON.stringify(o.stages || []));
    editingStage = -1; setEditUi(false);
    renderStages();
    refresh();
    window.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }
  setTab(kind === "classes" ? "class" : "skill");
  const panel = currentPanel();
  writeForm(panel, o);
  if (kind === "skills") {
    const owner = o.monster ? "monster" : (o.family && !o.class ? "family" : "class");
    panel.querySelector('[data-radio="owner"] input[value="' + owner + '"]').checked = true;
    panel.querySelector('[data-radio="kind"] input[value="' + (o.kind || "passive") + '"]').checked = true;
    const mode = o.ability_mode || (d.abilities[id] && o.ability === id ? "new" : "existing");
    panel.querySelector('[data-radio="ability_mode"] input[value="' + mode + '"]').checked = true;
    if (mode === "new" && d.abilities[id]) {
      const a = d.abilities[id];
      panel.querySelector('[data-key="new_label"]').value = a.label || "";
      panel.querySelector('[data-key="new_kind"]').value = a.kind || "";
      panel.querySelector('[data-key="new_type"]').value = a.type || "";
      panel.querySelector('[data-key="new_stat"]').value = a.stat || "";
      panel.querySelector('[data-key="new_scale"]').value = a.scale ?? "";
      panel.querySelector('[data-key="new_target"]').value = a.target || "";
      panel.querySelector('[data-key="new_mp"]').value = a.mp ?? "";
      const rep = panel.querySelector('[data-rep="new_effects"]');
      rep.querySelectorAll(".rep-row").forEach(r => r.remove());
      (a.effects || []).forEach(e => addRepRow(rep, e));
    }
  }
  panel.querySelector('[data-key="id"]').value = id;
  refresh();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// ---------- saving and exporting ----------
function saveCurrent() {
  if (currentKind === "monster") {
    const obj = lineObject();
    const issues = validateLine(obj);
    if (!obj.id) { alert("Give the line an id first."); return; }
    if (issues.some(([l]) => l === "bad") && !confirm("This line has problems that must be fixed before it works. Save it anyway?")) return;
    const d = drafts();
    d.lines[obj.id] = { label: obj.label, description: obj.description, stages: obj.stages };
    saveDrafts(d);
    renderDraft(); fillDatalists(); refresh();
    return;
  }
  const { issues } = updatePreview() || {};
  const cur = readCurrent();
  const cid = (cur.id || "").trim();
  if (!cid) { alert("Give it an id first."); return; }
  if (issues.some(([l]) => l === "bad") && !confirm("This has problems that must be fixed before it works. Save it anyway?")) return;
  const d = drafts();
  if (currentKind === "class") {
    const o = readForm(currentPanel()); delete o.id;
    d.classes[cid] = o;
  } else {
    const o = skillBody(cur);
    if (cur.notes) o.notes = cur.notes;
    if (o.kind === "active" && cur.ability_mode === "new") {
      const a = newAbilityFromForm(cur);
      if (a) d.abilities[cid] = a;
    } else if (o.kind === "active") {
      delete d.abilities[cid];
    }
    d.skills[cid] = o;
  }
  saveDrafts(d);
  renderDraft(); fillDatalists(); refresh();
}
function draftYaml() {
  const d = drafts();
  const out = ["# Design draft from the WorldGod designer. For review: the game does not read this file.", "# Merge into content/ by hand once it is agreed."];
  [["classes", "classes"], ["skills", "skills"], ["abilities", "abilities"]].forEach(([k, label]) => {
    const entries = Object.entries(d[k]).filter(([id, o]) => !(k === "skills" && o.monster));
    if (!entries.length) return;
    out.push(label + ":");
    entries.forEach(([id, o]) => out.push(sectionYaml(k, id, o)));
  });
  const lines = Object.entries(d.lines);
  if (lines.length) {
    out.push("# monster lines: each stage lists the skills it teaches");
    out.push("lines:");
    out.push(...yamlLines(Object.fromEntries(lines.map(([lid, L]) => [lid, lineExport(lid, L)])), 2));
  }
  return out.join("\n") + "\n";
}
function download(name, text) {
  const blob = new Blob([text], { type: "text/yaml" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ---------- monster lines ----------
let lineStages = [];
function stageField(name) { return currentPanel().querySelector('[data-skey="' + name + '"]'); }
function repMap(name) {
  const out = {};
  currentPanel().querySelectorAll('.rep[data-srep="' + name + '"] .rep-row').forEach(row => {
    const k = row.querySelector('[data-col="stat"]').value;
    const v = row.querySelector('[data-col="value"]').value;
    if (k && v !== "") out[k] = Number(v);
  });
  return out;
}
function readStage() {
  const num = name => { const v = stageField(name).value; return v === "" ? undefined : Number(v); };
  const skills = chipValues(currentPanel().querySelector('[data-chips="stage_skills"]'));
  return clean({
    id: stageField("id").value.trim(),
    label: stageField("label").value.trim(),
    cost: num("cost"),
    essence: num("essence"),
    requires: { level: num("level"), age: num("age"), stats: repMap("stats"), skills: skills },
    growth: repMap("growth"),
  }) || {};
}
function clearStageFields() {
  const panel = currentPanel();
  panel.querySelectorAll("[data-skey]").forEach(el => { el.value = ""; });
  panel.querySelectorAll(".rep[data-srep] .rep-row").forEach(r => r.remove());
  panel.querySelectorAll('[data-chips="stage_skills"] .chip').forEach(c => c.remove());
  refresh();
}
let editingStage = -1;  // the index of the stage being edited, or -1 for a new one
function setEditUi(on) {
  document.getElementById("add-stage").textContent = on ? "Update stage" : "Add stage";
  document.getElementById("cancel-stage").classList.toggle("hidden", !on);
}
function stopEditing() {
  editingStage = -1;
  clearStageFields();
  setEditUi(false);
  renderStages();
}
function addStageRow(name, stat, value) {
  addRepRow(currentPanel().querySelector('.rep[data-srep="' + name + '"]'), { stat: stat, value: value });
}
// Load a stage back into the form, so it can be changed and saved again.
function fillStageForm(st) {
  clearStageFields();
  const set = (name, v) => { stageField(name).value = v === undefined || v === null ? "" : v; };
  set("id", st.id); set("label", st.label); set("cost", st.cost); set("essence", st.essence);
  const req = st.requires || {};
  set("level", req.level); set("age", req.age);
  Object.entries(req.stats || {}).forEach(([k, v]) => addStageRow("stats", k, v));
  Object.entries(st.growth || {}).forEach(([k, v]) => addStageRow("growth", k, v));
  const box = currentPanel().querySelector('[data-chips="stage_skills"]');
  (req.skills || []).forEach(s => addChip(box, s));
  refresh();
}
function startEditStage(i) {
  editingStage = i;
  fillStageForm(lineStages[i]);
  setEditUi(true);
  renderStages();
}
function renderStages() {
  const ol = document.getElementById("stage-list");
  ol.innerHTML = "";
  if (!lineStages.length) {
    const li = document.createElement("li"); li.className = "empty";
    li.textContent = "No stages yet. The first stage is where a hatchling starts, and it costs no bio-mass.";
    ol.appendChild(li);
    return;
  }
  // moving or removing a stage while another is open for editing would mix them up, so editing stops first
  const move = (i, to) => {
    if (editingStage >= 0) stopEditing();
    const x = lineStages.splice(i, 1)[0]; lineStages.splice(to, 0, x); renderStages(); refresh();
  };
  const mk = (label, fn, cls) => {
    const b = document.createElement("button"); b.type = "button"; b.className = "small" + (cls ? " " + cls : "");
    b.textContent = label; b.addEventListener("click", fn); return b;
  };
  lineStages.forEach((st, i) => {
    const li = document.createElement("li"); li.className = "stage-item" + (i === editingStage ? " editing" : "");
    const text = document.createElement("span");
    text.textContent = (i + 1) + ". " + (st.label || st.id) + " (" + st.id + ") · " +
      (st.cost ? st.cost + " bio-mass" : "starting stage") + (st.essence !== undefined ? " · essence " + st.essence : "");
    const btns = document.createElement("span"); btns.className = "row-btns";
    btns.appendChild(mk("Edit", () => startEditStage(i)));
    if (i > 0) btns.appendChild(mk("Up", () => move(i, i - 1)));
    if (i < lineStages.length - 1) btns.appendChild(mk("Down", () => move(i, i + 1)));
    btns.appendChild(mk("Remove", () => {
      if (editingStage >= 0) stopEditing();
      lineStages.splice(i, 1); renderStages(); refresh();
    }, "danger"));
    li.appendChild(text); li.appendChild(btns); ol.appendChild(li);
  });
}
function lineObject() {
  const o = readForm(currentPanel());
  return { id: (o.id || "").trim(), label: o.label, description: o.description,
           stages: lineStages.map(s => JSON.parse(JSON.stringify(s))) };
}
function validateLine(obj) {
  const issues = [];
  const add = (level, msg) => issues.push([level, msg]);
  if (!obj.id) add("bad", "Give the line an id.");
  else if (!ID_RE.test(obj.id)) add("bad", "The id must be lower case letters, digits and underscores, starting with a letter.");
  if (!obj.label) add("warn", "Give the line a name.");
  if (!obj.stages.length) add("bad", "Add at least one stage. The first is where a hatchling starts.");
  const ids = obj.stages.map(s => s.id);
  if (new Set(ids).size !== ids.length) add("bad", "Two stages share an id.");
  if (obj.stages.length && (obj.stages[0].cost || 0) !== 0) add("bad", "The first stage costs no bio-mass.");
  obj.stages.forEach(s => { if (s.id && !ID_RE.test(s.id)) add("bad", "Stage id " + s.id + " must be lower case with underscores."); });
  if (obj.id) {
    const skills = Object.values(drafts().skills).filter(s => s.monster === obj.id);
    if (!skills.length) add("warn", "No skills are drafted on this line yet. Add them in the Skill tab, owned by this line and a stage.");
    skills.forEach(s => {
      if (!obj.stages.some(st => st.id === s.stage)) add("bad", "Skill " + (s.label || "") + " is on stage " + s.stage + ", which this line does not have.");
    });
  }
  if (!issues.length) add("ok", "Looks complete. Add it to the draft.");
  return issues;
}
// A line as monsters.yaml holds it: its stages, each with the skills drafted for that stage.
function lineExport(lid, L) {
  const d = drafts();
  const stages = (L.stages || []).map(st => {
    const taught = Object.entries(d.skills).filter(([sid, s]) => s.monster === lid && s.stage === st.id)
      .map(([sid, s]) => Object.assign({ id: sid }, clean(skillBody(s)) || {}));
    return clean(Object.assign({}, st, taught.length ? { skills: taught } : {})) || { id: st.id };
  });
  return clean({ label: L.label, description: L.description, stages: stages }) || {};
}

buildSelects(); buildRepeaters(); buildChips(); buildChecks();
fillDatalists(); renderDraft();
document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => setTab(t.dataset.tab)));
document.querySelectorAll("input, select, textarea").forEach(el => {
  el.addEventListener("input", refresh);
  el.addEventListener("change", refresh);
});
document.getElementById("save").addEventListener("click", saveCurrent);
document.getElementById("clear").addEventListener("click", () => {
  const panel = currentPanel();
  writeForm(panel, {});
  if (currentKind === "monster") { lineStages = []; editingStage = -1; setEditUi(false); renderStages(); }
  refresh();
});
document.getElementById("add-stage").addEventListener("click", () => {
  const st = readStage();
  if (!st.id || !ID_RE.test(st.id)) { alert("Give the stage an id: lower case letters, digits and underscores."); return; }
  if (lineStages.some((s, i) => s.id === st.id && i !== editingStage)) { alert("That stage id is already in this line."); return; }
  if (editingStage >= 0) {
    lineStages[editingStage] = st;
    editingStage = -1;
    setEditUi(false);
  } else {
    lineStages.push(st);
  }
  clearStageFields(); renderStages(); refresh();
});
document.getElementById("cancel-stage").addEventListener("click", stopEditing);
document.getElementById("clear-stage").addEventListener("click", clearStageFields);
document.getElementById("export").addEventListener("click", () => {
  const dd = drafts();
  if (!Object.keys(dd.classes).length && !Object.keys(dd.skills).length && !Object.keys(dd.abilities).length && !Object.keys(dd.lines).length) {
    alert("The draft is empty."); return;
  }
  download("design_draft.yaml", draftYaml());
});
document.getElementById("copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(draftYaml()); document.getElementById("copy").textContent = "Copied"; setTimeout(() => document.getElementById("copy").textContent = "Copy YAML", 1500); }
  catch (e) { alert("Copy did not work in this browser. Use Download instead."); }
});
document.getElementById("wipe").addEventListener("click", () => {
  if (!confirm("Clear the whole draft? This cannot be undone.")) return;
  saveDrafts(emptyDraft()); lineStages = []; editingStage = -1; setEditUi(false); renderStages(); renderDraft(); fillDatalists();
});
function loadExamples() {
  const d = drafts();
  const added = [];
  Object.entries(D.examples).forEach(([kind, entries]) => {
    Object.entries(entries).forEach(([id, o]) => {
      if (!d[kind][id]) { d[kind][id] = JSON.parse(JSON.stringify(o)); added.push(id); }
    });
  });
  saveDrafts(d);
  renderDraft(); fillDatalists(); refresh();
  alert(added.length ? "Added " + added.length + " examples: " + added.join(", ") + ". Edit them from the draft list."
                     : "The examples are already in the draft. Delete an example from the draft to load it again.");
}
document.getElementById("examples").addEventListener("click", loadExamples);
setTab("class");
</script>
</body>
</html>
"""
