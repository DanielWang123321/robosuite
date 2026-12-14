"""Runtime compatibility helpers for supporting multiple MuJoCo versions.

robosuite supports MuJoCo 3.3 and newer, including the 4.x series. A few APIs used
by robosuite changed across those releases, so all version-dependent logic should
live here instead of being duplicated (and string-indexed) across the code base.
"""

import mujoco
import numpy as np
from packaging.version import InvalidVersion, Version

# MuJoCo 3.10.0 changed ``mj_fullM`` from ``mj_fullM(m, dst, M)`` to ``mj_fullM(m, d, dst)``.
# MuJoCo 3.11.0 then removed the precomputed ``mjData.qM`` field entirely.
FULL_MASS_MATRIX_SIGNATURE_CHANGE = Version("3.10")


def parse_version(version_string):
    """Parse a MuJoCo version string into a comparable :class:`packaging.version.Version`.

    Args:
        version_string (str): Version string, e.g. ``"3.3.0"`` or ``"4.0.1"``.

    Returns:
        packaging.version.Version: Parsed version.
    """
    try:
        return Version(str(version_string).strip())
    except InvalidVersion as exc:
        raise ValueError(f"Unable to parse MuJoCo version string: {version_string!r}") from exc


def mujoco_version():
    """Returns the version of the installed MuJoCo package as a :class:`packaging.version.Version`."""
    return parse_version(mujoco.__version__)


def is_mujoco_at_least(major, minor=0):
    """Returns True if the installed MuJoCo version is at least ``major.minor``."""
    version = mujoco_version()
    return (version.major, version.minor) >= (major, minor)


def is_mujoco_version(version_string):
    """Returns True if the installed MuJoCo version is exactly ``version_string``."""
    return mujoco_version() == parse_version(version_string)


def full_mass_matrix(model, data):
    """Returns the dense joint-space mass matrix of a MuJoCo model.

    This wraps the ``mj_fullM`` signature change that landed in MuJoCo 3.10, and avoids
    the removed ``mjData.qM`` field used by older MuJoCo releases.

    Args:
        model (mujoco.MjModel): MuJoCo model.
        data (mujoco.MjData): MuJoCo data, expected to be forwarded at least once.

    Returns:
        np.ndarray: Dense ``(model.nv, model.nv)`` mass matrix.
    """
    dst = np.zeros((model.nv, model.nv), dtype=np.float64, order="C")
    if mujoco_version() >= FULL_MASS_MATRIX_SIGNATURE_CHANGE:
        mujoco.mj_fullM(model, data, dst)
    else:
        mujoco.mj_fullM(model, dst, data.qM)
    return dst
