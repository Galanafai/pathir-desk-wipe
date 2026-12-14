"""Single source of truth for how DeskWipe observations/actions map to LeRobot features.

Both scripts/record_demos.py and scripts/eval_policy.py import from here, so the recorded dataset and the
runtime observations can never drift apart. If you change anything here, re-record the dataset.

Verified against lerobot 0.7.1 (LeRobotDataset.create / add_frame / save_episode / finalize).
"""

from __future__ import annotations

import numpy as np

TASK = "wipe the desk clean with the cloth"
FPS = 20  # must equal env.control_freq
IMAGE_SIZE = 96  # square; small on purpose so CPU recording and training stay fast
CAMERAS = ("deskview", "robot0_eye_in_hand")

STATE_NAMES = [
    "eef_x",
    "eef_y",
    "eef_z",
    "eef_qx",
    "eef_qy",
    "eef_qz",
    "eef_qw",
    "grip_l",
    "grip_r",
    "pad_force",
    # Progress (DESIGN D13, added for ACT v2): the v1 policy lost its place in the long, repetitive sweep.
    "t_frac",
    "pressed_frac",
    *[f"pressed_r{i}" for i in range(8)],
]
# No cloth pose and no desk height in the state, on purpose: those are sim ground truth. The policy has to find
# the cloth from the cameras and the desk from contact force, which is the whole point of the generalization
# test (DESIGN D10).
ACTION_NAMES = ["dx", "dy", "dz", "dax", "day", "daz", "gripper"]


def features(use_videos: bool = True) -> dict:
    f = {
        "observation.state": {"dtype": "float32", "shape": (len(STATE_NAMES),), "names": STATE_NAMES},
        "action": {"dtype": "float32", "shape": (len(ACTION_NAMES),), "names": ACTION_NAMES},
    }
    for cam in CAMERAS:
        f[f"observation.images.{cam}"] = {
            "dtype": "video" if use_videos else "image",
            "shape": (IMAGE_SIZE, IMAGE_SIZE, 3),
            "names": ["height", "width", "channels"],
        }
    return f


def env_kwargs() -> dict:
    """Camera settings the env must be built with for recording and for evaluating a learned policy."""
    return dict(
        use_camera_obs=True,
        has_offscreen_renderer=True,
        camera_names=list(CAMERAS),
        camera_heights=IMAGE_SIZE,
        camera_widths=IMAGE_SIZE,
        control_freq=FPS,
    )


def obs_to_frame(obs: dict) -> dict:
    """robosuite obs dict -> LeRobot observation dict (numpy, no batch dim). Images flipped upright, HWC uint8."""
    # robosuite squeezes 1-element observables (pad_force) to 0-d arrays, hence atleast_1d
    keys = ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos", "pad_force", "progress"]
    state = np.concatenate([np.atleast_1d(obs[k]) for k in keys]).astype(np.float32)
    frame = {"observation.state": state}
    for cam in CAMERAS:
        frame[f"observation.images.{cam}"] = np.ascontiguousarray(obs[f"{cam}_image"][::-1])
    return frame
