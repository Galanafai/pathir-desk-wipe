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


def _drag(env, force, ys, x=0.0):
    """Teleport the (ungrasped) cloth along y at a fixed pretend pad force and run the wipe update each step."""
    env._pad_desk_normal_force = lambda: force
    z = env.desk_top_z + 0.0065
    for y in ys:
        env.sim.data.set_joint_qpos(env.cloth.joints[0], np.array([x, y, z, 1.0, 0, 0, 0]))
        env.sim.forward()
        env._update_wipe()


def test_streaks_light_contact_then_cleared(ctrl):
    env = make(ctrl)
    dirt_before = env.dirt_alive.copy()
    ys = np.arange(-0.3, 0.3, 0.01)
    _drag(env, 1.0, ys)  # light contact: streaks, no cleaning
    assert env.streak.sum() > 20
    assert (env.dirt_alive == dirt_before).all()
    _drag(env, 8.0, ys[::-1])  # good pass back over the same path clears them
    assert env.streak.sum() == 0


def test_streaks_from_saturated_cloth(ctrl):
    env = make(ctrl)
    env.cloth_load = env.cfg["load_cap"] + 1
    _drag(env, 8.0, np.arange(-0.2, 0.2, 0.01))
    assert env.streak.sum() > 20


def test_same_seed_is_reproducible(ctrl):
    a, b = make(ctrl), make(ctrl)
    assert np.allclose(a.robots[0]._joint_positions, b.robots[0]._joint_positions)
    assert np.allclose(a.dirt_xy, b.dirt_xy)


@pytest.mark.parametrize("perception,expect_grasp", [("privileged", True), ("nominal", False)])
def test_nominal_script_misses_a_moved_cloth(ctrl, perception, expect_grasp):
    from deskwipe.scripted import WipeParams

    env = DeskWipe(
        controller_configs=ctrl,
        seed=0,
        task_config={"cloth_x_range": (-0.05, -0.05), "cloth_y_range": (-0.22, -0.22)},  # ~16 cm from nominal
    )
    env.reset()
    pol = ScriptedWiper(WipeParams(perception=perception))
    pol.reset(env)
    while pol.seg_i < 4:  # approach, descend, close, lift
        env.step(pol.act(env))
    assert env.grasp_attached == expect_grasp


def test_progress_features(ctrl):
    """ACT v2 inputs (DESIGN D13): 10 numbers from clock + own pressing history, in [0, 1], time increasing."""
    env = make(ctrl)
    p0 = env.progress_features()
    for _ in range(5):
        env.step(np.zeros(7))
    p1 = env.progress_features()
    assert p0.shape == (10,) and p1.shape == (10,)
    assert p1[0] > p0[0]
    assert ((p1 >= 0) & (p1 <= 1)).all()


def test_wide_rooms_stay_reachable():
    from deskwipe.rooms import WIDE_ROOM, room

    bx, by = WIDE_ROOM["base_xy"]
    for s in range(100000, 100300):
        r = room("wide", s)
        x, y = r["cloth_x_range"][0], r["cloth_y_range"][0]
        assert np.hypot(x - bx, y - by) >= WIDE_ROOM["min_dist_from_base"]
