"""Room variation: which `task_config` a given episode runs in (DESIGN D10, docs/EVAL.md).

Shared by scripts/record_demos.py and scripts/eval_policy.py so demos and evals draw rooms the same way.
A room is sampled from the episode seed with its own RNG stream ([seed, 2]), independent of dirt and cloth noise
inside the env, so the same seed always gives the same room.

Ranges keep the 20 x 20 cm pad fully on the desk at spawn (pad half-width 0.10 m; desk front edge at x = -0.30).
"""

from __future__ import annotations

import numpy as np

from .env import DEFAULT_TASK_CONFIG

# Demo / in-distribution rooms. Desk height range is +/- 3 cm around the nominal 0.80 m.
RANDOM_ROOM = dict(
    cloth_x=(-0.20, -0.02),
    cloth_y=(-0.45, -0.20),
    cloth_yaw=(-0.3, 0.3),
    desk_top_z=(0.77, 0.83),
)

# Wider demo distribution for ACT v2 (DESIGN D13): cloth anywhere left to right. Eval rooms stay RANDOM_ROOM so v1
# and v2 are scored on identical desks; "cloth_left" is out of distribution for v1 but inside this range for v2.
WIDE_ROOM = dict(
    cloth_x=(-0.20, -0.02),
    cloth_y=(-0.45, 0.45),
    cloth_yaw=(-0.3, 0.3),
    desk_top_z=(0.77, 0.83),
    # The privileged script cannot grasp a cloth 24 cm from the base (front centre); 28 cm worked (2026-12-14).
    min_dist_from_base=0.28,
    base_xy=(-0.44, 0.0),
)

# Out-of-distribution variants (eval only), applied on top of a random room.
OOD = {
    "cloth_left": dict(cloth_x_range=(-0.20, -0.10), cloth_y_range=(0.30, 0.40)),
    "desk_074": dict(desk_top_z=0.74),
    "desk_086": dict(desk_top_z=0.86),
    "heavy_dirt": dict(n_dirt=300),
}


def nominal_room() -> dict:
    """The room the nominal script is written for (the env defaults)."""
    return {}


def random_room(seed: int) -> dict:
    """In-distribution room for this seed. Cloth pose is drawn here as a point (a zero-width spawn range)."""
    rng = np.random.default_rng([seed, 2])
    x = float(rng.uniform(*RANDOM_ROOM["cloth_x"]))
    y = float(rng.uniform(*RANDOM_ROOM["cloth_y"]))
    yaw = float(rng.uniform(*RANDOM_ROOM["cloth_yaw"]))
    z = float(rng.uniform(*RANDOM_ROOM["desk_top_z"]))
    return dict(cloth_x_range=(x, x), cloth_y_range=(y, y), cloth_yaw_range=(yaw, yaw), desk_top_z=z)


def wide_room(seed: int) -> dict:
    """Demo room for ACT v2: like random_room but the cloth can be anywhere left to right (rejection-sampled to
    stay reachable)."""
    rng = np.random.default_rng([seed, 3])
    w = WIDE_ROOM
    while True:
        x = float(rng.uniform(*w["cloth_x"]))
        y = float(rng.uniform(*w["cloth_y"]))
        if np.hypot(x - w["base_xy"][0], y - w["base_xy"][1]) >= w["min_dist_from_base"]:
            break
    yaw = float(rng.uniform(*w["cloth_yaw"]))
    z = float(rng.uniform(*w["desk_top_z"]))
    return dict(cloth_x_range=(x, x), cloth_y_range=(y, y), cloth_yaw_range=(yaw, yaw), desk_top_z=z)


def room(kind: str, seed: int) -> dict:
    """kind: 'nominal', 'random', 'wide' (v2 demos only), or 'random+<ood>' (e.g. 'random+desk_074')."""
    if kind == "nominal":
        return nominal_room()
    if kind == "random":
        return random_room(seed)
    if kind == "wide":
        return wide_room(seed)
    if kind.startswith("random+"):
        cfg = random_room(seed)
        cfg.update(OOD[kind.split("+", 1)[1]])
        return cfg
    raise ValueError(f"unknown room kind {kind!r}")


def nominal_cloth_pose() -> tuple[float, float, float]:
    """Where a script written for the default room expects the cloth: centre of the default spawn region, yaw 0."""
    c = DEFAULT_TASK_CONFIG
    return (
        float(np.mean(c["cloth_x_range"])),
        float(np.mean(c["cloth_y_range"])),
        0.0,
    )
