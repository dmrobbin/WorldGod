from pathlib import Path
import re


def edit(path, pairs):
    p = Path(path)
    t = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert t.count(a) == 1, (path, a[:70], t.count(a))
        t = t.replace(a, b)
    p.write_text(t, encoding="utf-8")


# regions: how many people each can hold, and how many commoners live there at the start
w = Path("content/world.yaml")
t = w.read_text(encoding="utf-8")
for rid, cap, commoners in [("capital", 30, 14), ("ashford", 25, 10), ("marrow", 15, 4), ("thornpass", 15, 6)]:
    head = f"  {rid}:\n"
    assert t.count(head) == 1, rid
    # the name line follows the header; put capacity and commoners right after the header
    t = t.replace(head, head + f"    capacity: {cap}\n    commoners: {commoners}\n", 1)
w.write_text(t, encoding="utf-8")

# every faction may recruit commoners in its own land
import yaml
from worldgod.yamledit import set_value  # noqa: E402
text = w.read_text(encoding="utf-8")
data = yaml.safe_load(text)
for fid, f in data["factions"].items():
    acts = list(f.get("actions", []))
    if "recruit_commoner" not in acts:
        acts.append("recruit_commoner")
    text = set_value(text, ["factions", fid, "actions"], acts)
w.write_text(text, encoding="utf-8")

edit("content/config.yaml", [
("""raids:
""", """population:
  birth_rate: 0.08          # share of the people in a region who could be born each cycle, before crowding
  focus_recruit_ratio: 0.6  # below this share of its land's capacity, a faction focuses on recruiting
  commoner_level: 5         # the level commoners start at

raids:
"""),
])

Path("content/classes.yaml").write_text(Path("content/classes.yaml").read_text(encoding="utf-8") + """
# --- recruits and commoners ---------------------------------------------------

militia:
  grades: {STR: C, DEX: D, CON: C, INT: E, WIS: E, CHA: E}
  jobs: [order, defense, recruit]
""", encoding="utf-8")

Path("content/archetypes.yaml").write_text(Path("content/archetypes.yaml").read_text(encoding="utf-8") + """
villager:
  drives: {wealth: 0.6, security: 0.3, power: 0.2}
  risk_aversion: 0.5
  actions: [repair_for_coin, lie_low]
""", encoding="utf-8")

Path("content/actions.yaml").write_text(Path("content/actions.yaml").read_text(encoding="utf-8") + """
# --- Recruitment: turning the people of one's own land into soldiers ---
recruit_commoner:
  label: "took {target} into the ranks"
  tags: [recruit, order]
  target: commoner_in_region
  gains: {power: 1.0}
  risk: 0.1
  requires: {wealth_min: 1}
  effects: {wealth: -1, recruit_commoner: true}
""", encoding="utf-8")

print("population data written")
