# Skill tree decision

Status: decided (Daryl approved the direction). The three open questions are provisional, since Daryl hasn't answered
them. No content changes are made by this note.

## Decision

**Version B, the shared family tree, with Version C's clusters used as grouping inside it.**

- Each family (martial, arcane, labour, faith, social) shares one tree. Its core skills form the spine that every class
  in the family learns. Each class grows its own branch from a starting skill.
- Within a family's tree, skills are grouped into clusters, in the way Version C groups them, so progress is visible in
  chunks.
- A point can only go to a node connected to one the person already has (Version B's rule).

See `docs/SKILL_TREE_OPTIONS.md` for the trade-offs of each version, and `docs/FAMILY_TREE_SAMPLES.md` for the samples.

## Provisional defaults for the open questions

| Question | Provisional default | Why |
|---|---|---|
| Spine length: should families have the same number of shared skills? | Keep the current lengths. Martial, arcane and social have seven, labour and faith have four. | Changing them is a content change, and nothing has been approved for that yet. |
| Starting pairs: should every class start with exactly one skill? | Keep the current starts for now. Don't force one skill. | The same content question. A rule can be set once the trees are being built. |
| Cross-family reach: can a class reach into another family's spine? | No. Each class stays within its own family. | This keeps families distinct, and matches the current content. |

## What changes when the defaults are confirmed or changed

- **Confirmed:** the trees can be built from the current content, with no content changes.
- **Changed:** the content for the affected families would need updating (spine length or starting skills), and the
  affected classes would be re-checked.

Daryl's answers to the three questions will replace these defaults. Until then, the defaults hold.
