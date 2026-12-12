"""Closed-loop helpers that turn world-frame targets into OSC_POSE delta actions.

The BASIC composite controller on Panda uses OSC_POSE with delta inputs:
    action[:3]  in [-1, 1] -> position delta, scaled by output_max (0.05 m per step by default)
    action[3:6] in [-1, 1] -> axis-angle rotation delta, scaled by output_max (0.5 rad per step by default)
    action[6]   gripper: -1 open, +1 close
These scales come from robosuite/controllers/config/default/parts/osc_pose.json (verified on 1.5.1).
"""

from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation as R

POS_SCALE = 0.05  # m per unit action
ROT_SCALE = 0.5  # rad per unit action


def eef_rot(env) -> R:
    robot = env.robots[0]
    mat = np.array(env.sim.data.site_xmat[robot.eef_site_id["right"]]).reshape(3, 3)
    return R.from_matrix(mat)


def down_rot(yaw: float) -> R:
    """Gripper pointing straight down (tool z = world -z), rotated by `yaw` about world z.

    yaw = pi/2 matches the Panda default start orientation in robosuite 1.5.1 (verified: tool x -> world +y,
    tool y -> world +x). The fingers close along the tool x axis, so at yaw = pi/2 they close along world y.
    To close across a feature whose long axis has world yaw `a`, use yaw = a + pi/2.
    """
    return R.from_euler("z", yaw) * R.from_matrix(np.diag([1.0, -1.0, -1.0]))


def pose_action(env, target_pos, target_rot: R, gripper: float, pos_gain=1.0, rot_gain=1.0, max_step=1.0):
    """One OSC_POSE delta action that moves the eef toward (target_pos, target_rot)."""
    pos = env.eef_pos()
    dp = (np.asarray(target_pos) - pos) / POS_SCALE * pos_gain
    dp = np.clip(dp, -max_step, max_step)
    rot_err = (target_rot * eef_rot(env).inv()).as_rotvec()
    dr = np.clip(rot_err / ROT_SCALE * rot_gain, -1.0, 1.0)
    return np.concatenate([dp, dr, [gripper]])


def goto(env, target_pos, target_rot: R, gripper: float, tol=0.005, max_steps=120, max_step=1.0, record=None):
    """Drive to a pose. Returns final position error (m). `record(obs, action)` is called each step if given."""
    obs = None
    for _ in range(max_steps):
        a = pose_action(env, target_pos, target_rot, gripper, max_step=max_step)
        obs, _, _, _ = env.step(a)
        if record is not None:
            record(obs, a)
        if np.linalg.norm(np.asarray(target_pos) - env.eef_pos()) < tol:
            break
    return float(np.linalg.norm(np.asarray(target_pos) - env.eef_pos()))
