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

"""Site acceptance before an action server can be exposed."""

import shutil

from kargo_config import load_site
import pytest
from station_navigator import stations
import yaml


@pytest.fixture
def campus(tmp_path):
    root = tmp_path / 'sites/sim_campus'
    shutil.copytree(load_site('sim_campus').directory, root)
    (root / 'maps').mkdir(exist_ok=True)
    (root / 'maps/main.yaml').write_text('image: test.pgm\n')
    return root


def test_known_site(campus):
    targets = stations('sim_campus', str(campus.parents[1]))
    assert targets['dropoff_a'] == [12.0, 4.0, 1.57]


def test_missing_map(campus):
    (campus / 'maps/main.yaml').unlink()
    with pytest.raises(ValueError, match='Invalid site'):
        stations('sim_campus', str(campus.parents[1]))


@pytest.mark.parametrize('case', ['duplicate', 'tbd', 'mask'])
def test_invalid_station_or_unconfigured_filter(campus, case):
    path = campus / 'site.yaml'
    data = yaml.safe_load(path.read_text())
    if case == 'duplicate':
        data['stations'].append(data['stations'][0].copy())
    elif case == 'tbd':
        data['stations'][0]['pose'] = 'TBD'
    else:
        data['keepout']['mask'] = 'maps/main.yaml'
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError):
        stations('sim_campus', str(campus.parents[1]))
