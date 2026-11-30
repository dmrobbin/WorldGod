"""A repeated key in a content file is an error, not a silent loss: plain YAML keeps the last copy and drops the rest."""
from pathlib import Path

import pytest

from worldgod.content import FILES, parse_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"

DUPLICATE_ABILITY = (
    "\n  power_strike:\n"
    "    label: Again\n"
    "    kind: damage\n"
    "    type: slashing\n"
    "    stat: STR\n"
    "    scale: 1.0\n"
    "    target: one_enemy\n"
    "    mp: 1\n"
    "    effects: []\n"
)


def test_a_repeated_key_in_a_content_file_is_refused():
    texts = {name: (CONTENT_DIR / name).read_text(encoding="utf-8") for name in FILES}
    texts["abilities.yaml"] += DUPLICATE_ABILITY
    with pytest.raises(ValueError, match="duplicate key 'power_strike'"):
        parse_content(texts)
