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

import os

from setuptools import find_packages, setup

package_name = 'kargo_config'


def data_tree(root: str) -> list[tuple[str, list[str]]]:
    """Return data_files entries installing every file under root into share/<pkg>/root."""
    entries = []
    for dirpath, _, filenames in sorted(os.walk(root)):
        files = sorted(os.path.join(dirpath, name) for name in filenames)
        if files:
            entries.append((os.path.join('share', package_name, dirpath), files))
    return entries


setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        *data_tree('profiles'),
        *data_tree('sites'),
        *data_tree('params'),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Mehmet Efe Öten',
    maintainer_email='131412674+mefe00@users.noreply.github.com',
    description='KARGO vehicle profiles, sites, parameters; profile loader and validator.',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'validate = kargo_config.cli:main',
            'validate_all = kargo_config.validate_all:main',
        ],
    },
)
