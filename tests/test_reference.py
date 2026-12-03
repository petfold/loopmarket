"""The reference manual's signatures are the code's.

`docs/REFERENCE.md` gives each public class and function a heading with
its signature. The 2026-11 review found ten of them a refactoring behind
(`reads=` was in none; REF-2): a heading is prose until something reads
it against the code. This reads every `### \\`name(parameters)\\`` heading
and compares the parameter names, in order, with the object's own."""

import importlib
import inspect
import pkgutil
import re
from pathlib import Path

import loopmarket

REFERENCE = Path(__file__).resolve().parent.parent / "docs" / "REFERENCE.md"


def _objects() -> dict:
    """name -> the classes and functions loopmarket defines under it."""
    found: dict = {}
    for info in pkgutil.walk_packages(loopmarket.__path__, "loopmarket."):
        if info.name.endswith("__main__"):      # runs the command line when imported
            continue
        module = importlib.import_module(info.name)
        for name, obj in vars(module).items():
            if (inspect.isfunction(obj) or inspect.isclass(obj)) \
                    and getattr(obj, "__module__", "").startswith("loopmarket") \
                    and all(obj is not seen for seen in found.get(name, ())):
                found.setdefault(name, []).append(obj)
    return found


def _split(text: str) -> list[str]:
    """`text` at its top-level commas."""
    parts, depth, piece = [], 0, ""
    for ch in text:
        depth += (ch in "([{") - (ch in ")]}")
        if ch == "," and depth == 0:
            parts.append(piece.strip())
            piece = ""
        else:
            piece += ch
    return parts + ([piece.strip()] if piece.strip() else [])


def _printed(arguments: str) -> list[str]:
    """The parameter names a heading prints: no annotation, no default,
    no bare `*`."""
    names = []
    for part in _split(arguments):
        if part == "*":
            continue
        names.append(re.split(r"[:=]", part, maxsplit=1)[0].strip().lstrip("*"))
    return names


def _headings():
    """(line number, name, printed arguments) of every signature in a
    `###` heading; a heading may hold several (`q(x)` / `rat(x)`)."""
    for number, line in enumerate(REFERENCE.read_text(encoding="utf-8").splitlines(), 1):
        if not line.startswith("### `"):
            continue
        for spelled in re.findall(r"`([^`]+)`", line):
            call = re.match(r"([A-Za-z_][\w.]*)\(", spelled)
            if call is None:
                continue
            depth, start = 0, call.end()
            for at in range(start - 1, len(spelled)):       # to the parenthesis that closes the call
                depth += (spelled[at] in "([{") - (spelled[at] in ")]}")
                if depth == 0:
                    break
            if spelled[start:at] != "...":
                yield number, call.group(1), spelled[start:at]


def test_every_signature_heading_has_the_codes_parameters():
    objects = _objects()
    wrong, checked = [], 0
    for number, name, arguments in _headings():
        candidates = objects.get(name.rsplit(".", 1)[-1], [])
        assert candidates, f"REFERENCE.md:{number}: nothing in loopmarket is named {name}"
        if all(inspect.isclass(c) and issubclass(c, BaseException) for c in candidates):
            continue                            # `PartialLoopError(RuntimeError)` prints its base
        printed = _printed(arguments)
        actual = [list(inspect.signature(c).parameters) for c in candidates]
        checked += 1
        if printed not in actual:
            wrong.append(f"REFERENCE.md:{number}: {name}({', '.join(printed)}) is "
                         + " or ".join(f"({', '.join(a)})" for a in actual) + " in the code")
    assert not wrong, "\n".join(wrong)
    assert checked >= 40                        # the headings were found at all


def test_every_command_and_setting_is_in_the_reference():
    """§17 is the command line's reference: a command the parser takes, or
    a setting `set` takes, that it does not name is one nobody can look
    up."""
    import argparse

    from loopmarket import cli
    from loopmarket.cli import shell

    text = REFERENCE.read_text(encoding="utf-8")
    section = text[text.index("## 17. "):]
    commands = next(action for action in shell.build_parser()._actions
                    if isinstance(action, argparse._SubParsersAction)).choices
    unnamed = [name for name in sorted(commands) if not re.search(rf"`{re.escape(name)}[ `\[]", section)]
    assert not unnamed, f"commands §17 does not name: {unnamed}"
    unlisted = [key for key in sorted(cli._SETTINGS) if f"`{key}`" not in section]
    assert not unlisted, f"settings §17 does not list: {unlisted}"
