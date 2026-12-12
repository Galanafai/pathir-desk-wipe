"""Fast checks that the verified invariants still hold. Run: MUJOCO_GL=egl pytest -q

These encode facts that were measured, not assumed (see docs/VERIFIED_STACK.md). If one fails after a change,
the change broke an assumption the rest of the code relies on.
"""

import numpy as np
import pytest
from robosuite.controllers import load_composite_controller_config

from deskwipe.control import down_rot, eef_rot, goto
from deskwipe.env import DeskWipe
from deskwipe.lerobot_io import STATE_NAMES, env_kwargs, obs_to_frame
from deskwipe.scripted import ScriptedWiper


@pytest.fixture(scope="module")
def ctrl():
    return load_composite_controller_config(controller="BASIC", robot="Panda")


def make(ctrl, **kw):
    env = DeskWipe(controller_configs=ctrl, seed=0, **kw)
    env.reset()
    return env


def test_versions():
    import lerobot
    import mujoco
    import robosuite

    assert robosuite.__version__ == "1.5.1"
    assert mujoco.__version__ == "3.3.7"
    assert lerobot.__version__ == "0.7.1"


def test_action_dim_and_default_orientation(ctrl):
    env = make(ctrl)
    assert env.action_dim == 7
    # default Panda start orientation == down_rot(pi/2) within ~15 deg (start pose has a slight tilt)
    err = np.degrees(np.linalg.norm((down_rot(np.pi / 2) * eef_rot(env).inv()).as_rotvec()))
    assert err < 15


def test_resting_cloth_force_equals_weight(ctrl):
    env = make(ctrl)
    for _ in range(10):
        env.step(np.zeros(7))
    m = env.sim.model
    mass = m.body_mass[env.cloth_body_id]
    assert env.pad_force == pytest.approx(mass * 9.81, rel=0.05)


def test_fingers_close_along_world_y(ctrl):
    env = make(ctrl)
    target = env.eef_pos() + np.array([0, 0, -0.05])
    goto(env, target, down_rot(np.pi / 2), gripper=1.0, max_steps=30)
    g = env.robots[0].gripper["right"]
    f1 = env.sim.data.body_xpos[env.sim.model.body_name2id(g.naming_prefix + "leftfinger")]
    f2 = env.sim.data.body_xpos[env.sim.model.body_name2id(g.naming_prefix + "rightfinger")]
    d = np.abs(np.asarray(f1) - np.asarray(f2))
    assert d[1] > d[0]


def test_obs_to_frame_shapes(ctrl):
    env = make(ctrl, **env_kwargs())
    obs = env.reset()
    frame = obs_to_frame(obs)
    assert frame["observation.state"].shape == (len(STATE_NAMES),)
    assert frame["observation.images.deskview"].dtype == np.uint8


@pytest.mark.slow
def test_scripted_baseline_cleans(ctrl):
    env = make(ctrl)
    pol = ScriptedWiper()
    pol.reset(env)
    for _ in range(env.horizon):
        env.step(pol.act(env))
        if pol.done:
            break
    m = env.metrics()
    assert env.grasp_attached
    assert m["dirt_removed"] > 0.85
    assert m["time_s"] < 60
