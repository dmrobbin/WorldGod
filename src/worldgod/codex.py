"""The codex: a clickable set of HTML pages describing every class and skill in the content.

Open reports/codex/index.html in a browser and click through. Each class and skill has its own page with its
effects explained in plain words. Lists show each entry's progress: whether it has an archetype (its drives and
work), skills, prerequisites, and how many people of that class the seed world has. Regenerate it after any change
to content/classes.yaml or content/skills.yaml:

    python simulate.py codex
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from .combat import DAMAGE_TYPES
from .content import build_world
from .model import World

CSS = """
:root{--bg:#f6f6f4;--fg:#1d1d1f;--muted:#6b6b72;--card:#fff;--line:#e2e2de;--accent:#2563eb;--ok:#15803d;--warn:#b45309}
@media (prefers-color-scheme: dark){:root{--bg:#131316;--fg:#ededf0;--muted:#9c9ca6;--card:#1c1c21;--line:#2e2e36;--accent:#7aa2ff;--ok:#4ade80;--warn:#fbbf24}}
*{box-sizing:border-box}
body{font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--fg);margin:0}
header,main{max-width:1000px;margin:0 auto;padding:16px}
header{padding-bottom:0}
h1{font-size:24px;margin:10px 0 4px}
h2{font-size:18px;margin:0 0 10px}
nav.crumbs{font-size:13px;color:var(--muted);margin-top:6px}
nav.top{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 4px}
nav a,a{color:var(--accent)}
nav.top a{text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:4px 12px;background:var(--card)}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:14px 0}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.03em}
dl{display:grid;grid-template-columns:max-content 1fr;gap:6px 16px;margin:0}
dt{color:var(--muted)}
dd{margin:0}
.muted{color:var(--muted)}
.pill{display:inline-block;border-radius:999px;padding:1px 9px;font-size:12px;border:1px solid var(--line);margin:1px 3px 1px 0}
.ok{color:var(--ok)} .todo{color:var(--warn)}
.empty{color:var(--muted);font-style:italic}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px}
.grid a{display:block;text-decoration:none;border:1px solid var(--line);border-radius:8px;padding:10px 12px;background:var(--card)}
.grid a:hover{border-color:var(--accent)}
.grid small{display:block;color:var(--muted)}
[hidden]{display:none!important}
.toolbar{display:flex;flex-wrap:wrap;gap:8px 10px;align-items:center;margin:0 0 6px}
.toolbar input[type=search]{flex:1 1 260px;min-width:0;font:inherit;padding:8px 12px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
.toolbar label{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--muted)}
.toolbar select,.toolbar button{font:inherit;font-size:14px;padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
.toolbar button{cursor:pointer}
.toolbar select:hover,.toolbar button:hover{border-color:var(--accent)}
.toolbar input:focus-visible,.toolbar select:focus-visible,.toolbar button:focus-visible,a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.count{font-size:13px;color:var(--muted);margin-left:auto;white-space:nowrap}
h2 .muted{font-size:13px;font-weight:400;margin-left:6px}
h3.family,h4.family{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin:18px 0 6px}
tbody tr:hover{background:color-mix(in srgb,var(--accent) 6%,transparent)}
td.sum{color:var(--muted);max-width:420px}
.tag{display:inline-block;font-size:12px;border-radius:6px;padding:1px 8px;border:1px solid var(--line)}
.tag-class{color:var(--accent)} .tag-skill{color:var(--ok)} .tag-term{color:var(--warn)}
.trees{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin-top:8px}
.tree-card{border:1px solid var(--line);border-radius:10px;padding:12px 14px;background:var(--bg)}
.tree-root{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-weight:600;margin-bottom:8px}
.tree-root a{text-decoration:none}
.tree,.tree ul{list-style:none;margin:0;padding-left:18px;border-left:1px solid var(--line)}
.tree li{position:relative;padding:5px 0}
.tree li::before{content:"";position:absolute;left:-18px;top:15px;width:14px;border-top:1px solid var(--line)}
.node{display:block;line-height:1.4}
.node small{display:block;color:var(--muted);font-size:13px}
.node-skill > a{font-weight:600}
.node-skill > a::before{content:"";display:inline-block;width:8px;height:8px;border-radius:2px;background:var(--ok);margin-right:7px}
.node-level,.node-stat,.node-gear,.node-kill{color:var(--muted);font-size:14px}
.node-level::before,.node-stat::before,.node-gear::before,.node-kill::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--warn);margin-right:7px}
@media (max-width:640px){
  header,main{padding:12px}
  section{padding:14px;min-width:0;max-width:100%;overflow:hidden}
  main,header{min-width:0}
  th,td{padding:6px 5px}
  table{display:block;overflow-x:auto}
  .toolbar label{width:100%;justify-content:space-between}
  .toolbar select{flex:1 1 auto;min-width:0;max-width:100%}
  .count{margin-left:0}
}
"""


def e(value) -> str:
    return html.escape(str(value))


def _cname(cls_id: str) -> str:
    """A class's display name: classes have no label of their own, so their id, in title case."""
    from .names import title_case
    return title_case(cls_id)


def page(title: str, body: str, depth: int, crumbs: str = "") -> str:
    """A full page. `depth` is how many folders down it sits, so links to the top still work."""
    up = "../" * depth
    nav = (f'<nav class="top"><a href="{up}index.html">Home</a><a href="{up}classes.html">Classes</a>'
           f'<a href="{up}skills.html">Skills</a><a href="{up}monsters.html">Monsters</a>'
           f'<a href="{up}glossary.html">Glossary</a></nav>')
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{e(title)} · WorldGod codex</title>"
            f"<link rel='stylesheet' href='{up}style.css'></head><body>"
            f"<header><h1>{e(title)}</h1>"
            f"<nav class='crumbs'>{crumbs}</nav>{nav}</header>"
            f"<main>{body}</main><script>{PAGE_SCRIPT}</script></body></html>")


def _grade_text(config: dict, grade: str) -> str:
    rate = config.get("character", {}).get("grade_rate", {}).get(grade)
    return f"{grade}" + (f" (about {rate:g} a level)" if rate is not None else "")


def _prereq_text(content, spec: dict, cls: dict | None = None) -> list[str]:
    """The words for a class's prerequisites (`spec` is its `prerequisites`; `cls` is the class itself, which may ask for one-of or all-of classes: G14 E14)."""
    lines = []
    from .progression import class_needs
    needs, mode = class_needs(cls) if cls is not None else (dict(spec.get("classes", {})), "all")
    if not spec and not needs:
        return ["No requirements beyond being a person of the right class."]
    if mode == "any":
        lines.append("Reach " + " or ".join(f"level {level} as a {required.replace('_', ' ')}" for required, level in needs.items()) + ".")
    else:
        for required, level in needs.items():  # a level reached in the class below it (in each of them, for a class that asks for several)
            lines.append(f"Reach level {level} as a {required.replace('_', ' ')}.")
    for category in spec.get("equipped", []):
        lines.append(f"Hold a {category.replace('_', ' ')} in your right hand.")
    for category, count in spec.get("kills", {}).items():
        lines.append(f"Have made {count} kill{'s' if count != 1 else ''} with a {category.replace('_', ' ')}.")
    return lines


def _effect_text(effect: dict) -> list[str]:
    """Each effect key in plain words. Multipliers are shares added to the strength, attack or defence in battle."""
    words = {
        "strength": "adds {v:.0%} power to their attacks, skills and spells in every battle",
        "attack": "adds {v:.0%} to attack when the fighter attacks",
        "defence": "adds {v:.0%} to defence when the fighter defends",
        "rally": "lifts their side by {v:.0%} for each point of charisma above 15, when they lead",
        "per_ally": "adds {v:.0%} to defence for each other defender who has the same skill (shield wall)",
        "craft": "raises the grade of what they make by one, {v:.0%} of the time",
        "recruit": "adds {v:.0%} to the chance that a commoner joins them",
        "persuade": "adds {v:.0%} to the chance that a persuasion works",
        "ward": "adds {v:.0%} to the ward against magic (the spells and the curses)",
        "dodge": "adds {v:.0%} chance to avoid an attack that would have landed",
        "crit_chance": "adds {v:.0%} chance that each attack they land is a critical hit",
        "crit_damage": "adds {v:.0%} to the damage of a critical hit",
        "hit": "adds {v:.0%} to the chance to hit",
        "thrift": "takes {v:.0%} off the mana a spell costs",
        "burn_longer": "makes the burns they inflict last {v:g} turn longer",
        "freeze_longer": "makes the freezes they inflict last {v:g} turn longer",
        "shock_stun": "adds {v:.0%} to the chance a shock they inflict costs its holder the turn",
        "freeze_slowed": "gives their ice damage a {v:.0%} chance to freeze a slowed enemy",
        "burn_spread": "spreads the burn of an enemy that falls burning to the others",
        "convergence": "adds {v:.0%} to the damage an enemy takes once fire, ice and lightning have all struck it within 3 turns",
        "cycle_cost": "takes {v:.0%} off a spell whose element differs from the last spell's",
        "twin_cast": "takes {v:.0%} off the mana of a blade skill used right after a spell",
        "imbue_bonus": "adds {v:.0%} to the damage of an imbued attack",
        "spellstrike": "gives a blade skill a {v:.0%} chance to cast their last spell again, free",
        "weaving": "makes every {v:g}th spell they cast cost no mana",
        "mana_bonus": "adds {v:.0%} to their mana pool",
        "debuff_longer": "makes the weaken, vulnerable, slow, blind, root, fear, silence, charm, mark, poison, bleed and burn they inflict last {v:g} turn longer",
        "misery": "adds {v:.0%} to a spell's damage for each debuff its target carries",
        "ward_pierce": "has their void spells ignore {v:.0%} of the enemy's ward",
        "shield_bonus": "makes the shields they give absorb {v:.0%} more",
        "interpose": "lets them take, once a fight, an attack that would fell an ally",
        "circle": "makes the allies beside them in their row take {v:.0%} less damage",
        "aegis_aura": "makes their whole party take {v:.0%} less damage",
        "ward_reflect": "sends {v:.0%} of the damage their ward takes off a spell back at its caster",
        "bastion": "makes the foes they have taunted deal {v:.0%} less damage",
        "retribution": "makes a foe that strikes them take {v:.0%} more damage from their party",
        "last_bastion": "makes them take {v:.0%} less damage below a quarter of their hit points",
        "steadfast": "keeps them from being staggered or made to act later",
        "max_hp": "adds {v:.0%} to their hit points",
        "enhance_fail_less": "makes an enhance they work fail {v:.0%} less often",
        "essence_thrift": "gives an enchantment they work a {v:.0%} chance to use no essence",
        "enchant_strength": "makes the enchantments they work {v:.0%} stronger",
        "worked_value": "makes gear they have worked sell for {v:.0%} more",
        "enhance_double": "gives a successful enhance they work a {v:.0%} chance to add two levels",
        "enchant_wearer": "makes the enchantments on the gear they wear {v:.0%} stronger",
        "living_enchant": "makes the enchantments on the gear they wear {v:.1%} stronger for each of their levels",
        "enhance_refund": "returns the coin of an enhance they work that fails",
        "buff_longer": "makes the buffs they give last {v:g} turn longer",
        "blind_longer": "makes the blindness they inflict last {v:g} turn longer",
        "fear_longer": "makes the fear they inflict last {v:g} turn longer",
        "silence_longer": "makes the silence they inflict last {v:g} turn longer",
        "root_longer": "makes the roots they inflict last {v:g} turn longer",
        "charm_longer": "makes the charm they inflict last {v:g} turn longer",
        "encore": "gives a spell that buffs the whole party a {v:.0%} chance to cost no mana",
        "unnoticed": "has foes choose them last while another ally stands",
        "confuse_on_miss": "confuses a foe that misses them for a turn",
        "miss_blind": "gives an attack that misses their party a {v:.0%} chance to blind the attacker",
        "fear_exposed": "makes a frightened foe take {v:.0%} more damage",
        "root_exposed": "makes a rooted foe take {v:.0%} more damage",
        "control_exposed": "makes a foe held by stagger, petrify, freeze, charm, fear, root, silence or blindness take {v:.0%} more damage",
        "mirror_copies": "makes a Mirror Image make {v:g} more copy",
        "charm_hold": "gives a charmed foe they hurt a {v:.0%} chance to stay charmed",
        "control_land": "makes their control spells {v:.0%} more likely to land",
        "leadership": "lets a party they lead hold {v:g} more",
        "echo": "has a single-target skill strike once more, for {v:.0%} of its power",
        "unstoppable": "has their skills ignore a shield's block and go uncountered",
        "skill_pierce": "has their skills ignore {v:.0%} of the enemy's armour",
        "refund_miss": "gives back the mana of a skill that lands on no one",
        "buff_power": "makes the attack, dodge, hit and other stat buffs they give {v:.0%} stronger",
        "rally_attack": "gives every ally {v:.0%} more attack with skills while they stand",
        "no_delay": "keeps them from being made to act later",
        "skill_dodge": "gives them {v:.0%} more dodge after a skill, until their next turn",
        "kill_hide": "hides them again when their skill fells a foe",
        "start_hidden": "has them begin every fight hidden",
        "focus_last": "makes their skills do {v:.0%} more to the foe they last hit",
        "chain_free": "makes a ranged skill right after a melee skill cost no mana",
        "read_blade": "makes their next skill on a foe that has attacked them do {v:.0%} more",
        "patient_hunter": "makes a ranged skill after a turn with no attack do {v:.0%} more",
        "ranged_pierce": "has their ranged skills ignore {v:.0%} of the enemy's armour and ward",
        "counter_floor": "makes their counters deal at least {v:.0%} of their basic attack, and able to crit",
        "counter_dodge": "has them strike back at {v:.0%} of their basic attack when they dodge a melee attack",
        "counter_hit": "has them strike back at {v:.0%} of their basic attack when a melee attack lands on them",
        "ranged_armour_pierce": "has their ranged skills ignore {v:.0%} of the enemy's armour",
        "area_cost": "makes their area skills cost {v:.0%} less mana",
        "patient_aim": "makes a ranged skill after a turn with no attack a critical attack",
        "focus_shot": "makes each attack in a row on one foe add {v:.0%} to the next ranged skill at it, up to three",
        "finisher_pierce": "has their finishers ignore {v:.0%} of the enemy's armour",
        "earthshaker": "makes an area skill build one Combo for each foe it lands on, up to {v:g}",
        "immovable": "keeps them from being staggered while they hold {v:g} Combo or more",
        "third_free": "makes every third skill cost no mana and build one more Combo",
        "stagger_resist": "gives them a {v:.0%} chance to shrug off a stagger",
        "keep_back": "makes a foe they hit act later for 1 turn",
        "strip_guard": "has their hits pull the shield and the guard from the foe",
        "set_power": "makes their Set attacks do {v:.0%} more",
        "set_stagger": "gives their Set attacks a {v:.0%} chance to stagger the foe they catch",
        "aerial": "makes the landing of their Jump ignore {v:.0%} of the enemy's armour, and no counter answers it",
        "blood_spray": "makes a foe they fell spray {v:.0%} of the attack on the foes beside it",
        "kill_refund": "gives back the mana of a skill that fells a foe",
        "feast_double": "makes their skills' healing twice as strong below {v:.0%} of their hit points",
        "block_heal": "heals them for {v:.0%} of their maximum hit points when they block an attack",
        "cover_chance": "gives them a {v:.0%} chance to take an attack aimed at an ally",
        "block_low": "doubles their block chance below {v:.0%} of their hit points",
        "rally_stagger": "gives their allies +{v:.0%} attack for each foe they stagger, up to three times over",
        "block_to_hit": "adds their block chance to their chance to hit",
        "skill_block": "gives +{v:.0%} block chance after a skill, until their next turn",
        "frenzy": "makes them act sooner while they hold {v:g} Bloodlust or more",
        "beside_armour": "gives the allies in their row +{v:.0%} armour",
        "no_fear": "keeps them from being made afraid",
        "beside_block": "gives the allies in their row +{v:.0%} block chance",
        "back_cover": "makes their allies in the back row take {v:.0%} less damage from melee attacks",
        "set_every": "makes a Set of theirs strike every foe that acts before them, at {v:.0%} of the attack",
        "heal_power": "makes their heals {v:.0%} stronger",
        "heal_ward": "leaves a ward of {v:.0%} of the healing on each ally they heal",
        "ally_regen": "mends their allies for {v:.0%} of their hit points at the start of each of their turns",
        "shepherd": "makes their heals {v:.0%} stronger on an ally below 30% of its hit points",
        "halo": "makes their allies take {v:.0%} less damage",
        "weapon_lore": "makes the trait of the weapon in their right hand {v:.0%} stronger",
        "speed": "changes their speed by {v:g}",
        "haggle_buy": "makes what they buy {v:.0%} cheaper",
        "haggle_sell": "makes what they sell fetch {v:.0%} more",
        "recruit_terms": "makes the pay a recruit asks of the realm {v:.0%} less",
        "yield": "raises what the land around them yields by {v:.0%} (their work is more productive)",
        "provision": "covers {v:.0%} of their food need from their region's own stock, for free, while it lasts",
    }
    out = []
    for key, value in effect.items():
        kind, _, suffix = key.rpartition("_")
        if key in DAMAGE_TYPES:
            template = f"adds {{v:.0%}} to the damage of their {key} abilities"
        elif kind in DAMAGE_TYPES and suffix in ("bonus", "resist", "pierce"):   # fire_bonus, fire_resist, fire_pierce
            template = {"bonus": f"adds {{v:.0%}} to the damage of their {kind} abilities", "resist": f"shrugs off {{v:.0%}} of the {kind} damage they take",
                        "pierce": f"has their {kind} spells ignore {{v:.0%}} of the enemy's {kind} resistance"}[suffix]
        else:
            template = words.get(key, f"{key} by {{v}}")
        out.append(template.format(v=value))
    return out or ["No effect in battle."]


def _action_effect_text(effects: dict) -> list[str]:
    """An action's effects in plain words. Only the common ones are spelled out; the rest name their key."""
    out = []
    for key, value in effects.items():
        if key == "ability_hit":
            out.append(f"wounds the target with {value.replace('_', ' ')}, for the same damage as in a fight")
        elif key == "target_power":
            out.append(f"lowers the target's power by {abs(value):g}" if value < 0 else f"raises the target's power by {value:g}")
        elif key == "power":
            out.append(f"raises the actor's power by {value:g}")
        elif key == "target_wealth":
            out.append(f"takes up to {abs(value):g} coin from the target")
        elif key == "spend_mp":
            out.append(f"spends {value:g} mana")
        elif key == "chaos":
            out.append(f"pushes the realm toward chaos by {value:g}")
        elif key == "order":
            out.append(f"pushes the realm toward order by {value:g}")
        else:
            out.append(f"{key.replace('_', ' ')}: {value}")
    return out


def _gear_text(gear: str) -> str:
    return {"any": "any gear", "none": "no gear needed", None: "no gear needed",
            "shield": "a shield worn", "heavy_armour": "heavy armour worn",
            "light_weapon": "a light weapon in hand", "blade": "a light or medium weapon in hand", "focus": "a focus (staff or orb) in hand"}.get(gear, gear)


def _population(world: World) -> dict[str, int]:
    counts: dict[str, int] = {}
    for person in list(world.npcs.values()) + list(world.players.values()):
        counts[person.cls] = counts.get(person.cls, 0) + 1
    return counts


def _archetype_of(content, cls_id: str):
    """The archetype a class works through: the one it names, else one of the same name, else none."""
    named = content.classes[cls_id].get("archetype")
    if named and named in content.archetypes:
        return named
    return cls_id if cls_id in content.archetypes else None


def _progress(content, cls_id: str, people: dict[str, int]) -> dict:
    cls = content.classes[cls_id]
    skills = [sid for sid, s in content.skills.items() if s.get("class") == cls_id]
    archetype = _archetype_of(content, cls_id)
    return {
        "skills": len(skills),
        "archetype": bool(archetype and archetype in content.archetypes),
        "actions": len(content.archetypes.get(archetype, {}).get("actions", [])) if archetype else 0,
        "people": people.get(cls_id, 0),
        "prerequisites": bool(cls.get("prerequisites")),
    }


def _status(progress: dict) -> str:
    if progress["people"] and progress["archetype"]:
        return "<span class='ok'>in the world</span>"
    if progress["archetype"]:
        return "<span class='todo'>defined, not in the seed world</span>"
    return "<span class='todo'>not wired</span>"


def build(content, out_dir: Path, seed: str = "codex") -> dict:
    """Write the whole codex into out_dir. Returns counts, so the caller can report them."""
    world = build_world(content, seed)
    people = _population(world)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "classes").mkdir(exist_ok=True)
    (out_dir / "skills").mkdir(exist_ok=True)
    (out_dir / "style.css").write_text(CSS, encoding="utf-8")

    class_ids = sorted(content.classes, key=lambda k: (content.classes[k].get("caste") or "zz", k))
    skill_ids = sorted(content.skills, key=lambda k: (content.skills[k].get("class") or content.skills[k].get("family") or "", content.skills[k].get("level", 0), k))

    written = 0
    for cls_id in class_ids:
        (out_dir / "classes" / f"{cls_id}.html").write_text(
            _class_page(content, cls_id, people), encoding="utf-8")
        written += 1
    for sid in skill_ids:
        (out_dir / "skills" / f"{sid}.html").write_text(_skill_page(content, sid), encoding="utf-8")
        written += 1
    (out_dir / "classes.html").write_text(_classes_list(content, class_ids, people), encoding="utf-8")
    (out_dir / "skills.html").write_text(_skills_list(content, skill_ids), encoding="utf-8")
    (out_dir / "glossary.html").write_text(_glossary(content), encoding="utf-8")
    (out_dir / "monsters").mkdir(exist_ok=True)
    for line_id in content.monsters:
        (out_dir / "monsters" / f"{line_id}.html").write_text(_monster_line_page(content, line_id), encoding="utf-8")
    (out_dir / "monsters.html").write_text(_monsters_list(content), encoding="utf-8")
    (out_dir / "index.html").write_text(_index(content, class_ids, skill_ids, people), encoding="utf-8")
    return {"classes": len(class_ids), "skills": len(skill_ids), "pages": written + 4 + len(content.monsters) + 1}


def _class_page(content, cls_id: str, people: dict[str, int]) -> str:
    cls = content.classes[cls_id]
    progress = _progress(content, cls_id, people)
    caste = cls.get("caste")
    caste_text = {"laborer": "Laborer", "noble": "Noble", "combat": "Combat"}.get(caste, "No caste (not a person of the realm)")
    grades = "".join(f"<tr><td>{e(stat)}</td><td>{e(_grade_text(content.config, g))}</td></tr>"
                     for stat, g in cls.get("grades", {}).items())
    archetype = _archetype_of(content, cls_id)
    arch_html = "<p class='empty'>No archetype: this class does no work of its own yet.</p>"
    if archetype:
        arch = content.archetypes[archetype]
        drives = ", ".join(f"{e(k)} ({v:g})" for k, v in arch.get("drives", {}).items()) or "none"
        actions = []
        for aid in arch.get("actions", []):
            act = content.actions.get(aid, {})
            actions.append(f"<li>{e(act.get('label', aid))}</li>")
        arch_html = (f"<dl><dt>Drives</dt><dd>{drives}</dd><dt>Risk taken</dt>"
                     f"<dd>{arch.get('risk_aversion', 0):g} (lower takes more risks)</dd></dl>"
                     f"<p class='muted'>Work and actions:</p><ul>{''.join(actions) or '<li>none yet</li>'}</ul>")
    own = [sid for sid, s in content.skills.items() if s.get("class") == cls_id]
    family = cls.get("family")
    core = [sid for sid, s in content.skills.items() if s.get("family") == family and family] if family else []

    def skill_list(ids):
        if not ids:
            return "<p class='empty'>None yet.</p>"
        rows = "".join(f"<tr><td><a href='../skills/{e(s)}.html'>{e(content.skills[s]['label'])}</a></td>"
                       f"<td>{content.skills[s].get('level', '')}</td><td>{e(content.skills[s].get('kind', ''))}</td></tr>"
                       for s in ids)
        return f"<table><thead><tr><th>Skill</th><th>Level</th><th>Kind</th></tr></thead><tbody>{rows}</tbody></table>"

    prereq = "".join(f"<li>{e(line)}</li>" for line in _prereq_text(content, cls.get("prerequisites", {}), cls))
    from .gear import trained_lines
    proficient = ", ".join(e(p) for p in trained_lines(content, cls)) or "none"
    tree = ""
    if cls.get("tier", "basic") != "basic":
        tree = (f"<section><h2>Unlock tree</h2><p class='muted'>What this class needs before it will accept a person, "
                f"and where each required skill is taught.</p>{_unlock_tree(content, cls_id, prefix='../', link=False)}"
                "</section>")
    body = (
        f"<section><h2>Summary</h2><dl>"
        f"<dt>Tier</dt><dd>{e(cls.get('tier', 'basic'))}</dd>"
        f"<dt>Caste</dt><dd>{e(caste_text)}</dd>"
        f"<dt>Core passive</dt><dd>{_core_passive_html(content, cls_id)}</dd>"
        f"<dt>Family</dt><dd>{e(family or 'none')}</dd>"
        f"<dt>Side</dt><dd>{e(cls.get('side', 'neutral'))}</dd>"
        f"<dt>Training cost</dt><dd>{e(cls.get('training_cost', content.config['progression']['default_cost']))} coin</dd>"
        f"<dt>Mana stat</dt><dd>{e(cls.get('mana_stat', 'WIS (default)'))}</dd>"
        f"<dt>Wears</dt><dd>{e(', '.join(w.replace('_', ' ') for w in cls.get('wear', [])) or 'nothing')}</dd>"
        f"<dt>Proficient with</dt><dd>{proficient}</dd>"
        f"<dt>Jobs (XP from)</dt><dd>{e(', '.join(cls.get('jobs', [])) or 'none')}</dd>"
        f"</dl></section>"
        f"<section><h2>Progress</h2><dl>"
        f"<dt>Status</dt><dd>{_status(progress)}</dd>"
        f"<dt>People of this class in the seed world</dt><dd>{progress['people']}</dd>"
        f"<dt>Archetype</dt><dd>{'yes, ' + str(progress['actions']) + ' actions' if progress['archetype'] else 'no'}</dd>"
        f"<dt>Skills</dt><dd>{len(own)} of its own</dd>"
        f"</dl></section>"
        f"<section><h2>Prerequisites</h2><ul>{prereq}</ul></section>"
        f"{tree}"
        f"<section><h2>Growth</h2><p class='muted'>Each level, each stat grows at its grade's rate.</p>"
        f"<table><thead><tr><th>Stat</th><th>Grade</th></tr></thead><tbody>{grades}</tbody></table></section>"
        f"<section><h2>Work and drives</h2>{arch_html}</section>"
        f"<section><h2>Skills of this class</h2>{skill_list(own)}</section>"
        f"<section><h2>Core skills of the {e(family or 'none')} family</h2>"
        f"<p class='muted'>Core skills belong to a family and are kept through a class change.</p>{skill_list(core)}</section>"
    )
    crumbs = f"<a href='../index.html'>Home</a> &rsaquo; <a href='../classes.html'>Classes</a> &rsaquo; {e(_cname(cls_id))}"
    return page(_cname(cls_id), body, depth=1, crumbs=crumbs)


def _slot_html(content, sid: str) -> str:
    """What the skill replaces, and what it is one choice of."""
    s = content.skills[sid]
    parts = []
    if s.get("upgrade_of"):
        base = content.skills[s["upgrade_of"]]
        parts.append(f"<p>An upgrade: it replaces <a href='{e(s['upgrade_of'])}.html'>{e(base['label'])}</a> "
                     f"once learned, so only this version applies.</p>")
    if s.get("choice"):
        options = sorted(o for o, v in content.skills.items() if v.get("choice") == s["choice"])
        links = ", ".join(f"<a href='{e(o)}.html'>{e(content.skills[o]['label'])}</a>" for o in options)
        parts.append(f"<p>A choice: one of {links}. A person learns one of them and not the others.</p>")
    return f"<section><h2>Upgrades and choices</h2>{''.join(parts)}</section>" if parts else ""


def _core_passive_html(content, cls_id: str) -> str:
    """The passive every advanced class has, linked, or a note that there is none."""
    for sid, s in content.skills.items():
        if s.get("class") == cls_id and s.get("core_passive"):
            return f"<a href='../skills/{e(sid)}.html'>{e(s['label'])}</a>"
    return "<span class='muted'>none</span>"


def _skill_page(content, sid: str) -> str:
    s = content.skills[sid]
    owner = s.get("class")
    family = s.get("family")
    if s.get("monster"):
        who = f"the monster line {e(s['monster'])}, at its {e(s['stage'])} stage"
    elif owner:
        who = f"<a href='../classes/{e(owner)}.html'>{e(_cname(owner))}</a>"
    else:
        members = [c for c, v in content.classes.items() if v.get("family") == family]
        who = "every class in the " + e(family) + " family: " + ", ".join(
            f"<a href='../classes/{e(m)}.html'>{e(_cname(m))}</a>" for m in members)
    needs = ", ".join(f"<a href='{e(r)}.html'>{e(content.skills[r]['label'])}</a>" for r in s.get("requires_skills", [])) or "none"
    if s.get("kind") == "active":
        act = content.actions.get(s.get("action"), {})
        label = act.get("label", s.get("action")).replace("{target}", "the target")
        effects = "".join(f"<li>{e(x)}</li>" for x in _action_effect_text(act.get("effects", {})))
        effect_html = (f"<p>Used as an action: <strong>{e(label)}</strong>. Each use spends {s.get('mp', 0)} mana.</p>"
                       f"<p class='muted'>What the action does:</p><ul>{effects or '<li>nothing else</li>'}</ul>")
    else:
        mp = s.get("mp", 0)
        cost = "free to keep" if not mp else f"{mp} mana toggle"
        effect_html = f"<ul>{''.join(f'<li>{e(x)}</li>' for x in _effect_text(s.get('effect', {})))}</ul><p class='muted'>{cost}.</p>"
    body = (
        f"<section><h2>What it does</h2><p>{e(s.get('description', ''))}</p>"
        f"<dl><dt>Kind</dt><dd>{e(s.get('kind'))}</dd>"
        f"<dt>Learned at level</dt><dd>{e(s.get('level'))}</dd>"
        f"<dt>Needs skills</dt><dd>{needs}</dd>"
        f"<dt>Gear</dt><dd>{e(_gear_text(s.get('gear')))}</dd>"
        f"<dt>Taught to</dt><dd>{who}</dd></dl></section>"
        f"{_slot_html(content, sid)}"
        f"<section><h2>Effect</h2>{effect_html}</section>"
    )
    crumbs = f"<a href='../index.html'>Home</a> &rsaquo; <a href='../skills.html'>Skills</a> &rsaquo; {e(s['label'])}"
    return page(s["label"], body, depth=1, crumbs=crumbs)


CASTES = [("laborer", "Laborer"), ("noble", "Noble"), ("combat", "Combat"), ("", "No caste")]
TIER_ORDER = {"basic": 0, "advanced": 1, "epic": 2, "hybrid": 3}

CLASS_SORTS = [
    ("name:asc", "Name A to Z"), ("name:desc", "Name Z to A"), ("tier-order:asc", "Tier, basic first"),
    ("skills:desc", "Most skills"), ("skills:asc", "Fewest skills"), ("people:desc", "Most people in the world"),
]
SKILL_SORTS = [
    ("name:asc", "Name A to Z"), ("name:desc", "Name Z to A"), ("level:asc", "Level, low first"),
    ("level:desc", "Level, high first"), ("owner:asc", "Class or family"), ("kind:asc", "Kind"),
]
INDEX_SORTS = [
    ("name:asc", "Name A to Z"), ("name:desc", "Name Z to A"), ("type:asc", "Type"), ("caste:asc", "Caste"),
    ("family:asc", "Family"), ("level:asc", "Skill level, low first"), ("level:desc", "Skill level, high first"),
]

TERMS = [
    ("Caste", "A broad group a person belongs to: Laborer (work the land and trades), Noble (rule, faith and learning), Combat (fight for coin or power). Monsters have no caste."),
    ("Grade (F to A)", "How fast each stat grows per level in a class. A grows fastest. The rate is in config.yaml under character.grade_rate."),
    ("Family", "A group of classes that share core skills, such as martial or arcane. Core skills are kept through a class change."),
    ("Side", "Which way a class leans in the order and chaos balance: order, chaos, or neutral."),
    ("Passive skill", "Acts on its own while its gear condition holds. Some have a mana toggle."),
    ("Active skill", "Used as an action. Each use spends its mana."),
    ("Mana (mp)", "The pool a person spends on active skills and keeps for passives with a mana toggle."),
    ("Strength", "The number a fighter's power is multiplied by in battle, raised by weapon, skills and rally."),
    ("Attack and defence", "Multipliers added to a fighter's strength when they attack or defend."),
    ("Per ally", "Adds defence for each other defender who has the same skill, such as shield wall."),
    ("Rally", "A leader lifts their whole side. It scales with charisma above 15."),
    ("Prerequisites", "What a person must have before a class will accept them: level, stats, skills, what they hold, or kills."),
    ("Training cost", "Coin paid to a trainer to change into a class. The guild trains combat classes for a fee (guild.training_fee)."),
    ("Archetype", "The drives (what a person wants) and the actions they may take. Classes with no archetype do no work yet."),
    ("Rank (F to A)", "Adventurers and dungeons are graded F (rookie) to A (strongest). See the dungeon ranks in the reference."),
    ("Tier", "Basic: anyone who meets the generic requirements. Advanced: needs a skill from a specific class, and a trainer of its family. Epic and hybrid: the top tiers, which need skills from advanced classes."),
    ("Legacy", "Each reclass into a class adds one legacy level to each family the class names. Legacy adds to attack and strength in combat: the levels in the families of the person's class, added up. It is kept when they change class."),
    ("Retained stats", "On changing class, a person keeps 5% of the stats they had before, on top of the stats their new level gives."),
    ("Retiree", "A retired adventurer at level 50, one per class family. Protected, housed and fed by the guild, and the trainer of advanced classes in their family."),
]

# The script behind every search box, filter, sort and reset in the codex. It only touches elements that carry
# data-item, data-list, data-group and the toolbar controls, so pages without a toolbar are left alone.
PAGE_SCRIPT = r"""
(function () {
  var search = document.querySelector('[data-search]');
  var sort = document.querySelector('[data-sort]');
  var facets = [].slice.call(document.querySelectorAll('[data-facet]'));
  var reset = document.querySelector('[data-reset]');
  var count = document.querySelector('[data-count]');
  var empty = document.querySelector('[data-empty]');
  var items = [].slice.call(document.querySelectorAll('[data-item]'));
  var counted = items.filter(function (el) { return !el.hasAttribute('data-tree'); });
  var lists = [].slice.call(document.querySelectorAll('[data-list]'));
  var groups = [].slice.call(document.querySelectorAll('[data-group]'));
  if (!search && !sort && !facets.length) return;

  function compare(a, b, key, dir) {
    var x = a.getAttribute('data-' + key) || '';
    var y = b.getAttribute('data-' + key) || '';
    if (x === '' && y === '') return 0;
    if (x === '') return 1;
    if (y === '') return -1;
    var number = /^-?[0-9]+(\.[0-9]+)?$/;
    if (number.test(x) && number.test(y)) return (parseFloat(x) - parseFloat(y)) * dir;
    return x.localeCompare(y, undefined, { numeric: true, sensitivity: 'base' }) * dir;
  }

  function apply() {
    var words = search ? search.value.trim().toLowerCase().split(/\s+/).filter(Boolean) : [];
    items.forEach(function (el) {
      var text = el.textContent.toLowerCase();
      var ok = words.every(function (w) { return text.indexOf(w) !== -1; });
      facets.forEach(function (f) {
        if (f.value && el.getAttribute('data-' + f.getAttribute('data-facet')) !== f.value) ok = false;
      });
      el.hidden = !ok;
    });
    if (sort) {
      var parts = sort.value.split(':');
      var key = parts[0];
      var dir = parts[1] === 'desc' ? -1 : 1;
      lists.forEach(function (list) {
        var kids = [].filter.call(list.children, function (c) { return c.hasAttribute('data-item'); });
        kids.sort(function (a, b) { return compare(a, b, key, dir); });
        kids.forEach(function (k) { list.appendChild(k); });
      });
    }
    groups.forEach(function (g) { g.hidden = !g.querySelector('[data-item]:not([hidden])'); });
    var visible = counted.filter(function (el) { return !el.hidden; }).length;
    if (count) count.textContent = 'Showing ' + visible + ' of ' + counted.length;
    if (empty) empty.hidden = visible > 0;
  }

  if (search) {
    search.addEventListener('input', apply);
    search.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && search.value) { search.value = ''; apply(); }
    });
  }
  facets.concat(sort ? [sort] : []).forEach(function (c) { c.addEventListener('change', apply); });
  if (reset) {
    reset.addEventListener('click', function () {
      if (search) search.value = '';
      facets.forEach(function (f) { f.value = ''; });
      if (sort) sort.selectedIndex = 0;
      apply();
      if (search) search.focus();
    });
  }
  document.addEventListener('keydown', function (ev) {
    var tag = document.activeElement ? document.activeElement.tagName : '';
    if (search && ev.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(tag)) {
      ev.preventDefault();
      search.focus();
    }
  });
  apply();
})();
"""


def _term_id(term: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")


def _caste_name(caste) -> str:
    return dict(CASTES).get(caste or "", "No caste")


def _attrs(**values) -> str:
    """The data- attributes the list script sorts and filters by. Empty values are left out."""
    out = []
    for key, value in values.items():
        if value is None or value == "":
            continue
        out.append(f" data-{key.replace('_', '-')}='{e(value)}'")
    return "".join(out)


def _toolbar(placeholder, sorts, facets=()) -> str:
    """The search box, filters, sort and reset above a list. The script in page() makes them work."""
    filters = ""
    for key, label, options in facets:
        opts = "".join(f"<option value='{e(v)}'>{e(t)}</option>" for v, t in options)
        filters += (f"<label>{e(label)} <select data-facet='{e(key)}' aria-label='{e(label)}'>"
                    f"<option value=''>All</option>{opts}</select></label>")
    order = "".join(f"<option value='{e(v)}'>{e(t)}</option>" for v, t in sorts)
    return ("<div class='toolbar' role='search'>"
            f"<input type='search' data-search aria-label='Search' placeholder='{e(placeholder)}' autocomplete='off'>"
            f"{filters}<label>Sort <select data-sort aria-label='Sort'>{order}</select></label>"
            "<button type='button' data-reset>Reset</button>"
            "<span class='count' data-count aria-live='polite'></span></div>"
            "<p class='empty' data-empty hidden>Nothing matches. Try fewer words, or clear a filter.</p>")


def _skill_branch(content, sid: str, prefix: str, trail: frozenset) -> str:
    """One skill in an unlock tree: where it is taught, and the skills it needs in turn."""
    s = content.skills[sid]
    meta = [f"level {s.get('level', '?')}"]
    if s.get("class"):
        meta.append(f"taught by <a href='{prefix}classes/{e(s['class'])}.html'>{e(_cname(s['class']))}</a>")
    else:
        meta.append(f"core of the {e(s.get('family') or 'no')} family")
    kids = [_skill_branch(content, r, prefix, trail | {sid})
            for r in s.get("requires_skills", []) if r in content.skills and r not in trail]
    sub = f"<ul>{''.join(kids)}</ul>" if kids else ""
    return (f"<li><span class='node node-skill'><a href='{prefix}skills/{e(sid)}.html'>{e(s['label'])}</a>"
            f"<small>{' · '.join(meta)}</small></span>{sub}</li>")


def _unlock_tree(content, cls_id: str, prefix: str = "", link: bool = True) -> str:
    """What an advanced or epic class needs before it will accept a person, as a tree of skills."""
    cls = content.classes[cls_id]
    pre = cls.get("prerequisites") or {}
    nodes = []
    from .progression import class_needs
    needs, mode = class_needs(cls)
    if mode == "any" and needs:
        links = " or ".join(f"level {e(level)} as a <a href='{prefix}classes/{e(required)}.html'>{e(_cname(required))}</a>" for required, level in needs.items())
        nodes.append(f"<li><span class='node node-class'>Reach {links}</span></li>")
    else:
        for required, level in needs.items():
            nodes.append(f"<li><span class='node node-class'>Reach level {e(level)} as a "
                         f"<a href='{prefix}classes/{e(required)}.html'>{e(_cname(required))}</a></span></li>")
    for category in pre.get("equipped", []):
        nodes.append(f"<li><span class='node node-gear'>Hold a {e(category.replace('_', ' '))} in hand</span></li>")
    for category, count in pre.get("kills", {}).items():
        plural = "s" if count != 1 else ""
        nodes.append(f"<li><span class='node node-kill'>{e(count)} kill{plural} with a "
                     f"{e(category.replace('_', ' '))}</span></li>")
    tier = cls.get("tier", "basic")
    name = _cname(cls_id)
    title = f"<a href='{prefix}classes/{e(cls_id)}.html'>{e(name)}</a>" if link else e(name)
    body = "".join(nodes) or "<li><span class='node'>No requirements beyond the class itself.</span></li>"
    attrs = _attrs(name=name.lower(), tier=tier, tier_order=TIER_ORDER.get(tier, 0), level=max(needs.values(), default=None),
                   caste=cls.get("caste") or "", family=cls.get("family") or "")
    return (f"<div class='tree-card' data-item data-tree{attrs}>"
            f"<div class='tree-root'>{title}<span class='pill'>{e(tier)}</span></div>"
            f"<ul class='tree'>{body}</ul></div>")


def _class_row(content, cid: str, people: dict[str, int]) -> str:
    cls = content.classes[cid]
    p = _progress(content, cid, people)
    tier = cls.get("tier", "basic")
    attrs = _attrs(name=_cname(cid).lower(), tier=tier, tier_order=TIER_ORDER.get(tier, 0),
                   skills=p["skills"], people=p["people"])
    return (f"<tr data-item{attrs}><td><a href='classes/{e(cid)}.html'>{e(_cname(cid))}</a></td>"
            f"<td><span class='pill'>{e(tier)}</span></td><td>{p['skills']}</td><td>{p['people']}</td>"
            f"<td>{_status(p)}</td></tr>")


def _classes_list(content, class_ids, people) -> str:
    toolbar = _toolbar("Search classes, skills and traits", CLASS_SORTS, [
        ("tier", "Tier", [("basic", "Basic"), ("advanced", "Advanced"), ("epic", "Epic")]),
    ])
    sections = []
    for caste, caste_name in CASTES:
        members = [c for c in class_ids if (content.classes[c].get("caste") or "") == caste]
        if not members:
            continue
        families = []
        for fam in sorted({content.classes[c].get("family") or "" for c in members}):
            group = [c for c in members if (content.classes[c].get("family") or "") == fam]
            rows = "".join(_class_row(content, c, people) for c in group)
            table = ("<table><thead><tr><th>Class</th><th>Tier</th><th>Skills</th><th>In seed world</th>"
                     f"<th>Status</th></tr></thead><tbody data-list>{rows}</tbody></table>")
            advanced = [c for c in group if content.classes[c].get("tier", "basic") != "basic"]
            trees = ""
            if advanced:
                cards = "".join(_unlock_tree(content, c) for c in advanced)
                trees = ("<h4 class='family'>Unlock trees</h4>"
                         "<p class='muted'>What each advanced and epic class needs before it will accept a person.</p>"
                         f"<div class='trees' data-list>{cards}</div>")
            label = f"{fam.title()} family" if fam else "No family"
            families.append(f"<div data-group><h3 class='family'>{e(label)}</h3>{table}{trees}</div>")
        sections.append(f"<section data-group><h2>{e(caste_name)} <span class='muted'>{len(members)} classes</span></h2>"
                        f"{''.join(families)}</section>")
    intro = (f"<p class='muted'>{len(class_ids)} classes, grouped by caste and then by family. "
             "Advanced and epic classes have an unlock tree showing what they need.</p>")
    body = f"<section>{intro}{toolbar}</section>{''.join(sections)}"
    return page("Classes", body, depth=0, crumbs="<a href='index.html'>Home</a> &rsaquo; Classes")


def _skill_row(content, sid: str) -> str:
    s = content.skills[sid]
    owner = s.get("class")
    if s.get("monster"):
        where = f"monster line {e(s['monster'])}, {e(s['stage'])} stage"
        owner_text = f"monster {s['monster']}"
    elif owner:
        where = f"<a href='classes/{e(owner)}.html'>{e(_cname(owner))}</a>"
        owner_text = _cname(owner)
    else:
        where = f"{e(s.get('family', ''))} family (core)"
        owner_text = f"{s.get('family', '')} family (core)"
    attrs = _attrs(name=s["label"].lower(), owner=owner_text.lower(), kind=s.get("kind"), level=s.get("level"))
    return (f"<tr data-item{attrs}><td><a href='skills/{e(sid)}.html'>{e(s['label'])}</a></td><td>{where}</td>"
            f"<td>{e(s.get('kind', ''))}</td><td>{e(s.get('level', ''))}</td>"
            f"<td class='sum'>{e(s.get('description', ''))}</td></tr>")


def _skills_list(content, skill_ids) -> str:
    toolbar = _toolbar("Search skills and summaries", SKILL_SORTS, [
        ("kind", "Kind", [("active", "Active"), ("passive", "Passive")]),
    ])
    rows = "".join(_skill_row(content, sid) for sid in skill_ids)
    body = (f"<section><p class='muted'>{len(skill_ids)} skills. Core skills (family) are learned by every class in "
            f"that family.</p>{toolbar}<table><thead><tr><th>Skill</th><th>Class or family</th><th>Kind</th>"
            f"<th>Level</th><th>Summary</th></tr></thead><tbody data-list>{rows}</tbody></table></section>")
    return page("Skills", body, depth=0, crumbs="<a href='index.html'>Home</a> &rsaquo; Skills")


def _glossary(content) -> str:
    rows = "".join(
        f"<tr id='{_term_id(t)}' data-item{_attrs(name=t.lower())}><th style='width:220px'>{e(t)}</th>"
        f"<td>{e(d)}</td></tr>" for t, d in TERMS)
    toolbar = _toolbar("Search terms and definitions", [("name:asc", "Term A to Z"), ("name:desc", "Term Z to A")])
    body = f"<section>{toolbar}<table><tbody data-list>{rows}</tbody></table></section>"
    return page("Glossary", body, depth=0, crumbs="<a href='index.html'>Home</a> &rsaquo; Glossary")


def _dir_class(content, cid: str) -> str:
    cls = content.classes[cid]
    tier = cls.get("tier", "basic")
    attrs = _attrs(name=_cname(cid).lower(), type="class", caste=cls.get("caste") or "",
                   family=cls.get("family") or "", tier=tier)
    where = f"{_caste_name(cls.get('caste'))}, {cls.get('family') or 'no family'} family"
    return (f"<tr data-item{attrs}><td><a href='classes/{e(cid)}.html'>{e(_cname(cid))}</a></td>"
            f"<td><span class='tag tag-class'>Class</span></td><td>{e(where)}</td><td>&mdash;</td>"
            f"<td class='sum'>{e(tier.title())} class</td></tr>")


def _dir_skill(content, sid: str) -> str:
    s = content.skills[sid]
    owner = s.get("class")
    cls = content.classes[owner] if owner else {}
    family = s.get("family") or cls.get("family") or ""
    where = _cname(owner) if owner else f"{s.get('family', '')} family (core)"
    if s.get("monster"):
        where = f"monster line {s['monster']}, {s['stage']} stage"
    attrs = _attrs(name=s["label"].lower(), type="skill", caste=cls.get("caste") or "", family=family,
                   level=s.get("level"))
    return (f"<tr data-item{attrs}><td><a href='skills/{e(sid)}.html'>{e(s['label'])}</a></td>"
            f"<td><span class='tag tag-skill'>Skill</span></td><td>{e(where)}</td>"
            f"<td>{e(s.get('level', ''))}</td><td class='sum'>{e(s.get('description', ''))}</td></tr>")


def _dir_term(term: str, definition: str) -> str:
    attrs = _attrs(name=term.lower(), type="term")
    return (f"<tr data-item{attrs}><td><a href='glossary.html#{_term_id(term)}'>{e(term)}</a></td>"
            f"<td><span class='tag tag-term'>Term</span></td><td>Glossary</td><td>&mdash;</td>"
            f"<td class='sum'>{e(definition)}</td></tr>")


def _index(content, class_ids, skill_ids, people) -> str:
    progress = [_progress(content, cid, people) for cid in class_ids]
    wired = sum(1 for p in progress if p["archetype"])
    in_world = sum(1 for p in progress if p["people"])
    with_skills = sum(1 for cid in class_ids if any(s.get("class") == cid for s in content.skills.values()))
    summary = (
        f"<section><h2>Progress</h2><dl>"
        f"<dt>Classes</dt><dd>{len(class_ids)}</dd>"
        f"<dt>With an archetype (doing work)</dt><dd>{wired} of {len(class_ids)}</dd>"
        f"<dt>Present in the seed world</dt><dd>{in_world} of {len(class_ids)}</dd>"
        f"<dt>Classes with skills of their own</dt><dd>{with_skills} of {len(class_ids)}</dd>"
        f"<dt>Skills</dt><dd>{len(skill_ids)}</dd></dl></section>"
    )
    rows = ([_dir_class(content, c) for c in class_ids]
            + [_dir_skill(content, s) for s in skill_ids]
            + [_dir_term(t, d) for t, d in TERMS])
    toolbar = _toolbar("Search classes, skills and terms", INDEX_SORTS, [
        ("type", "Type", [("class", "Classes"), ("skill", "Skills"), ("term", "Terms")]),
    ])
    table = ("<table><thead><tr><th>Name</th><th>Type</th><th>Where</th><th>Level</th><th>Summary</th></tr></thead>"
             f"<tbody data-list>{''.join(rows)}</tbody></table>")
    body = (f"{summary}<section><h2>Everything</h2>"
            "<p class='muted'>Search by name, skill or effect. Use the filters to narrow the list, and the sort menu "
            "to reorder it. The <a href='classes.html'>class list</a> groups classes by caste and family.</p>"
            f"{toolbar}{table}</section>")
    return page("WorldGod codex", body, depth=0)


# --- monster lines -----------------------------------------------------------------------------

def _reqs_text(req: dict) -> str:
    """A stage's requirements in plain words, as the monster must meet them before evolving."""
    parts = []
    if "level" in req:
        parts.append(f"level {req['level']}")
    for stat, minimum in req.get("stats", {}).items():
        parts.append(f"{stat} above {minimum}")
    if "age" in req:
        parts.append(f"{req['age']} cycles at the stage before")
    return "; ".join(parts) or "nothing beyond its bio-mass"


def _roads_of(content, stage: dict) -> list[str]:
    """The roads into a stage with more than one (`requires_any`), in words."""
    from .monsters import roads_of
    return roads_of(content, stage)


def _monster_skill_html(content, sid: str, prefix: str) -> str:
    s = content.skills[sid]
    kind = s.get("kind", "")
    if kind == "active":
        detail = f"ability {s.get('ability', '')}, costs {s.get('mp', 0)} mana"
    else:
        detail = "; ".join(_effect_text(s.get("effect", {})))
        if s.get("mp"):
            detail += f"; {s['mp']} mana toggle"
    return (f"<li><a href='{prefix}skills/{e(sid)}.html'>{e(s['label'])}</a> <span class='muted'>({e(kind)})</span>"
            f"<br><span class='muted'>{e(s.get('description', ''))}</span>"
            f"<br><span class='muted'>{e(detail)}</span></li>")


def _part_li(content, mid: str) -> str:
    from .monsters import mutation_words, slot_label
    spec = content.mutations[mid]
    tags = f"<span class='muted'>{e(slot_label(content, spec['slot']))}, tier {spec.get('tier', 1)}</span>"
    if spec.get("exclusive"):
        tags += " <span class='pill'>Exclusive</span>"
    if spec.get("grants_slot"):
        tags += f" <span class='pill'>Graft: adds {e(slot_label(content, spec['grants_slot']).lower())}</span>"
    up = f" <span class='muted'>(improves {e(content.mutations[spec['upgrades']].get('label', spec['upgrades']))})</span>" if spec.get("upgrades") else ""
    return f"<li><strong>{e(spec.get('label', mid))}</strong>{up} {tags}<br><span class='muted'>{e(mutation_words(spec))}</span></li>"


def _line_body_html(content, line_id: str) -> str:
    """A line's body: its slots, and the parts its creatures can grow by pool (general, its categories', exclusive to its stages) (G12 T7)."""
    from .monsters import body_slots, categories_of, slot_kind, slot_label
    line = content.monsters[line_id]
    last = line["stages"][-1]["id"] if line.get("stages") else None
    slots = body_slots(content, line_id, last)
    cats = []
    for st in line.get("stages", []):
        for c in categories_of(content, line_id, st["id"]):
            if c not in cats:
                cats.append(c)
    families = list(dict.fromkeys([line["family"]] * bool(line.get("family")) + [f for st in line.get("stages", []) for f in st.get("families") or ()]))
    general = [m for m, s in content.mutations.items() if s.get("pool") == "general"]
    granted = {slot_kind(s["grants_slot"]) for s in content.mutations.values() if s.get("grants_slot")}
    fits = {slot_kind(s) for s in slots} | granted   # a part with no slot on this body is not listed
    mine = [m for m, s in content.mutations.items() if s.get("pool") == "category" and s.get("category") in cats and s.get("family") in (None, *families, s.get("category"))
            and slot_kind(s["slot"]) in fits]
    own = [m for m, s in content.mutations.items() if s.get("pool") == "exclusive" and str(s.get("exclusive", "")).startswith(line_id + "/")]
    def block(title, ids):
        return f"<h3>{e(title)} ({len(ids)})</h3><ul>{''.join(_part_li(content, m) for m in ids)}</ul>" if ids else ""
    return (f"<section><h2>Body</h2><p>Body slots: {e(', '.join(slot_label(content, s) for s in slots))}. A monster grows "
            f"{content.config.get('monsters', {}).get('mutations_per_evolution', 1)} parts each time it evolves: at most one general, the rest from its categories "
            f"({e(', '.join(cats) or 'none')}) or exclusive to the stage it has reached.</p>"
            f"{block('Exclusive parts', own)}{block('Category parts', mine)}{block('General parts', general)}</section>")


def _monster_line_page(content, line_id: str) -> str:
    line = content.monsters[line_id]
    cards = []
    for i, st in enumerate(line.get("stages", []), start=1):
        skills = [s["id"] for s in st.get("skills", [])]
        skill_list = "".join(_monster_skill_html(content, sid, "../") for sid in skills) or "<li class='empty'>none</li>"
        branches = st.get("branches", [])
        branch_html = ("<p><strong>Branches:</strong> " + ", ".join(
            f"<a href='{e(b.split('/')[0])}.html'>{e(b)}</a>" for b in branches) + "</p>") if branches else ""
        growth = ", ".join(f"{k} +{v:g}" for k, v in st.get("growth", {}).items()) or "none"
        rating = st.get("rating", "-")
        cards.append(
            f"<section><h2>{i}. {e(st.get('label', st['id']))} <span class='pill'>rating {e(rating)}</span></h2>"
            f"<dl><dt>Bio-mass cost</dt><dd>{e(st.get('cost', 0))}</dd>"
            f"<dt>Essence</dt><dd>{e(st.get('essence', 0))}</dd>"
            f"<dt>Needs to evolve in</dt><dd>{e(_reqs_text(st.get('requires', {})))}{e('; either ' + ', or '.join(_roads_of(content, st))) if st.get('requires_any') else ''}</dd>"
            f"<dt>Skills known first</dt><dd>{e(', '.join(dict.fromkeys([*st.get('requires', {}).get('skills', []), *(s for b in st.get('requires_any') or [] for s in b.get('skills', []))])) or 'none')}</dd>"
            f"<dt>Growth once reached</dt><dd>{e(growth)}</dd></dl>"
            f"{branch_html}<p class='muted'>Skills learned here:</p><ul>{skill_list}</ul></section>")
    body = (f"<section><p>{e(line.get('description', ''))}</p>"
            f"<p class='muted'>{len(line.get('stages', []))} stages. The first stage is where a monster starts.</p></section>"
            + "".join(cards) + _line_body_html(content, line_id))
    crumbs = f"<a href='../index.html'>Home</a> &rsaquo; <a href='../monsters.html'>Monsters</a> &rsaquo; {e(line.get('label', line_id))}"
    return page(line.get("label", line_id), body, depth=1, crumbs=crumbs)


def _monsters_list(content) -> str:
    if not content.monsters:
        body = "<section><p class='empty'>No monster lines are defined yet.</p></section>"
    else:
        cards = "".join(
            f"<a href='monsters/{e(lid)}.html'>{e(line.get('label', lid))}"
            f"<small>{len(line.get('stages', []))} stages</small></a>"
            for lid, line in content.monsters.items())
        body = (f"<section><p class='muted'>{len(content.monsters)} monster lines. A monster evolves along its line, "
                f"spending bio-mass gained from the brood's food. Click a line for its stages.</p>"
                f"<div class='grid'>{cards}</div></section>")
    return page("Monsters", body, depth=0, crumbs="<a href='index.html'>Home</a> &rsaquo; Monsters")
