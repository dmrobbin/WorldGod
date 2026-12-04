# WorldGod: commands

Every command for running WorldGod, testing it, and looking at it. The simplest way to run anything is `run.cmd`, in
the project folder. It runs on the project's PyPy 3.12 interpreter.

The project runs on **PyPy 3.12 only**. Running the scripts with any other Python (for example the default `python`,
which is CPython 3.13) stops with a message saying so. That's deliberate: CPython and PyPy give slightly different
numbers, so a world made on one can't be checked on the other.

## Setup (once per machine)

- **PyPy 3.12** lives in `C:\Users\Daryl\pypy312`. Its folder is on the user PATH, so `pypy3.12` works in a new
  terminal.
- **The project environment** is `C:\Users\Daryl\venvs\worldgod-pypy312`. It has PyYAML and pytest.
- If the environment is missing, `run.cmd` says so. To rebuild it: create a venv with `pypy3.12 -m venv <folder>`,
  copy the `yaml` package into its `Lib\site-packages` (the pure-Python PyYAML; installing it with pip fails on PyPy
  on this machine), and install pytest.

## run.cmd: the one command

```
run.cmd <feature> [arguments]
```

| Feature | What it does | Example |
|---|---|---|
| `sim` | Simulate an age and write the HTML report and the chronicle | `run.cmd sim --cycles 100 --seed demo` |
| `dungeon` | The dungeon sandbox: layouts, strength, treasure, and party runs | `run.cmd dungeon --theme undead --spend 30 --count 2` |
| `codex` | The class and skill reference, as clickable pages | `run.cmd codex` |
| `designer` | The class, skill and ability designer (exports YAML) | `run.cmd designer` |
| `studio` | The studio in the browser: tweak values, run, advance a live session | `run.cmd studio` |
| `play` | The combat tester in the browser | `run.cmd play` |
| `test` | The everyday test suite (about 26 minutes) | `run.cmd test` |
| `testall` | Every test, including the long runs (much longer) | `run.cmd testall` |

Running `run.cmd` with no feature prints this list.

## Simulation (`sim`)

Writes `reports/<seed>.html` and `reports/<seed>-chronicle.md`, and opens the report unless `--no-open` is given.

| Flag | Meaning | Default |
|---|---|---|
| `--cycles N` | How many cycles to run | 100 |
| `--seed S` | The same seed and content always give the same age | `demo` |
| `--scenario NAME` | The scripted scenario to run | `blacksmith` |
| `--content PATH` | The content folder to load | `content` |
| `--report PATH` | Where to write the HTML report | `reports/<seed>.html` |
| `--no-open` | Write the report without opening it | |

Examples:

```
run.cmd sim --cycles 100 --seed demo
run.cmd sim --cycles 30 --seed alpha --no-open
```

## Dungeon sandbox (`dungeon`)

Makes dungeons on their own, without a world, and runs parties through them.

Look at dungeon layouts, strength and treasure:

```
run.cmd dungeon --theme undead --spend 30 --count 2
```

Send a party through dungeons many times, for outcome and clear rates:

```
run.cmd dungeon --party 4 --level 6 --runs 50 --potions 1 --camp
```

One party retries a dungeon until it clears or dies (the retreat-and-retry loop):

```
run.cmd dungeon --theme undead --campaign 12 --party 4 --level 3 --rank E
```

## Reference pages

- **Codex:** `run.cmd codex` builds the class and skill reference and opens `reports\codex\index.html`.
- **Designer:** `run.cmd designer` builds the drafting page and opens `reports\designer\index.html`. Its export is YAML
  that you then copy into the content folder.

## Browser tools

- **Studio:** `run.cmd studio`, then open `http://127.0.0.1:8765`.
- **Combat tester:** `run.cmd play`, then open `http://127.0.0.1:8765`.

Both use port 8765, so run one at a time. Stop a server with Ctrl+C in its terminal.

## Tests

| Command | What it runs | Time |
|---|---|---|
| `run.cmd test` | Everything except the long runs | about 26 minutes |
| `run.cmd testall` | Everything, including the long runs | much longer |
| `run.cmd test tests\test_chronicle.py` | One file | a few minutes at most |
| `run.cmd test -k archmage` | Tests whose name matches | seconds |

The long runs are skipped unless `RUN_SLOW=1` is set. Names containing `full_age`, `masterwork` or `long_run` are long
runs. `run.cmd testall` sets that for you.

**Test cache.** Some tests reuse an aged world from `.testcache\`, a git-ignored folder. The folder is named by a hash of
the source and content files, so any code or content change starts a fresh cache. Deleting `.testcache\` is always
safe.

## Without run.cmd

These are the same commands written out. Use them if `run.cmd` ever breaks.

```
C:\Users\Daryl\venvs\worldgod-pypy312\Scripts\python.exe simulate.py --cycles 100 --seed demo
C:\Users\Daryl\venvs\worldgod-pypy312\Scripts\python.exe -m pytest -q
```

Or, once the PATH change is active in a new terminal: `pypy3.12 simulate.py --cycles 100 --seed demo`. That works only
if the venv's Python is the one on PATH; use the full path above if in doubt.

## Common problems

- **"WorldGod must run on PyPy 3.12"**: you ran a script with CPython (`python`). Use `run.cmd` instead.
- **"The PyPy 3.12 environment is missing"**: see Setup above.
- **Port 8765 is in use**: another studio or combat tester is still running. Stop it first.
- **A test fails with `KeyError` for a config key**: the config changed while a run was going. Run the test again on its
  own.

## Studio controls: beats, the clock, and fast-forward

- **Beats.** The world ticks in beats of 5 seconds. A minute is 12 beats, a day is 240 beats (about 20 minutes of
  real time), a strategic hour is 720 beats. The studio and the player page show time in these units.
- **The clock label.** The studio's clock shows the day and the beat within it, for example `day 3, beat 118`.
- **Fast-forward.** Runs a span of time without keeping each beat's record, so the page gets the final state. It takes
  an amount and a unit: `beat`, `minute`, `day`, `hour` or `year`. A year is 365 days. Each unit is read from the
  config (`time.clocks`), so changing the clocks changes the units too.
- The scripted playtest (`tests/playtest/scripted_playtest.py`) runs a fixed script for a fixed number of cycles and
  prints a digest. See `docs/PLAYABLE_PLAN.md` for the recorded digest.
