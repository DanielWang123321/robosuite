"""
Tests for the MuJoCo version compatibility layer.

These tests cover the version parsing helpers and the ``full_mass_matrix`` wrapper that
paper over the ``mj_fullM`` signature change (MuJoCo 3.10) and the removal of ``mjData.qM``
(MuJoCo 3.11), so that robosuite behaves the same on MuJoCo 3.3-3.6 and 4.x.
"""

import mujoco
import numpy as np
import pytest
from packaging.version import Version

from robosuite.utils.binding_utils import MjSim
from robosuite.utils.mujoco_compat import (
    full_mass_matrix,
    is_mujoco_at_least,
    is_mujoco_version,
    mujoco_version,
    parse_version,
)

TWO_LINK_XML = """
<mujoco model="mujoco_compat_test">
  <compiler angle="radian"/>
  <worldbody>
    <body name="link1">
      <joint name="joint1" type="hinge" axis="0 0 1"/>
      <geom name="link1_geom" type="capsule" fromto="0 0 0 0 0 0.2" size="0.02" mass="1"/>
      <body name="link2" pos="0 0 0.2">
        <joint name="joint2" type="hinge" axis="0 1 0"/>
        <geom name="link2_geom" type="sphere" size="0.05" mass="0.5"/>
      </body>
    </body>
  </worldbody>
</mujoco>
"""


@pytest.mark.parametrize("version_string", ["3.3.0", "3.6.0", "3.10.0", "4.0.0", "4.0.1"])
def test_parse_version(version_string):
    """Version strings used by the compatibility layer must parse to comparable versions."""
    parsed = parse_version(version_string)
    assert parsed == Version(version_string)
    # A plain string comparison would put 3.3.0 after 3.10.0; Version must not.
    assert parsed > Version("3.2")


def test_parse_version_ordering():
    """Ordering across the 3.x / 4.x boundary must be numeric, not lexicographic."""
    assert parse_version("3.3.0") < parse_version("3.10.0") < parse_version("4.0.0") < parse_version("4.0.1")


def test_parse_version_invalid():
    with pytest.raises(ValueError):
        parse_version("not-a-version")


def test_mujoco_version_matches_runtime():
    assert mujoco_version() == parse_version(mujoco.__version__)
    # The installed MuJoCo must be within the range robosuite declares support for.
    assert is_mujoco_at_least(3, 3)


def test_is_mujoco_version():
    assert is_mujoco_version(mujoco.__version__)
    assert not is_mujoco_version("0.0.1")


def test_full_mass_matrix():
    """The returned mass matrix must be symmetric and agree with MuJoCo's own M @ v product."""
    model = mujoco.MjModel.from_xml_string(TWO_LINK_XML)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    assert model.nv == 2
    mass_matrix = full_mass_matrix(model, data)
    assert mass_matrix.shape == (model.nv, model.nv)
    assert mass_matrix.dtype == np.float64
    assert np.allclose(mass_matrix, mass_matrix.T)

    qvel = np.array([0.3, -0.7])
    expected = np.zeros(model.nv)
    mujoco.mj_mulM(model, data, expected, qvel)
    assert np.allclose(mass_matrix @ qvel, expected)


@pytest.mark.skipif(is_mujoco_at_least(3, 10), reason="mjData.qM was removed in MuJoCo 3.11")
def test_full_mass_matrix_matches_legacy_qm():
    """On MuJoCo < 3.10 the wrapper must reproduce the legacy qM-based call exactly."""
    model = mujoco.MjModel.from_xml_string(TWO_LINK_XML)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    legacy = np.zeros((model.nv, model.nv), dtype=np.float64)
    mujoco.mj_fullM(model, legacy, data.qM)
    assert np.allclose(full_mass_matrix(model, data), legacy)


def test_get_xml_round_trip():
    """get_xml() must produce MJCF that MuJoCo can compile again."""
    sim = MjSim.from_xml_string(TWO_LINK_XML)
    xml = sim.model.get_xml()
    assert "<mujoco" in xml
    assert "joint2" in xml

    rebuilt = MjSim.from_xml_string(xml)
    assert rebuilt.model.nv == sim.model.nv
    assert rebuilt.model.nbody == sim.model.nbody
