"""Print the path of Home Assistant's constraints file, for pip install -c.

The test harness installs habluetooth unpinned, which can be too new for it.
"""

from pathlib import Path

import homeassistant

print(Path(homeassistant.__file__).parent / "package_constraints.txt")
