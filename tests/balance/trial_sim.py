"""Win rates of the goddess's trial: per fight and the whole trial, solo, by class, kit and level. usage: python trial_sim.py [fights] [levels...] [--pace foe warden] [--goddess order|chaos]"""
import copy, random, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'tests' / 'balance')); sys.path.insert(0, str(ROOT / 'tests'))
from pathlib import Path
from types import SimpleNamespace
from worldgod import combat, trials
from worldgod.content import build_world, load_content
from g11_baseline import fighter
from g12_baseline import kit_for

args = sys.argv[1:]
n = int(args.pop(0)) if args and args[0].isdigit() else 30
pace = None; goddess = 'order'
if '--pace' in args:
    i = args.index('--pace'); pace = (float(args[i+1]), float(args[i+2])); del args[i:i+3]
if '--goddess' in args:
    i = args.index('--goddess'); goddess = args[i+1]; del args[i:i+2]
sets = {}
while '--set' in args:
    i = args.index('--set'); k, _, v = args[i+1].partition('='); sets[k] = v if not v.replace('.', '').isdigit() else float(v); del args[i:i+2]
tuning = None
if '--tuning' in args:
    i = args.index('--tuning'); tuning = args[i+1]; del args[i:i+2]
only_cls = only_kit = None
if '--class' in args:
    i = args.index('--class'); only_cls = args[i+1]; del args[i:i+2]
if '--kit' in args:
    i = args.index('--kit'); only_kit = args[i+1]; del args[i:i+2]
levels = [int(a) for a in args] or [10, 20, 30]
content = load_content(ROOT / 'content')
if pace:
    content.config['trials']['goddess'].update(foe_pace=pace[0], warden_pace=pace[1])
content.config['trials']['goddess'].update(sets)
if tuning:
    import json; content.config['trials']['goddess'].update(json.load(open(tuning)))
print(f"{ {k: v for k, v in content.config['trials']['goddess'].items() if k not in ('legs',)} }, goddess {goddess}, {n} trials per cell")
print("class    kit      level  warden stage        fight1  fight2  warden(rested)  whole trial")
for cls in ('fighter', 'arcanist'):
  if only_cls and cls != only_cls: continue
  for kit in ('shop', 'starter', 'end'):
    if (only_kit and kit != only_kit) or (not only_kit and kit == 'end'): continue
    if True:
        for level in levels:
            world = build_world(content, 'trial')
            person, _ = fighter(world, content, cls, level, kit=kit_for(content, cls, kit))
            person.controlled_by = ''
            class P: pass
            p = P(); p.level = level
            spec = trials.spec_for(world, content, p, trials.KIND, goddess)
            floor = trials.dungeon_of(world, content, spec, 't')
            rooms = [r for r in floor.rooms if r.kind in ('encounter', 'boss')]
            wins = [0, 0, 0]; reach = [0, 0, 0]; whole = 0
            for k in range(n):
                me = combat.combatant_of_person(world, person)
                me.key, me.side = 'p0', 'party'
                ok = True
                for j, room in enumerate(rooms):
                    if j == 2:   # her rest: full hit points and mana
                        me = combat.combatant_of_person(world, person); me.key, me.side = 'p0', 'party'
                    foe = combat.combatant_of_monster(room, 'f0', 'foe', content=content)
                    foe.side = 'foes'
                    reach[j] += 1
                    r = combat.fight(content, random.Random(f'trial{cls}{kit}{level}{k}{j}'), [me], [foe], can_flee=False)
                    if r.winner != 'party':
                        ok = False
                        break
                    wins[j] += 1
                whole += ok
            w = spec['rooms'][-1]
            print(f"{cls:<8} {kit:<8} {level:>3}   {w['line'][:5]}/{w['rating']} L{w['level']:<3} {wins[0]/max(1,reach[0]):7.0%} {wins[1]/max(1,reach[1]):7.0%} {wins[2]/max(1,reach[2]):10.0%}      {whole/n:8.0%}", flush=True)
