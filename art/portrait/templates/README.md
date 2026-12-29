# Portrait guide templates (128 × 128 px)

These are guides only. Draw your art on a separate transparent 128 × 128 layer and keep the guide files as reference underlays. Each guide has a light grey background, a faint 8 px grid, and black tick marks on all four edges (short every 8 px, long every 16 px).

Coordinates are pixels from the top-left corner (x right, y down). A box written as x0–x1, y0–y1 includes both ends.

## Files

| File | Use it for |
|---|---|
| `base_guide.png` | Overall layout: head, neck, shoulders, eye and mouth lines |
| `torso_guide.png` | Chest pieces (tunic, leather, chain, banded mail) |
| `head_guide.png` | Head pieces (hood, cap, coif, great helm) |
| `hair_guide.png` | Hair back layer and front fringe |
| `face_guide.png` | Eyes, nose, mouth |
| `all_zones_guide.png` | All zones together, 128 px |
| `all_zones_guide_4x.png` | All zones together, 512 px, for easier viewing |

## Markers

| Colour | Marks | Box or line (px) |
|---|---|---|
| Magenta outline | Safe margin. Keep faces and key shapes inside it. | 4–123, 4–123 |
| Dashed grey | Centre line | x = 64, full height |
| Dashed grey | Eye line | y = 46, x 40–88 |
| Grey | Mouth line | y = 64, x 58–70 |
| Teal outline | Head (reference circle) | centre 64, 44; radius 24 × 30 (spans x 40–88, y 14–74) |
| Teal outline | Neck | x 52–75, y 72–87 |
| Teal line | Shoulder line | y = 88, x 14–113 |
| Orange filled | Torso zone. Bleeds off the bottom edge, which is fine. | x 14–113, y 88–127 |
| Amber fill | Head-piece zone (hood, cap, coif, helm) | x 36–91, y 8–59 |
| Amber dashed | Cap brim line | y = 24, x 36–91 |
| Teal small boxes | Ears | x 38–41 and 86–89, y 42–52 |
| Purple dashed | Hair back zone | x 30–97, y 8–69 |
| Purple solid | Hair front fringe | x 36–91, y 8–39 |
| Green boxes | Eyes (7 × 5 px each) | x 49–55 and 73–79, y 44–48 |
| Green line | Nose | x = 64, y 52–58 |
| Green line | Mouth | y = 64, x 58–70 |

## Sizes at a glance

- Whole character: 128 × 128
- Head ellipse: 48 × 60 px
- Eyes: 7 × 5 px each, 24 px apart (centres at x 52 and x 76)
- Mouth: 13 px wide
- Neck: 24 × 16 px
- Shoulders: 100 px wide
- Hair back zone: 68 × 62 px
- Head-piece zone: 56 × 52 px

## Notes

- The head-piece zone sits over the top of the head. Hoods and helms should cover that box, not extend past it.
- Gear is drawn in greyscale and tinted in code later, so shade with light and dark values, not colour.
- Art sits on top of these guides. Remove the guide layer before you export final sprites.
