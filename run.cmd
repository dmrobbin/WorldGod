@echo off
rem One command for every feature of WorldGod, run on the project's PyPy 3.12 interpreter.
rem Usage: run.cmd <feature> [arguments]
rem   run.cmd sim --cycles 100 --seed demo   simulate an age and write the report
rem   run.cmd dungeon --theme undead --spend 30 --count 2   the dungeon sandbox
rem   run.cmd codex                          the class and skill reference pages
rem   run.cmd designer                       the class, skill and ability designer
rem   run.cmd studio                         the studio, in the browser (127.0.0.1:8765)
rem   run.cmd play                           the combat tester, in the browser
rem   run.cmd test                           the everyday test suite (about 26 minutes)
rem   run.cmd testall                        every test, including the long runs (much longer)

setlocal
set "PY=%USERPROFILE%\venvs\worldgod-pypy312\Scripts\python.exe"
if not exist "%PY%" (
    echo The PyPy 3.12 environment is missing at %PY%.
    echo See docs/PROJECT_REFERENCE.md for how to set it up.
    exit /b 1
)
cd /d "%~dp0"

set "FEATURE=%~1"
if "%FEATURE%"=="" goto help
shift
set "ARGS="
:collect
if "%~1"=="" goto dispatch
set "ARGS=%ARGS% %1"
shift
goto collect

:dispatch
if /i "%FEATURE%"=="sim" goto sim
if /i "%FEATURE%"=="dungeon" goto dungeon
if /i "%FEATURE%"=="codex" goto codex
if /i "%FEATURE%"=="designer" goto designer
if /i "%FEATURE%"=="studio" goto studio
if /i "%FEATURE%"=="play" goto play
if /i "%FEATURE%"=="export" goto export
if /i "%FEATURE%"=="test" goto test
if /i "%FEATURE%"=="testall" goto testall
echo Unknown feature: %FEATURE%
goto help

:sim
"%PY%" simulate.py %ARGS%
goto end
:dungeon
"%PY%" simulate.py dungeon %ARGS%
goto end
:codex
"%PY%" simulate.py codex %ARGS%
goto end
:designer
"%PY%" simulate.py designer %ARGS%
goto end
:studio
"%PY%" studio.py %ARGS%
goto end
:play
"%PY%" play.py %ARGS%
goto end
:export
"%PY%" -c "import sys; sys.path.insert(0, 'src'); from worldgod.designer_export import main; main()"
goto end
:test
"%PY%" -m pytest -q %ARGS%
goto end
:testall
set "RUN_SLOW=1"
"%PY%" -m pytest -q %ARGS%
goto end

:help
echo WorldGod features. Run: run.cmd ^<feature^> [arguments]
echo   sim        simulate an age and write the report (sim --cycles 100 --seed demo)
echo   dungeon    the dungeon sandbox
echo   codex      the class and skill reference pages
echo   designer   the class, skill and ability designer
echo   studio     the studio, in the browser
echo   export     write the editor's data (skills.json) from the current content
echo   play       the combat tester, in the browser
echo   test       the everyday test suite
echo   testall    every test, including the long runs
exit /b 1

:end
endlocal
