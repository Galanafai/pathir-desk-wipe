"""Scripted housekeeper-style wiping policy (the baseline).

Plan (brief steps 1, 3, 4, 5; steps 2 and 6 are optional extensions, see docs/MILESTONES.md):
    approach cloth -> descend -> close gripper -> lift
    -> carry to back-left start -> press down
    -> overlapping S-sweep, back of desk to front (rows run along the desk's long axis, y)
    -> edges-and-corners perimeter pass
    -> lift

The policy is a waypoint state machine. `act(env)` returns the clean expert action for the current state.
Because the action depends only on the current state, it can be used for DART-style noise injection: execute
`action + noise`, but record the clean `action` as the label (see scripts/record_demos.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .control import down_rot, pose_action
from .env import CLOTH_GRASP_DZ, CLOTH_REST_DZ, DEFAULT_TASK_CONFIG
from .rooms import nominal_cloth_pose


@dataclass
class WipeParams:
    approach_height: float = 0.08  # m above grasp point
    grasp_z_offset: float = 0.004  # grip_site target relative to the cloth grasp site
    close_steps: int = 12
    lift_height: float = 0.06
    # Pressing: a force loop on top of OSC. Each step the commanded eef height moves by
    # force_gain * (measured pad force - force_ref), clipped to [touch_z + z_lo, touch_z + z_hi].
    # The pad force comes from the sim (env.pad_force); on hardware this would be a wrist F/T sensor.
    force_ref: float = 8.0  # N
    force_gain: float = 0.0004  # m per N per step
    z_lo: float = -0.03
    z_hi: float = 0.01
    touchdown_clearance: float = 0.01  # m above touch height before the force loop takes over
    overlap: float = 0.25  # fraction of pad width overlapped between rows
    speed: float = 0.30  # m/s along a row
    # pad half-extents along world x / y at the nominal grasp yaw. None = read from the cloth model.
    pad_half_x: float | None = None
    pad_half_y: float | None = None
    reach_tol: float = 0.01
    reach_max_steps: int = 80
    # "privileged": read the true cloth pose and desk height from the sim (an upper bound, perfect perception).
    # "nominal": assume the default room: cloth at the centre of the default spawn region with yaw 0, desk top
    # at 0.80 m. A script written for one room (DESIGN D10). The force loop runs in both modes.
    perception: str = "privileged"
    # Corner gating: on straight lines the target runs ahead freely, but it waits at each corner until the eef is
    # within corner_tol (xy). Without it the eef lagged a median 16 cm and cut every corner by up to 14 cm; gating
    # every point instead made the sweep too slow to finish in 60 s (measured 2026-12-13, docs/DESIGN.md D12).
    corner_tol: float = 0.05  # 3 cm was too tight: in contact, friction leaves a steady ~3.5 cm offset
    corner_max_wait: int = 20  # steps (1 s), then move on anyway
    # Keep sweep targets within this horizontal distance (m) of the robot base. Targets beyond it are pulled in
    # radially. None = no limit. Reaching the far corners for real drives the Panda into a joint-limit trap
    # (shoulder at +1.76, elbow straight) that it cannot leave (measured 2026-12-13, docs/DESIGN.md D12).
    max_reach: float | None = 0.77  # 0.80 still traps; 0.74 and 0.77 both work, 0.77 covers more
    # max_reach was measured for a 0.80 m desk. On a lower desk the trap comes at a smaller horizontal distance
    # (seed 3 at desk 0.778 trapped with a flat 0.77), so the limit shrinks with a constant shoulder-to-hand distance:
    # r3 = hypot(max_reach, shoulder_z - ref_touch_z), r_h = min(max_reach, sqrt(r3^2 - dz^2)). Never grows.
    max_reach_ref_desk_z: float = 0.80
    panda_shoulder_dz: float = 0.333  # Panda joint 2 axis height above the robot base
    # Force guard while sweeping: above this pad force, stop pushing sideways for the step and lift a little.
    # Lets a jammed arm back off instead of grinding at ~100 N (seen at the front corner on the robot's right).
    force_guard: float | None = 60.0  # 35 N fired on ordinary bumps and cut force-in-range to 89%


@dataclass
class Segment:
    kind: str  # "reach" | "track" | "wait"
    points: np.ndarray  # (N, 3) world targets; for "wait" a single point
    gripper: float
    steps: int = 0  # for "wait"
    corners: tuple = ()  # for "track": point indices the target may not pass until the eef has caught up


@dataclass
class ScriptedWiper:
    params: WipeParams = field(default_factory=WipeParams)

    def reset(self, env):
        p = self.params
        if p.perception == "privileged":
            cloth_xy, cloth_yaw = env.cloth_grasp_pos()[:2], env.cloth_yaw()
            grasp_z = env.cloth_grasp_pos()[2]
        elif p.perception == "nominal":
            nx, ny, cloth_yaw = nominal_cloth_pose()
            cloth_xy = np.array([nx, ny])
            grasp_z = DEFAULT_TASK_CONFIG["desk_top_z"] + CLOTH_REST_DZ + CLOTH_GRASP_DZ
        else:
            raise ValueError(f"unknown perception {p.perception!r}")
        # fingers close along tool x; ridge long axis is the cloth's local x -> grasp yaw = cloth yaw + pi/2
        self.yaw = cloth_yaw + np.pi / 2
        self.rot = down_rot(self.yaw)
        g = np.array([cloth_xy[0], cloth_xy[1], grasp_z + p.grasp_z_offset])
        # eef height when the pad just touches the desk while held: grasp target height (cloth resting on desk)
        self.touch_z = g[2]
        hx, hy = env.desk_size[0] / 2, env.desk_size[1] / 2
        size = env.sim.model.geom_size[env.pad_geom_id]  # cloth local x maps to world x at the nominal yaw
        if p.pad_half_x is None:
            p.pad_half_x = float(size[0])
        if p.pad_half_y is None:
            p.pad_half_y = float(size[1])
        top = self.touch_z + p.lift_height
        press = self.touch_z  # nominal; the z of "track" points is replaced by the force loop
        dt = 1.0 / env.control_freq
        step = p.speed * dt

        segs = [
            Segment("reach", np.array([g + [0, 0, p.approach_height]]), -1.0),
            Segment("reach", np.array([g]), -1.0),
            Segment("wait", np.array([g]), 1.0, steps=p.close_steps),
            Segment("reach", np.array([g + [0, 0, p.lift_height]]), 1.0),
        ]

        # S-sweep rows, back (+x) to front (-x)
        x_back = hx - p.pad_half_x
        x_front = -hx + p.pad_half_x
        pitch = 2 * p.pad_half_x * (1 - p.overlap)
        n_rows = int(np.ceil((x_back - x_front) / pitch)) + 1
        xs = np.linspace(x_back, x_front, n_rows)
        y_lo, y_hi = -hy + p.pad_half_y, hy - p.pad_half_y

        start = np.array([xs[0], y_lo, top])
        segs.append(Segment("reach", np.array([start]), 1.0))
        segs.append(Segment("reach", np.array([[xs[0], y_lo, press + p.touchdown_clearance]]), 1.0))

        path = []
        for i, x in enumerate(xs):
            ya, yb = (y_lo, y_hi) if i % 2 == 0 else (y_hi, y_lo)
            path.append(self._line([x, ya, press], [x, yb, press], step))
            if i + 1 < len(xs):  # short connector to the next row, staying in contact
                path.append(self._line([x, yb, press], [xs[i + 1], yb, press], step))
        # edges and corners last: perimeter loop (ends where the sweep ended: front edge)
        yi = y_lo if len(xs) % 2 == 0 else y_hi
        corners = [[x_front, yi], [x_back, yi], [x_back, -yi], [x_front, -yi], [x_front, yi]]
        for a, b in zip(corners[:-1], corners[1:], strict=True):
            path.append(self._line([*a, press], [*b, press], step))
        if p.max_reach is not None:
            base = env.robot_base_xy()
            shoulder_z = env.robot_base_pos()[2] + p.panda_shoulder_dz
            ref_touch_z = p.max_reach_ref_desk_z + CLOTH_REST_DZ + CLOTH_GRASP_DZ + p.grasp_z_offset
            r3 = np.hypot(p.max_reach, shoulder_z - ref_touch_z)
            # Only ever shrink: allowing more than the measured 0.77 on a higher desk trapped again (desk 0.86:
            # 58.6% dirt with 0.799 vs 93.7% with 0.77, measured 2026-12-13).
            reach_h = float(np.sqrt(max(r3**2 - (shoulder_z - self.touch_z) ** 2, 0.0)))
            reach_h = min(reach_h, p.max_reach)
            self.reach_h = reach_h
            for piece in path:
                d = piece[:, :2] - base
                r = np.linalg.norm(d, axis=1, keepdims=True)
                piece[:, :2] = base + d * np.minimum(1.0, reach_h / np.maximum(r, 1e-9))
        ends = np.cumsum([len(piece) for piece in path]) - 1  # last index of each straight piece = a corner
        segs.append(Segment("track", np.vstack(path), 1.0, corners=tuple(int(i) for i in ends)))
        end = path[-1][-1]
        segs.append(Segment("reach", np.array([[end[0], end[1], top]]), 1.0))

        self.segments = segs
        self.z_cmd = self.touch_z + p.touchdown_clearance
        self.seg_i = 0
        self.pt_i = 0
        self.seg_steps = 0
        self.corner_wait = 0
        self.done = False

    @staticmethod
    def _line(a, b, step):
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = max(2, int(np.ceil(np.linalg.norm(b - a) / step)) + 1)
        return np.linspace(a, b, n)

    def act(self, env) -> np.ndarray:
        if self.done:
            return np.concatenate([np.zeros(6), [1.0]])
        p = self.params
        seg = self.segments[self.seg_i]
        target = seg.points[min(self.pt_i, len(seg.points) - 1)].copy()
        if seg.kind == "track":
            self.z_cmd += p.force_gain * (env.pad_force - p.force_ref)  # too much force -> raise the pad
            self.z_cmd = float(np.clip(self.z_cmd, self.touch_z + p.z_lo, self.touch_z + p.z_hi))
            target[2] = self.z_cmd
        a = pose_action(env, target, self.rot, seg.gripper)
        if seg.kind == "track" and p.force_guard is not None and env.pad_force > p.force_guard:
            a[:2] = 0.0
            a[2] = 0.2  # +1 cm/step upward command
            self.z_cmd = max(self.z_cmd, float(env.eef_pos()[2]))
        self.seg_steps += 1

        advance = False
        if seg.kind == "wait":
            a[:6] = 0.0
            advance = self.seg_steps >= seg.steps
        elif seg.kind == "reach":
            close = np.linalg.norm(target - env.eef_pos()) < p.reach_tol
            advance = close or self.seg_steps >= p.reach_max_steps
        elif seg.kind == "track":
            at_corner = self.pt_i in seg.corners
            caught_up = np.linalg.norm((target - env.eef_pos())[:2]) < p.corner_tol
            if not at_corner or caught_up or self.corner_wait >= p.corner_max_wait:
                self.pt_i += 1
                self.corner_wait = 0
            else:
                self.corner_wait += 1
            advance = self.pt_i >= len(seg.points)
        if advance:
            self.seg_i += 1
            self.pt_i = 0
            self.seg_steps = 0
            self.done = self.seg_i >= len(self.segments)
        return a

    @property
    def phase(self) -> str:
        return "done" if self.done else f"{self.segments[self.seg_i].kind}{self.seg_i}"
