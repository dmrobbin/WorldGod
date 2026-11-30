# Personal inventories and storages: migration plan

Status: planned. Nothing in this document has been built yet.

## Decisions (from the user)

- Everything moves out of region stock: into personal inventories, and into storages.
- Food is both: each person carries the food they need for the next cycle, and draws more from the stores when short.
- Leaders accept every request for now. A request is refused only when the storage holds nothing of that item.
- Starting world: the existing region stock is divided among the starting people in each region, and the rest goes
  into the settlement stores.

## Model

- **Personal inventory** (`NPC.inventory`, already exists): what a person carries. Gear stays on the person as today.
- **Storage**: a new owned store with a list of items and an owner. Kinds:
  - settlement store (one per village, town and city, owned by the settlement; its governor or village leader uses it),
  - realm store (one per faction, owned by the leader; tax, tithe and tribute land here),
  - ground (the existing gear-on-the-ground idea, generalised: what a fallen person or a dead monster leaves).
- **Region stock** is removed. Land produces into the settlement store of the zone's settlement, or onto the ground of
  the region when no settlement holds it.

## Rules

- **Requests:** a person may ask the storage they stand in (their settlement's store) for an item. The leader gives it
  if the store holds enough. Leaders accept all requests for now.
- **Food:** a person eats from their own inventory first. Shortfall is requested from the settlement store. Shortfall
  there is the famine condition, as today.
- **Monster drops:** a fight's loot goes to the carrier inventories of the party that won it (as expedition loot does
  today, sold by the guild). A brood death outside a fight (starvation, age, culling) goes to the settlement store of
  the zone it fell in.
- **Enchanting and crafting:** inputs come from the crafter's inventory first, then from the settlement store. Essence is
  carried by the person who brings it.

## Phases

1. **Monster parts and essence.** Fight loot goes to carriers; the enchanting commission takes the client's essence.
   This is the problem the user raised first. The death path needs to record who landed the last blow.
2. **Crafting inputs** (ore, coal, lumber, cloth) move to crafter inventories, with the settlement store as fallback.
3. **Food and bulk goods** move to settlement stores, with personal rations. Eating, spoilage and famine are reworked.
4. **Realm store and requests:** leaders give items out on request; tax and tithe land in the realm store.
5. **Migration of the starting world:** region stock is divided among the starting people and the settlement stores at
   world creation.

Each phase needs the full bar rerun before the next starts, since phases 3 and 4 touch the food and coin loops the bar
depends on.

## Touch points (as of this plan)

About 30 references to `Region.stock` across `adventuring`, `economy`, `gear`, `money`, `report`, `rules`, `session`
and `succession`, plus `config.yaml` (`map`, `economy`), the recipes, and the tests that set or read stock.

## Open questions

- Settlements without a leader (a village with no governor): does its store still open to requests?
- Spoilage: keep it on personal rations and stores, or drop it for personal food?
