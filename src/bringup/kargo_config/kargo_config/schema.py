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

"""
A small schema language for profile and site files.

It checks shape and types only. `TBD` is accepted wherever `tbd=True` (the default): whether a
field may still be TBD depends on the mode and is decided in `modes.py`, not here. Keys the
schema does not know produce a WARNING (likely a typo), never a silent pass.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, KW_ONLY
import math
import re

from .report import Report
from .tree import format_path, is_tbd, PathParts

SourceOf = Callable[[PathParts], str | None]


@dataclass
class SchemaContext:
    report: Report
    source_of: SourceOf

    def error(self, path: PathParts, message: str) -> None:
        self.report.error(format_path(path), message, self.source_of(path))

    def warning(self, path: PathParts, message: str) -> None:
        self.report.warning(format_path(path), message, self.source_of(path))


def _type_name(value: object) -> str:
    return {
        bool: 'boolean',
        int: 'integer',
        float: 'number',
        str: 'string',
        list: 'list',
        dict: 'mapping',
    }.get(type(value), type(value).__name__)


@dataclass(frozen=True, kw_only=True)
class Node:
    """Base schema node. `tbd`: TBD accepted. `nullable`: explicit null accepted."""

    tbd: bool = True
    nullable: bool = False

    def check(self, value: object, path: PathParts, ctx: SchemaContext) -> None:
        if value is None:
            if not self.nullable:
                ctx.error(path, 'must not be null')
            return
        if is_tbd(value):
            if not self.tbd:
                ctx.error(path, 'TBD is not allowed here')
            return
        self._check(value, path, ctx)

    def _check(self, value: object, path: PathParts, ctx: SchemaContext) -> None:
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class Num(Node):
    """Number with optional bounds: ge (>=), gt (>), le (<=)."""

    integer: bool = False
    ge: float | None = None
    gt: float | None = None
    le: float | None = None
    choices: tuple[int | float, ...] | None = None

    def _check(self, value: object, path: PathParts, ctx: SchemaContext) -> None:
        expected = 'integer' if self.integer else 'number'
        if isinstance(value, bool) or not isinstance(value, int | float):
            ctx.error(path, f'expected {expected}, got {_type_name(value)} {value!r}')
            return
        if self.integer and not isinstance(value, int):
            ctx.error(path, f'expected integer, got {value!r}')
            return
        if not math.isfinite(value):
            ctx.error(path, f'must be finite, got {value!r}')
        elif self.choices is not None and value not in self.choices:
            ctx.error(path, f'must be one of {list(self.choices)}, got {value!r}')
        elif self.ge is not None and value < self.ge:
            ctx.error(path, f'must be >= {self.ge}, got {value!r}')
        elif self.gt is not None and value <= self.gt:
            ctx.error(path, f'must be > {self.gt}, got {value!r}')
        elif self.le is not None and value > self.le:
            ctx.error(path, f'must be <= {self.le}, got {value!r}')


@dataclass(frozen=True, kw_only=True)
class Str(Node):
    choices: tuple[str, ...] | None = None
    pattern: str | None = None  # full match

    def _check(self, value: object, path: PathParts, ctx: SchemaContext) -> None:
        if not isinstance(value, str):
            ctx.error(path, f'expected string, got {_type_name(value)} {value!r}')
        elif self.choices is not None and value not in self.choices:
            ctx.error(path, f'must be one of {list(self.choices)}, got {value!r}')
        elif self.pattern is not None and not re.fullmatch(self.pattern, value):
            ctx.error(path, f'{value!r} does not match pattern {self.pattern!r}')


@dataclass(frozen=True, kw_only=True)
class Bool(Node):
    def _check(self, value: object, path: PathParts, ctx: SchemaContext) -> None:
        if not isinstance(value, bool):
            ctx.error(path, f'expected true/false, got {_type_name(value)} {value!r}')


@dataclass(frozen=True, kw_only=True)
class Scalar(Node):
    """String or number (e.g. a hardware revision or serial written either way)."""

    def _check(self, value: object, path: PathParts, ctx: SchemaContext) -> None:
        if isinstance(value, bool) or not isinstance(value, str | int | float):
            ctx.error(path, f'expected string or number, got {_type_name(value)} {value!r}')


@dataclass(frozen=True)
class Seq(Node):
    item: Node
    _: KW_ONLY
    min_len: int = 0
    max_len: int | None = None

    def _check(self, value: object, path: PathParts, ctx: SchemaContext) -> None:
        if not isinstance(value, list):
            ctx.error(path, f'expected list, got {_type_name(value)} {value!r}')
            return
        if len(value) < self.min_len or (self.max_len is not None and len(value) > self.max_len):
            if self.min_len == self.max_len:
                wanted = f'exactly {self.min_len}'
            elif self.max_len is None:
                wanted = f'at least {self.min_len}'
            else:
                wanted = f'{self.min_len}..{self.max_len}'
            ctx.error(path, f'expected {wanted} items, got {len(value)}')
        for index, item in enumerate(value):
            self.item.check(item, (*path, index), ctx)


@dataclass(frozen=True)
class Map(Node):
    """
    Mapping with known `fields`.

    `values` validates keys that are not in `fields` (a dict-of-X such as watchdogs keyed by
    topic); without it unknown keys are warned about.
    """

    fields: Mapping[str, Node] = field(default_factory=dict)
    _: KW_ONLY
    required: tuple[str, ...] = ()
    values: Node | None = None
    key_pattern: str | None = None
    strict: bool = False  # unknown key is an ERROR (safety sections: a typo must not pass)

    def _check(self, value: object, path: PathParts, ctx: SchemaContext) -> None:
        if not isinstance(value, dict):
            ctx.error(path, f'expected mapping, got {_type_name(value)} {value!r}')
            return
        for key in self.required:
            if key not in value:
                ctx.error((*path, key), 'required key is missing')
        for key, item in value.items():
            child = (*path, key)
            if key in self.fields:
                self.fields[key].check(item, child, ctx)
            elif self.values is not None:
                if self.key_pattern is not None and not (
                    isinstance(key, str) and re.fullmatch(self.key_pattern, key)
                ):
                    ctx.error(child, f'key does not match pattern {self.key_pattern!r}')
                self.values.check(item, child, ctx)
            else:
                known = ', '.join(sorted(self.fields)) or 'none'
                if self.strict:
                    ctx.error(child, f'unknown key in a safety section. Known keys: {known}')
                else:
                    ctx.warning(child, f'unknown key, ignored (typo?). Known keys here: {known}')


def check(schema: Node, document: object, report: Report, source_of: SourceOf) -> None:
    """Validate `document` against `schema`, appending issues to `report`."""
    schema.check(document, (), SchemaContext(report, source_of))
