# Copyright 2026 Mehmet Efe Öten
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Helpers for walking the nested dict/list tree parsed from YAML, and the TBD marker."""

from __future__ import annotations

from collections.abc import Iterator
import re
from typing import Any, Final

TBD: Final = 'TBD'

# A path is a tuple of mapping keys (str) and list indices (int).
PathParts = tuple[str | int, ...]


class _Missing:
    def __repr__(self) -> str:
        return 'MISSING'


MISSING: Final = _Missing()

_IDENTIFIER = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def is_tbd(value: object) -> bool:
    """Return True for the TBD marker ("value not known yet"), in any letter case."""
    return isinstance(value, str) and value.strip().upper() == TBD


def parse_path(dotted: str) -> PathParts:
    """Turn `a.b.c` into ('a', 'b', 'c'). Keys containing dots are not supported here."""
    return tuple(dotted.split('.'))


def format_path(parts: PathParts) -> str:
    """Render a path for humans: `drive.boards[0].port`, `safety.watchdogs["/a/b"].timeout_s`."""
    out = ''
    for part in parts:
        if isinstance(part, int):
            out += f'[{part}]'
        elif _IDENTIFIER.match(part):
            out += f'.{part}' if out else part
        else:
            out += f'["{part}"]'
    return out or '<root>'


def get(tree: object, path: PathParts | str, default: object = MISSING) -> Any:  # noqa: ANN401
    """Return the value at path, or `default` when any segment is absent."""
    parts = parse_path(path) if isinstance(path, str) else path
    node = tree
    for part in parts:
        if isinstance(part, int):
            if not isinstance(node, list) or not -len(node) <= part < len(node):
                return default
            node = node[part]
        else:
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
    return node


def has(tree: object, path: PathParts | str) -> bool:
    return get(tree, path) is not MISSING


def iter_leaves(tree: object, prefix: PathParts = ()) -> Iterator[tuple[PathParts, Any]]:
    """Yield (path, value) for every scalar leaf; empty containers are not leaves."""
    if isinstance(tree, dict):
        for key, value in tree.items():
            yield from iter_leaves(value, (*prefix, key))
    elif isinstance(tree, list):
        for index, value in enumerate(tree):
            yield from iter_leaves(value, (*prefix, index))
    else:
        yield prefix, tree


def tbd_paths(tree: object, prefix: PathParts = ()) -> list[PathParts]:
    """Return the path of every TBD leaf below `tree`."""
    return [path for path, value in iter_leaves(tree, prefix) if is_tbd(value)]
