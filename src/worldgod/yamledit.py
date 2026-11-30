"""Change one value in a YAML file without losing its comments or layout.

Works on block-style mappings (nested by indentation), which is how the content files are written.
A plain YAML dump would throw away the comments that explain each number, so we edit the line instead.
"""
from __future__ import annotations

import re

KEY_LINE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*):(\s*)(.*?)(\s+#.*)?$")


def format_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return value if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_ -]*", value) else f'"{value}"'
    if isinstance(value, dict):
        if not value:
            return "{}"
        return "{" + ", ".join(f"{format_value(k)}: {format_value(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(format_value(v) for v in value) + "]"
    raise TypeError(f"cannot write {value!r} into YAML")


def set_value(text: str, path: list[str], value) -> str:
    """Set a scalar, or a flat mapping like {ore: 1}, at path.

    Replaces the value if the key exists. If the key is missing but its parent block exists,
    the key is added as the first line of that block.
    """
    try:
        return _replace(text, path, value)
    except KeyError:
        pass
    lines = text.splitlines(keepends=True)
    stack: list[tuple[int, str]] = []
    for i, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        match = KEY_LINE.match(line)
        if not match:
            continue
        indent, key, rest = len(match.group(1)), match.group(2), match.group(4)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        current = [k for _, k in stack] + [key]
        if rest == "" or rest.startswith("#"):
            if current == path[:-1]:
                child_indent = " " * (indent + 2)
                lines.insert(i + 1, f"{child_indent}{path[-1]}: {format_value(value)}\n")
                return "".join(lines)
            stack.append((indent, key))
    raise KeyError(".".join(path))


def _replace(text: str, path: list[str], value) -> str:
    lines = text.splitlines(keepends=True)
    stack: list[tuple[int, str]] = []
    for i, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        match = KEY_LINE.match(line)
        if not match:
            continue
        indent, key, spacing, rest, comment = (
            len(match.group(1)), match.group(2), match.group(3), match.group(4), match.group(5) or ""
        )
        while stack and stack[-1][0] >= indent:
            stack.pop()
        current = [k for _, k in stack] + [key]
        has_value = rest != "" and not rest.startswith("#")
        if has_value and current == path:
            ending = raw[len(line):]
            lines[i] = f"{match.group(1)}{key}:{spacing or ' '}{format_value(value)}{comment}{ending}"
            return "".join(lines)
        if not has_value:
            stack.append((indent, key))
    raise KeyError(".".join(path))


def set_scalar(text: str, path: list[str], value) -> str:
    """Return text with the scalar at path replaced by value. Raises KeyError if path is missing."""
    lines = text.splitlines(keepends=True)
    stack: list[tuple[int, str]] = []  # (indent, key) of enclosing block mappings
    for i, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        match = KEY_LINE.match(line)
        if not match:
            continue
        indent, key, spacing, rest, comment = (
            len(match.group(1)), match.group(2), match.group(3), match.group(4), match.group(5) or ""
        )
        while stack and stack[-1][0] >= indent:
            stack.pop()
        current = [k for _, k in stack] + [key]
        has_value = rest != "" and not rest.startswith("#")
        if has_value and current == path:
            ending = raw[len(line):]
            new_spacing = spacing or " "
            lines[i] = f"{match.group(1)}{key}:{new_spacing}{format_value(value)}{comment}{ending}"
            return "".join(lines)
        if not has_value:
            stack.append((indent, key))
    raise KeyError(".".join(path))
