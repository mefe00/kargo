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
Read profile, site and policy YAML files and resolve profile `extends` chains.

Merge rules (profiles/README.md): mappings merge key by key, lists are replaced as a whole,
and `null` removes the key (so in a profile `null` always means "absent").
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

import yaml

from .report import ConfigError
from .tree import has, PathParts

PACKAGE_NAME = 'kargo_config'
_ID = re.compile(r'^[a-z0-9][a-z0-9_]*$')


def default_config_dir() -> Path:
    """Return the installed share directory that holds profiles/, sites/ and params/."""
    from ament_index_python.packages import get_package_share_directory

    return Path(get_package_share_directory(PACKAGE_NAME))


def resolve_config_dir(config_dir: Path | str | None) -> Path:
    return Path(config_dir) if config_dir is not None else default_config_dir()


# --------------------------------------------------------------------------------------- YAML


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate keys instead of silently keeping the last one."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in mapping
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(
                None, None, f'unhashable key {key!r}', key_node.start_mark
            ) from exc
        if duplicate:
            raise yaml.constructor.ConstructorError(
                None, None, f'duplicate key {key!r}', key_node.start_mark
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def read_yaml(path: Path) -> dict[str, Any]:
    """Parse a YAML file whose top level must be a mapping."""
    try:
        with path.open(encoding='utf-8') as stream:
            data = yaml.load(stream, Loader=_UniqueKeyLoader)  # noqa: S506 (SafeLoader subclass)
    except OSError as exc:
        raise ConfigError(f'cannot read {path}: {exc.strerror}') from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f'invalid YAML in {path}: {exc}') from exc
    if not isinstance(data, dict):
        raise ConfigError(f'{path}: top level must be a mapping, got {type(data).__name__}')
    return data


# ------------------------------------------------------------------------------------- merge


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """
    Return `base` overridden by `override` without modifying either.

    Mappings merge recursively, every other value (lists included) replaces the inherited one,
    and a `null` value removes the key.
    """
    result = copy.deepcopy(base)
    for key, value in override.items():
        if value is None:
            result.pop(key, None)
        elif isinstance(value, dict):
            inherited = result.get(key)
            result[key] = deep_merge(inherited if isinstance(inherited, dict) else {}, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


# ---------------------------------------------------------------------------------- profiles


@dataclass(frozen=True)
class SourceFile:
    """One file of an `extends` chain, as written on disk (before merging)."""

    id: str  # noqa: A003 (mirrors the YAML `id` key)
    path: Path
    raw: dict[str, Any]

    @property
    def label(self) -> str:
        return f'{self.path.parent.name}/{self.path.name}'


@dataclass(frozen=True)
class Profile:
    """A vehicle profile with its `extends` chain resolved."""

    id: str  # noqa: A003 (mirrors the YAML `id` key)
    data: dict[str, Any]
    chain: tuple[SourceFile, ...]  # most derived first: (sim, dev_proto_v0)

    @property
    def status(self) -> object:
        meta = self.data.get('profile')
        return meta.get('status') if isinstance(meta, dict) else None

    def source_of(self, path: PathParts) -> str | None:
        """Return the file that sets `path`, or None if no file in the chain does."""
        for source in self.chain:
            if has(source.raw, path):
                return source.label
        return None


def _check_id(kind: str, item_id: str) -> None:
    if not isinstance(item_id, str) or not _ID.match(item_id):
        raise ConfigError(f'invalid {kind} id {item_id!r} (expected lower_snake_case)')


def available_profiles(config_dir: Path | str | None = None) -> list[str]:
    return sorted(p.stem for p in (resolve_config_dir(config_dir) / 'profiles').glob('*.yaml'))


def available_sites(config_dir: Path | str | None = None) -> list[str]:
    root = resolve_config_dir(config_dir) / 'sites'
    return sorted(p.parent.name for p in root.glob('*/site.yaml'))


def load_profile(profile_id: str, config_dir: Path | str | None = None) -> Profile:
    """Load `profiles/<profile_id>.yaml` and resolve its `extends` chain."""
    return _load_profile(profile_id, resolve_config_dir(config_dir), ())


def _load_profile(profile_id: str, config_dir: Path, stack: tuple[str, ...]) -> Profile:
    _check_id('profile', profile_id)
    if profile_id in stack:
        raise ConfigError(f'extends cycle: {" -> ".join((*stack, profile_id))}')
    path = config_dir / 'profiles' / f'{profile_id}.yaml'
    if not path.is_file():
        known = ', '.join(available_profiles(config_dir)) or 'none'
        raise ConfigError(
            f"profile '{profile_id}' not found in {path.parent} (available: {known})"
        )
    raw = read_yaml(path)
    own = {key: value for key, value in raw.items() if key != 'extends'}
    source = SourceFile(profile_id, path, raw)
    parent_id = raw.get('extends')
    if parent_id is None:
        return Profile(profile_id, deep_merge({}, own), (source,))
    if not isinstance(parent_id, str):
        raise ConfigError(f'{path}: extends must be a profile id string, got {parent_id!r}')
    parent = _load_profile(parent_id, config_dir, (*stack, profile_id))
    return Profile(profile_id, deep_merge(parent.data, own), (source, *parent.chain))


# ------------------------------------------------------------------------------------- sites


@dataclass(frozen=True)
class Site:
    """A site description; relative file references resolve against `directory`."""

    id: str  # noqa: A003 (mirrors the YAML `id` key)
    data: dict[str, Any]
    directory: Path

    @property
    def path(self) -> Path:
        return self.directory / 'site.yaml'

    @property
    def label(self) -> str:
        return f'sites/{self.id}/site.yaml'


def load_site(site_id: str, config_dir: Path | str | None = None) -> Site:
    """Load `sites/<site_id>/site.yaml` (sites do not support `extends`)."""
    _check_id('site', site_id)
    root = resolve_config_dir(config_dir)
    directory = root / 'sites' / site_id
    path = directory / 'site.yaml'
    if not path.is_file():
        known = ', '.join(available_sites(root)) or 'none'
        raise ConfigError(f"site '{site_id}' not found in {directory.parent} (available: {known})")
    return Site(site_id, read_yaml(path), directory)
