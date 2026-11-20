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

"""State shared by the rule functions of one validation run."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .report import Report
from .tree import format_path, get, MISSING, parse_path, PathParts, tbd_paths


def _parts(path: str | PathParts) -> PathParts:
    return parse_path(path) if isinstance(path, str) else path


def is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


@dataclass
class Context:
    """A document under validation plus where its issues go."""

    data: dict[str, Any]
    mode: str
    subsystems: tuple[str, ...]
    report: Report
    source_of: Callable[[PathParts], str | None]
    policy: dict[str, Any]

    def get(self, path: str | PathParts) -> Any:  # noqa: ANN401 (YAML value)
        return get(self.data, _parts(path))

    def is_true(self, path: str | PathParts) -> bool:
        return self.get(path) is True

    def known(self, path: str | PathParts) -> bool:
        """Return True when the value exists and contains no TBD anywhere below it."""
        value = self.get(path)
        return value is not MISSING and value is not None and not tbd_paths(value)

    def error(self, path: str | PathParts, message: str, *, pending: bool = False) -> None:
        parts = _parts(path)
        self.report.error(format_path(parts), message, self.source_of(parts), pending=pending)

    def _missing(self, parts: PathParts, message: str, *, pending: bool = False) -> None:
        # Several subsystems can need the same field; report it once, with the first reason.
        if not self.report.has_error(format_path(parts)):
            self.error(parts, message, pending=pending)

    def warning(self, path: str | PathParts, message: str) -> None:
        parts = _parts(path)
        self.report.warning(format_path(parts), message, self.source_of(parts))

    def require(self, path: str | PathParts, reason: str) -> bool:
        """
        Require a value that exists, is not null and has no TBD anywhere below it.

        Each TBD leaf is reported with its own path, so `mount.xyz[0]` points at the exact
        number to measure. Returns True when the requirement holds.
        """
        parts = _parts(path)
        value = get(self.data, parts)
        needed = f"mode '{self.mode}' needs it ({reason})"
        if value is MISSING:
            self._missing(parts, f'is missing; {needed}')
            return False
        if value is None:
            self._missing(parts, f'is null; {needed}')
            return False
        missing = tbd_paths(value, parts)
        for leaf in missing:
            self._missing(leaf, f'is TBD; {needed}', pending=True)
        return not missing
