# UI direction: approved views

Status: approved for now as the direction to build from. Mockups use example data, not real game values.

## Play page: direction C, "Tactical Frame" (approved)

- Dense angular panels with cool blue lines. Amber is used only for the System, the goal line and "now".
- Mockup (read-only reference): `scratchpad/mockups/direction_c.html` in the session folder, not in the repo.
- Tokens and components live in `src/worldgod/player/player.css`. The page is `src/worldgod/player/index.html` with one script per screen.
- Checked in headless Edge against a live session at 375 and 1280 px; screenshots are in `reports/ui_g1/` (gitignored).

## Battle and menus: D1 (turn strip with stacked menus)

**Mockup:** https://claude.ai/artifact/WbUE1WUA4pWhdLdqdFw9zu

- **Turn strip across the top** shows who acts next. The active character is highlighted.
- **Stacked windows** open below the strip, one step at a time, with Back above each one.
- **Screens in the mockup:**
  - Battle: the strip, the enemy and party boxes, and the action window for the active character.
  - Class and skill menus: caste, then tier, then class, then the class's skills in learning order, then one skill's details.
  - Dungeon menu: the dungeons you know, forming a party, the rooms as the party moves through them, the fight-or-retreat choice, and the chest choice.

## Skill layout: the shared family tree

**Sketch:** https://claude.ai/artifact/UBCEuTYzPbxVavryNmYZQ3

- A **shared spine** of the family's core skills, in level order, that every class in the family learns.
- A **branch** per class, growing out of the spine from its own starting skills.
- The martial family is the sketch: Fortitude through Iron Constitution as the spine, with Juggernaut, Blademaster and Sentinel as branches.
- Written up in `docs/FAMILY_TREE_SAMPLES.md`, with the arcane and labour families as contrasts.

## What this direction doesn't cover yet

- Battle and dungeon menus need hooks for each choice. The list is in `docs/PLAYER_HOOKS.md`.
- The Expedition 33-style turn timeline and the stacked menus sit together in D1. Combining more layouts was considered and set aside.
- Nothing is built. These are for judging the layout and feel.
