# Skill tree options, from other RPGs

Status: proposals for review. Nothing here changes the content or the engine. The skill names are examples
from `content/skills.yaml`; the real lists are in that file.

**Decision:** Version B with Version C's clusters, approved by Daryl. See `docs/SKILL_TREE_DECISION.md` for the
provisional defaults on the open questions.

## What the references do

- **Final Fantasy X sphere grid.** Each character has a grid of linked nodes: stat nodes, ability nodes and lock
  nodes. They spend points to move along the paths. The Standard grid gives each character their own path; the Expert
  grid puts everyone in the centre with more freedom. (Source: Kotaku, Game8 and StrategyWiki summaries of FFX.)
- **Path of Exile passive tree.** One large tree is shared by every class. Each class starts at a different
  point. A point can only go to a node already connected to something you own. Points come from levelling. (Source:
  the official Path of Exile passive tree page, and Maxroll's beginner guide.)
- **Diablo 4 skill tree.** The tree has clusters. Investing a number of points into a cluster unlocks the next
  tier. Core skills come first, then an upgrade, then a second tier where you choose one of two. Some passives need
  one or two other passives first. Season 11 sped up the early unlocks. (Source: Maxroll's skill tree overview, and
  Icy Veins on Season 11.)

## Version A: a sphere grid per class

- Each class has a small grid of about 30 nodes, laid out as a path from its starting skill.
- A node is a stat bonus, a skill, or a choice. A choice node is a lock: taking one of its two sides closes the
  other, like Storm Brand or Arcane Brand.
- Points come from levels, one per level from 2. Moving a point means taking an adjacent node.
- **Example (Juggernaut):** Hardened Blows → Iron Grip → Shove → Juggernaut's Momentum → a choice at Rampage or
  Bulwark Stance.
- **Good for:** showing choices and paths visually. Players can plan a route.
- **Cost:** a layout tool and a grid per class, plus a player choice on every node.

## Version B: one shared family tree

- Every class in a family (martial, arcane, labour, faith, social) shares one web, as in Path of Exile. Each class
  starts at its own point on it.
- The family's core skills (the ones already marked `role: core`) are the spine of the web. Class-specific skills
  hang off it.
- Points come from levels. A node needs one connected node already owned.
- **Example (martial family):** the core spine is Fortitude → Stand Fast → Veteran's Grit. Juggernaut starts at
  Fortitude and branches into Rampage. Blademaster starts at Evasion and branches into Hardened Blows.
- **Good for:** a single tree to learn, and natural overlap between classes in a family.
- **Cost:** the shared tree has to be designed as one piece, and classes in the same family have to feel different.

## Version C: clusters with tiers (Diablo 4 style)

- Each class has about three clusters. Each cluster unlocks its next tier once a set number of points is spent in it.
- Order within a cluster: a core skill, then its upgrade, then a choice of two second-tier skills.
- Some skills need one or two others first.
- **Example (Juggernaut):** Cluster 1, Brawling: Hardened Blows (core) → Hardened Blows II (upgrade) → Iron Grip or
  Shove (the choice). Cluster 2, Defence: Shield Discipline → Stand Fast.
- **Good for:** clear progress, with no need to read the whole tree. The "choice of two" matches our choice groups.
- **Cost:** a cluster-points rule in the engine, and the current levels would need re-mapping to clusters.

## Comparison

| | A. Sphere grid | B. Shared family web | C. Clusters and tiers |
|---|---|---|---|
| Reads at a glance | Yes, with a visual | Only once you know the web | Yes, one cluster at a time |
| Shows choices | Best | Good | Good (the choice of two) |
| Fits the families | Less so | Best | Good |
| Engine work | Moderate (grid and paths) | Moderate (shared tree) | Moderate (cluster points) |
| Content work | Large (a grid per class) | Medium (a web per family) | Medium (three clusters per class) |

## Notes

- Version B fits the family design we already have most closely, because the families and core skills exist.
- Version C matches the choice groups best, and is the simplest to show in the UI (see `docs/UI_*` once it's written).
- A hybrid is possible: clusters within a class (C), with the core skills shared by the family (B).

## Sources

- Kotaku, "Final Fantasy X was less complex than it seemed": https://kotaku.com/final-fantasy-x-was-less-complex-than-it-seemed-5766535
- Game8, FFX sphere grid guide: https://game8.co/games/Final_Fantasy_X/archives/270662
- Path of Exile, official passive skill tree: https://pathofexile.com/passive-skill-tree
- Maxroll, Path of Exile passive tree for beginners: https://maxroll.gg/poe/getting-started/passive-skill-tree-for-beginners
- Maxroll, Diablo 4 skill tree overview: https://maxroll.gg/d4/getting-started/skill-trees
- Icy Veins, Diablo 4 Season 11 skill tree changes: https://icy-veins.com/d4/news/diablo-4-skill-tree-season-11-changes/
