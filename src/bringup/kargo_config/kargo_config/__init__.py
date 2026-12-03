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
KARGO profile x site x mode loader and validator.

Typical launch-time use (T-019)::

    from kargo_config import load_validated, all_params
    config = load_validated('sim', 'teleop', 'sim_campus')   # raises ConfigError (F-17)
    documents = all_params(config)                           # only validated configs
    urdf_args = description_args(config)                     # URDF xacro arguments (ADR-0010)
"""

from .description import (
    check_description,
    description_args,
    display_args,
    geometry_args,
    load_display_args,
    load_sensor_models,
)
from .loader import deep_merge, load_profile, load_site, Profile, Site
from .modes import MODE_SUBSYSTEMS, MODES
from .params import (
    all_params,
    controllers_params,
    depth_camera_params,
    diff_drive_controller_params,
    imu_adapter_params,
    lidar_params,
    motion_arbiter_params,
)
from .policy import load_policy
from .report import ConfigError, Issue, Report, Severity
from .tree import TBD
from .validation import (
    ensure_valid,
    load_validated,
    tbd_checklist,
    validate,
    validate_profile,
    validate_site,
    ValidatedConfig,
)

__all__ = [
    'MODES',
    'MODE_SUBSYSTEMS',
    'TBD',
    'ConfigError',
    'Issue',
    'Profile',
    'Report',
    'Severity',
    'Site',
    'ValidatedConfig',
    'all_params',
    'check_description',
    'controllers_params',
    'deep_merge',
    'description_args',
    'display_args',
    'depth_camera_params',
    'diff_drive_controller_params',
    'ensure_valid',
    'geometry_args',
    'imu_adapter_params',
    'lidar_params',
    'load_display_args',
    'load_policy',
    'load_profile',
    'load_sensor_models',
    'load_site',
    'load_validated',
    'motion_arbiter_params',
    'tbd_checklist',
    'validate',
    'validate_profile',
    'validate_site',
]
