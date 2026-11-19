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

"""Shape of a site file (sites/<id>/site.yaml). Mode rules for sites are in `modes.py`."""

from __future__ import annotations

from .profile_schema import ID_PATTERN, NON_NEGATIVE, POSITIVE, STATUSES
from .schema import Map, Num, Scalar, Seq, Str

ZONE_TYPES = ('indoor', 'outdoor')
LOCALIZATION = ('amcl', 'slam_toolbox', 'gnss_ekf')
STATION_TYPES = ('base', 'dropoff')
RELATIVE_FILE = r'[A-Za-z0-9_][A-Za-z0-9_./-]*'  # resolved against the site directory

POSE = Seq(Num(), min_len=3, max_len=3)  # [x, y, yaw_rad] in the zone's map frame
POINT = Seq(Num(), min_len=2, max_len=2)
FILE = Str(pattern=RELATIVE_FILE)

SITE_SCHEMA = Map(
    {
        'site': Map(
            {
                'id': Str(tbd=False, pattern=ID_PATTERN),
                'name': Str(),
                'status': Str(tbd=False, choices=STATUSES),
                'environment': Str(choices=('indoor', 'outdoor', 'mixed')),
                'world': Str(pattern=ID_PATTERN),
                'geodetic_origin': Map(
                    {'lat': Num(ge=-90, le=90), 'lon': Num(ge=-180, le=180), 'alt': Num()}
                ),
            },
            required=('id', 'status'),
        ),
        'zones': Seq(
            Map(
                {
                    'id': Str(tbd=False, pattern=ID_PATTERN),
                    'type': Str(choices=ZONE_TYPES),
                    'map': FILE,
                    'localization': Str(choices=LOCALIZATION),
                    'route_graph': FILE,
                },
                required=('id', 'type', 'localization'),
            )
        ),
        'portals': Seq(
            Map(
                {
                    'id': Str(tbd=False, pattern=ID_PATTERN),
                    'from': Str(pattern=ID_PATTERN),
                    'to': Str(pattern=ID_PATTERN),
                    'pose_outdoor': POSE,
                    'pose_indoor': POSE,
                },
                required=('id', 'from', 'to'),
            )
        ),
        'stations': Seq(
            Map(
                {
                    'id': Str(tbd=False, pattern=ID_PATTERN),
                    'name': Str(),
                    'type': Str(choices=STATION_TYPES),
                    'zone': Str(pattern=ID_PATTERN),
                    'pose': POSE,
                    'notes': Str(),
                },
                required=('id', 'type', 'zone', 'pose'),
            )
        ),
        'speed': Map(
            {
                'default_max_mps': POSITIVE,
                'zones': Seq(
                    Map(
                        {
                            'id': Str(pattern=ID_PATTERN),
                            'max_mps': POSITIVE,
                            'mask': Str(pattern=RELATIVE_FILE, nullable=True),
                        },
                        required=('id', 'max_mps'),
                    )
                ),
            }
        ),
        'keepout': Map({'mask': Str(pattern=RELATIVE_FILE, nullable=True)}),
        'operation': Map(
            {
                'hours': Scalar(),
                'pickup_timeout_s': POSITIVE,
                'loading_timeout_s': POSITIVE,
                'blocked_timeout_s': POSITIVE,
                'goal_tolerance': Map(
                    {'xy_m': POSITIVE, 'yaw_rad': POSITIVE}, required=('xy_m', 'yaw_rad')
                ),
            }
        ),
        'test_actors': Map(
            {
                'static_obstacles': Seq(
                    Map({'id': Str(pattern=ID_PATTERN), 'pose': POSE}, required=('id', 'pose'))
                ),
                'pedestrians': Seq(
                    Map(
                        {
                            'id': Str(pattern=ID_PATTERN),
                            'path': Seq(POINT, min_len=2),
                            'speed_mps': NON_NEGATIVE,
                        },
                        required=('id', 'path'),
                    )
                ),
            }
        ),
    },
    required=('site',),
)
