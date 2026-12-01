"""Start the combat tester in the browser: python play.py, then open http://127.0.0.1:8765"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from worldgod.play_server import main  # noqa: E402

if __name__ == "__main__":
    main()
