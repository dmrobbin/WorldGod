# Monster art

One picture per monster stage, 64 × 64 px PNG with a transparent background.

## Where a picture goes

`art/monsters/<line id>/<stage id>.png`, for example `evil_chicken/cockatrice.png`.

- Both ids come from `content/monsters.yaml`: the line's key, then the stage's `id`.
- Don't use the name players see. Names can change (Chick became Mean chick) while ids stay the same.
- A stage that reaches another line goes in the folder of the line it belongs to. The Chimera is in `manticore/`.

## Where the game shows it

| Screen | Size |
|---|---|
| Fight cards, both sides | 64 px |
| Fight opening | 64 px |
| Pack window | 64 px |
| Evolution choices in Species | 64 px |
| Species window header | 128 px |
| Create a monster card | 128 px |

In a crowded fight (more than six on a side) the fight cards shrink to 32 px.

A stage with no picture looks as it always has, so art can be added a line at a time.

## Checks

`tests/test_monster_art.py` fails in either case:

- a file is named for a line or stage that doesn't exist
- a file isn't a 64 × 64 PNG

Rename the file whenever a stage id changes.

## From a Pixaki export

Each `.pixaki.zip` holds the finished image at `<name>.pixaki/images/preview.png`. Copy out only that file, under the stage id, and leave the layers, references and cache behind.
