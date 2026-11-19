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

"""Validation issues, the report that collects them, and the error raised on rejection."""

from __future__ import annotations

from dataclasses import dataclass, field
import enum


class Severity(enum.IntEnum):
    """How bad an issue is. Only ERROR rejects a configuration."""

    INFO = 0
    WARNING = 1
    ERROR = 2


@dataclass(frozen=True)
class Issue:
    """One finding, always tied to a field path such as `drive.boards[0].port`."""

    severity: Severity
    path: str
    message: str
    source: str | None = None  # file the value came from (profile chain or site), if known

    def render(self) -> str:
        where = f' [{self.source}]' if self.source else ''
        return f'{self.severity.name:<7} {self.path}: {self.message}{where}'


@dataclass
class Report:
    """Ordered collection of issues produced by one validation run."""

    issues: list[Issue] = field(default_factory=list)

    def add(self, severity: Severity, path: str, message: str, source: str | None = None) -> None:
        issue = Issue(severity, path, message, source)
        if issue not in self.issues:  # the same rule can be reached from two subsystems
            self.issues.append(issue)

    def error(self, path: str, message: str, source: str | None = None) -> None:
        self.add(Severity.ERROR, path, message, source)

    def warning(self, path: str, message: str, source: str | None = None) -> None:
        self.add(Severity.WARNING, path, message, source)

    def info(self, path: str, message: str, source: str | None = None) -> None:
        self.add(Severity.INFO, path, message, source)

    def extend(self, other: Report) -> None:
        for issue in other.issues:
            self.add(issue.severity, issue.path, issue.message, issue.source)

    def has_error(self, path: str) -> bool:
        return any(i.severity is Severity.ERROR and i.path == path for i in self.issues)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity is Severity.ERROR]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity is Severity.WARNING]

    @property
    def ok(self) -> bool:
        return not self.errors

    def render(self, min_severity: Severity = Severity.INFO) -> str:
        ordered = sorted(
            (i for i in self.issues if i.severity >= min_severity),
            key=lambda i: -int(i.severity),
        )
        return '\n'.join(i.render() for i in ordered)


class ConfigError(Exception):
    """Raised when a configuration cannot be loaded or is rejected (F-17)."""

    def __init__(self, message: str, report: Report | None = None) -> None:
        self.report = report if report is not None else Report()
        details = self.report.render(Severity.ERROR)
        super().__init__(f'{message}\n{details}' if details else message)
