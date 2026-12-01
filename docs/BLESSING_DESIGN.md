# Blessings: what a blessing does

Status: decided with Daryl. Content values are in config.yaml (`goddesses.tiers`). The engine change is with Yanagi.

## Decisions

1. **Blessings affect faction power and individual stats.** A blessed character should have a clear advantage in nearly every area, compared with a character who isn't blessed.
2. **Equal split across stats.** A blessing raises all six stats (STR, DEX, CON, INT, WIS, CHA) by the same amount, so it's a general buff. It combines with the extra experience a blessed character gets (`blessing_bonus`) to make blessings worth having for any class.
3. **Level scaling.** The stat bonus is `stat_per_level × the champion's level`, per stat. A stronger blessed character gets a stronger bonus.
4. **One blessing per person.** This is kept as it is. A person can't hold a second blessing from any goddess.
5. **No power cap.** The cap is removed. Growth is bounded by decay toward the target below, and by the one-blessing rule.

## Values (config.yaml `goddesses.tiers`)

| Tier | Cost | Power boost | Stat per level (each stat) | At level 50 (each stat) | At level 100 (each stat) |
|---|---|---|---|---|---|
| minor | 15 | 6 | 0.1 | +5 | +10 |
| herald | 30 | 15 | 0.2 | +10 | +20 |
| avatar | 60 | 30 | 0.4 | +20 | +40 |

The power boost is unchanged. It's what the blessing adds to a person's power, and it feeds faction power.

## Faction power

- The power a person drifts back to is their base power plus the total boost of their blessing. Before, the boost faded back to base, and the cap was raised by it.
- So a blessed person keeps their boost while the blessing lasts, which is until they die, reclass away, or are removed.
- Faction power follows from the persons' power, so blessings now count toward faction power for as long as they last.

## Engine work (for Yanagi)

1. **Stat bonus.** While a person has a blessing, each of their six stats (in the effective-stat read used by combat and by character creation) gets `stat_per_level × level`. It stops when the blessing does (death, reclass, removal).
2. **Drift target.** In `balance.py`, the target is `base_power + blessing boost`, not `base_power`. The boost stays while the blessing does.
3. **Remove the cap.** Drop the `power_cap` clamp in `balance.py` and its key from `config.yaml` once nothing else reads it.
4. **Keep the one-blessing rule.** It already holds in `_pick_champion`. Nothing needs to change there.

## Open points

- A blessing grants the stat bonus at the level of the champion when the bonus is read. So if the champion levels up, the bonus grows with them. That is the intent.
- Combined with the faith experience bonus (`faith_bonus` plus `blessing_bonus`), the blessed character gains experience faster as well.
