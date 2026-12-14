"""DeskWipe: a robosuite environment for wiping a hotel desk with a cloth held by a parallel gripper.

Verified against robosuite 1.5.1 + MuJoCo 3.3.7 (see docs/VERIFIED_STACK.md).

Coordinate frame (world):
    +x  away from the robot (desk back edge is at +x)
    +y  robot's left
    +z  up
The desk top surface is at z = DESK_TOP_Z. The robot base sits in front of the desk front edge (-x side).

Dirt is modeled as visual-only discs on the desk. A disc is removed when it lies inside the cloth pad's
bottom footprint while the pad presses on the desk with at least `wipe_force_min` newtons and the pad is
roughly flat. Coverage is tracked the same way on a 1 cm grid over the whole desk.
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET

import mujoco
import numpy as np
from robosuite.environments.manipulation.manipulation_env import ManipulationEnv
from robosuite.models.arenas import TableArena
from robosuite.models.objects import MujocoXMLObject
from robosuite.models.tasks import ManipulationTask
from robosuite.utils.mjcf_utils import new_geom
from robosuite.utils.observables import Observable, sensor
from robosuite.utils.transform_utils import convert_quat

ASSET_DIR = os.path.join(os.path.dirname(__file__), "assets")

# Cloth geometry constants (from assets/cloth.xml): body centre rests 6.5 mm above the desk top; the grasp site is
# 30 mm above the body centre. Structural facts about the cloth, not room information.
CLOTH_REST_DZ = 0.0065
CLOTH_GRASP_DZ = 0.030

DESKVIEW_Z = 2.05  # world height of the top-down camera (nominal desk top 0.80 + 1.25 m)

DEFAULT_TASK_CONFIG = dict(
    # desk: (depth along x, width along y, thickness). Brief says ~120 x 60 cm.
    desk_size=(0.60, 1.20, 0.05),
    desk_top_z=0.80,
    desk_friction=(0.3, 0.005, 0.0001),  # damp microfiber on laminate; MuJoCo uses the max of the pair
    # Robot base x. robosuite's default for a 0.6 m deep table is -0.46. Measured trade-off with the 20x20 pad
    # (2 seeds each, scripted baseline): -0.46 force spikes to 190 N at the back corners; -0.40 fails when the
    # cloth spawns close to the base; -0.44 was best (95% dirt, 91.5% coverage, 94% force-in-range, 40 s).
    # See docs/VERIFIED_STACK.md section 4.
    robot_base_x=-0.44,
    # Vertical offset of the whole robot (mount included) from robosuite's default. Negative = lower.
    robot_base_dz=0.0,
    # dirt
    n_dirt=150,
    dirt_radius=0.008,
    dirt_margin=0.03,  # keep dirt this far from the desk edges
    # cloth spawn region (desk frame, metres), front-right corner of the desk by default.
    # Yaw ~0 puts the ridge along world x. The Panda fingers close along world y at their default yaw, so
    # they close across the ridge with no wrist twist (verified by contact positions, docs/VERIFIED_STACK.md).
    cloth_x_range=(-0.22, -0.16),
    cloth_y_range=(-0.40, -0.34),
    cloth_yaw_range=(-0.15, 0.15),
    # wiping rule
    wipe_force_min=2.0,  # N, pad must press at least this hard to clean
    flat_cos_min=0.966,  # pad normal must be within ~15 deg of vertical
    force_ok_range=(2.0, 30.0),  # N, "sensible" contact force band for metrics
    grid_res=0.01,  # m, coverage grid resolution
    # Streak model (DESIGN D11). A moving pad in contact (>= streak_contact_min) marks the cells under its trailing
    # edge as streaked when contact is light/tilted (< wipe_force_min or not flat) or the cloth face is saturated
    # (load > load_cap). A good pass (pressing, flat, load <= cap) clears streaks under the pad.
    streaks=True,
    streak_contact_min=0.5,  # N
    load_cap=200,  # dirt discs one cloth face can hold before it streaks
    trailing_width=0.02,  # m
    streak_min_speed=0.001,  # m per control step (2 cm/s); slower than this counts as not moving
    n_streak_vis=300,  # visual-only boxes used to draw streaks (rendering only; metrics use the full grid)
    # Grasp model. False = pure friction grasp. True = when the gripper is closed on the ridge, a MuJoCo weld
    # constraint locks the cloth to the hand (a "perfect grasp"); opening the gripper releases it.
    # See docs/DESIGN.md decision D3 for why and when to use each.
    weld_grasp=True,
)


class DeskWipe(ManipulationEnv):
    """Single-arm desk wiping with a rigid folded-cloth pad.

    Action space: whatever the controller config gives. With the BASIC composite controller on Panda this is
    7-D: [dx, dy, dz, dax, day, daz, gripper] with OSC_POSE deltas in [-1, 1] and gripper -1 open / +1 close.
    """

    def __init__(
        self,
        robots="Panda",
        env_configuration="default",
        controller_configs=None,
        gripper_types="default",
        initialization_noise="default",
        use_camera_obs=False,
        use_object_obs=True,
        has_renderer=False,
        has_offscreen_renderer=False,
        render_camera="frontview",
        render_collision_mesh=False,
        render_visual_mesh=True,
        render_gpu_device_id=-1,
        control_freq=20,
        lite_physics=True,
        horizon=1200,
        ignore_done=False,
        hard_reset=False,
        camera_names=("deskview", "robot0_eye_in_hand"),
        camera_heights=128,
        camera_widths=128,
        camera_depths=False,
        camera_segmentations=None,
        renderer="mjviewer",
        renderer_config=None,
        task_config=None,
        seed=None,
    ):
        cfg = dict(DEFAULT_TASK_CONFIG)
        cfg.update(task_config or {})
        self.cfg = cfg
        self.desk_size = np.array(cfg["desk_size"])
        self.desk_offset = np.array([0.0, 0.0, cfg["desk_top_z"]])
        self.use_object_obs = use_object_obs
        self._np_rng = np.random.default_rng(seed)
        # robosuite draws the robot's initial joint noise from NumPy's *global* RNG, so the env seed alone did not
        # make episodes reproducible (same seed gave force-in-range 94% vs 97%, measured 2026-12-13). A separate
        # generator re-seeds the global RNG at every reset, leaving the dirt/cloth sampling stream unchanged.
        self._init_noise_rng = np.random.default_rng([seed, 1]) if seed is not None else None

        # episode bookkeeping (filled in _reset_internal)
        self.dirt_xy = None
        self.dirt_alive = None
        self.grid_xy = None
        self.grid_hit = None
        self.pad_force = 0.0
        self.force_log = []

        super().__init__(
            robots=robots,
            env_configuration=env_configuration,
            controller_configs=controller_configs,
            base_types="default",
            gripper_types=gripper_types,
            initialization_noise=initialization_noise,
            use_camera_obs=use_camera_obs,
            has_renderer=has_renderer,
            has_offscreen_renderer=has_offscreen_renderer,
            render_camera=render_camera,
            render_collision_mesh=render_collision_mesh,
            render_visual_mesh=render_visual_mesh,
            render_gpu_device_id=render_gpu_device_id,
            control_freq=control_freq,
            lite_physics=lite_physics,
            horizon=horizon,
            ignore_done=ignore_done,
            hard_reset=hard_reset,
            camera_names=camera_names,
            camera_heights=camera_heights,
            camera_widths=camera_widths,
            camera_depths=camera_depths,
            camera_segmentations=camera_segmentations,
            renderer=renderer,
            renderer_config=renderer_config,
            seed=seed,
        )

    # ------------------------------------------------------------------ model
    def _load_model(self):
        super()._load_model()
        robot_model = self.robots[0].robot_model
        xpos = list(robot_model.base_xpos_offset["table"](self.desk_size[0]))
        if self.cfg["robot_base_x"] is not None:
            xpos[0] = self.cfg["robot_base_x"]
        xpos[2] += self.cfg["robot_base_dz"]
        robot_model.set_base_xpos(xpos)

        arena = TableArena(
            table_full_size=self.desk_size,
            table_friction=self.cfg["desk_friction"],
            table_offset=self.desk_offset,
        )
        arena.set_origin([0, 0, 0])
        # Top-down camera centred over the desk (the policy's main view). Image "up" is the desk front edge
        # in raw MuJoCo output; flip vertically for human viewing (robosuite images are upside down).
        # Fixed in the world (like a camera on the robot or ceiling), NOT relative to the desk: if it moved with
        # the desk, every desk height would look identical and the height test would leak nothing to measure.
        arena.set_camera(
            camera_name="deskview",
            pos=[0.0, 0.0, DESKVIEW_Z],
            quat=[0.7071068, 0.0, 0.0, 0.7071068],
            camera_attribs=dict(fovy="55"),
        )

        # Dirt discs: visual only (no collision). Positions are re-sampled at every reset.
        for i in range(self.cfg["n_dirt"]):
            arena.worldbody.append(
                new_geom(
                    name=f"dirt{i}",
                    type="cylinder",
                    size=[self.cfg["dirt_radius"], 0.0004],
                    pos=[0, 0, self.desk_offset[2] + 0.0005],
                    group=1,
                    rgba=[0.35, 0.22, 0.10, 1.0],
                    contype=0,
                    conaffinity=0,
                )
            )

        # Streak markers: a fixed pool of thin visual boxes, moved onto streaked cells (hidden when unused).
        r = self.cfg["grid_res"]
        for i in range(self.cfg["n_streak_vis"]):
            arena.worldbody.append(
                new_geom(
                    name=f"streak{i}",
                    type="box",
                    size=[0.75 * r, 0.75 * r, 0.0002],
                    pos=[0, 0, self.desk_offset[2] + 0.0003],
                    group=1,
                    rgba=[0.40, 0.40, 0.46, 0.0],
                    contype=0,
                    conaffinity=0,
                )
            )

        self.cloth = MujocoXMLObject(
            os.path.join(ASSET_DIR, "cloth.xml"),
            name="cloth",
            joints=[dict(type="free", damping="0.0005")],
            obj_type="all",
            duplicate_collision_geoms=True,  # visual copies; robosuite hides group-0 collision geoms in renders
        )

        self.model = ManipulationTask(
            mujoco_arena=arena,
            mujoco_robots=[robot.robot_model for robot in self.robots],
            mujoco_objects=[self.cloth],
        )

        if self.cfg["weld_grasp"]:
            hand = self.robots[0].gripper["right"].root_body
            weld = ET.Element(
                "weld",
                attrib=dict(
                    name="cloth_grasp_weld",
                    body1=hand,
                    body2=self.cloth.root_body,
                    active="false",
                    solref="0.01 1",
                    solimp="0.95 0.99 0.001",
                ),
            )
            self.model.equality.append(weld)

    def _setup_references(self):
        super()._setup_references()
        m = self.sim.model
        self.cloth_body_id = m.body_name2id(self.cloth.root_body)
        self.pad_geom_id = m.geom_name2id("cloth_pad")
        self.ridge_geom_id = m.geom_name2id("cloth_ridge")
        self.desk_geom_id = m.geom_name2id("table_collision")
        self.corner_site_ids = [m.site_name2id(f"cloth_c{i}") for i in range(1, 5)]
        self.grasp_site_id = m.site_name2id("cloth_grasp")
        self.dirt_geom_ids = np.array([m.geom_name2id(f"dirt{i}") for i in range(self.cfg["n_dirt"])])
        self.streak_geom_ids = np.array([m.geom_name2id(f"streak{i}") for i in range(self.cfg["n_streak_vis"])])
        g = self.robots[0].gripper["right"]
        self.hand_body_id = m.body_name2id(g.root_body)
        self.finger_geom_ids = {
            m.geom_name2id(n)
            for n in m.geom_names
            if n and n.startswith(g.naming_prefix) and "finger" in n and "collision" in n
        }
        self.weld_id = -1
        if self.cfg["weld_grasp"]:
            self.weld_id = mujoco.mj_name2id(m._model, mujoco.mjtObj.mjOBJ_EQUALITY, "cloth_grasp_weld")

    # ------------------------------------------------------------- observables
    def _setup_observables(self):
        observables = super()._setup_observables()
        if not self.use_object_obs:
            return observables
        modality = "object"

        @sensor(modality=modality)
        def cloth_pos(obs_cache):
            return np.array(self.sim.data.body_xpos[self.cloth_body_id])

        @sensor(modality=modality)
        def cloth_quat(obs_cache):
            return convert_quat(np.array(self.sim.data.body_xquat[self.cloth_body_id]), to="xyzw")

        @sensor(modality=modality)
        def pad_force(obs_cache):
            return np.array([self.pad_force])

        @sensor(modality=modality)
        def dirt_remaining(obs_cache):
            return np.array([self.dirt_alive.mean() if self.dirt_alive is not None else 1.0])

        @sensor(modality=modality)
        def coverage(obs_cache):
            return np.array([self.grid_hit.mean() if self.grid_hit is not None else 0.0])

        @sensor(modality=modality)
        def progress(obs_cache):
            return self.progress_features()

        for s in [cloth_pos, cloth_quat, pad_force, dirt_remaining, coverage, progress]:
            observables[s.__name__] = Observable(name=s.__name__, sensor=s, sampling_rate=self.control_freq)
        return observables

    # ------------------------------------------------------------------ reset
    def _reset_internal(self):
        if getattr(self, "_init_noise_rng", None) is not None:
            np.random.seed(int(self._init_noise_rng.integers(0, 2**31 - 1)))
        super()._reset_internal()
        rng = self._np_rng
        hx, hy = self.desk_size[0] / 2, self.desk_size[1] / 2
        mg = self.cfg["dirt_margin"]

        # dirt: a few random smudge clusters plus scattered specks
        n = self.cfg["n_dirt"]
        n_cluster = int(0.7 * n)
        centers = np.column_stack([rng.uniform(-hx + mg, hx - mg, 4), rng.uniform(-hy + mg, hy - mg, 4)])
        cl = centers[rng.integers(0, 4, n_cluster)] + rng.normal(0, 0.05, (n_cluster, 2))
        n_sc = n - n_cluster
        sc = np.column_stack([rng.uniform(-hx + mg, hx - mg, n_sc), rng.uniform(-hy + mg, hy - mg, n_sc)])
        xy = np.vstack([cl, sc])
        xy[:, 0] = np.clip(xy[:, 0], -hx + mg, hx - mg)
        xy[:, 1] = np.clip(xy[:, 1], -hy + mg, hy - mg)
        self.dirt_xy = xy
        self.dirt_alive = np.ones(n, dtype=bool)
        for k, gid in enumerate(self.dirt_geom_ids):
            self.sim.model.geom_pos[gid][:2] = xy[k]
            self.sim.model.geom_rgba[gid][3] = 1.0

        # coverage grid (cell centres)
        r = self.cfg["grid_res"]
        gx = np.arange(-hx + r / 2, hx, r)
        gy = np.arange(-hy + r / 2, hy, r)
        X, Y = np.meshgrid(gx, gy, indexing="ij")
        self.grid_xy = np.column_stack([X.ravel(), Y.ravel()])
        self.grid_hit = np.zeros(len(self.grid_xy), dtype=bool)
        self.streak = np.zeros(len(self.grid_xy), dtype=bool)
        self.cloth_load = 0
        self.t95_steps = None  # control steps until dirt removed first reached 95%
        self._prev_pad_xy = None
        self._streak_vis_dirty = True

        # cloth pose
        cx = rng.uniform(*self.cfg["cloth_x_range"])
        cy = rng.uniform(*self.cfg["cloth_y_range"])
        yaw = rng.uniform(*self.cfg["cloth_yaw_range"])
        z = self.desk_offset[2] + CLOTH_REST_DZ
        quat_wxyz = np.array([np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)])
        self.sim.data.set_joint_qpos(self.cloth.joints[0], np.concatenate([[cx, cy, z], quat_wxyz]))
        self.sim.forward()

        self.pad_force = 0.0
        self.force_log = []
        self._refresh_streak_vis()
        self.grasp_attached = False
        if self.cfg["weld_grasp"]:
            self.sim.data._data.eq_active[self.weld_id] = 0

    # --------------------------------------------------------------- wiping
    def _pad_desk_normal_force(self) -> float:
        """Sum of normal contact forces between the cloth pad and the desk top (N)."""
        m, d = self.sim.model._model, self.sim.data._data
        f6 = np.zeros(6)
        total = 0.0
        for i in range(d.ncon):
            c = d.contact[i]
            pair = {c.geom1, c.geom2}
            if self.pad_geom_id in pair and self.desk_geom_id in pair:
                mujoco.mj_contactForce(m, d, i, f6)
                total += abs(f6[0])
        return total

    def _pad_footprint(self):
        """Bottom-face corners (4x2, CCW) and the cos of the pad tilt."""
        corners = np.array([self.sim.data.site_xpos[s] for s in self.corner_site_ids])
        R = np.array(self.sim.data.body_xmat[self.cloth_body_id]).reshape(3, 3)
        return corners[:, :2], R[2, 2]

    @staticmethod
    def _in_quad(pts, quad):
        """Boolean mask of pts (N,2) inside convex quad (4,2), either winding."""
        signs = []
        for i in range(4):
            a, b = quad[i], quad[(i + 1) % 4]
            signs.append((b[0] - a[0]) * (pts[:, 1] - a[1]) - (b[1] - a[1]) * (pts[:, 0] - a[0]))
        s = np.stack(signs, 1)
        return np.all(s >= 0, 1) | np.all(s <= 0, 1)

    def _update_wipe(self):
        self.pad_force = self._pad_desk_normal_force()
        self.force_log.append(self.pad_force)
        quad, flat_cos = self._pad_footprint()
        centre = quad.mean(axis=0)
        prev, self._prev_pad_xy = self._prev_pad_xy, centre
        good = self.pad_force >= self.cfg["wipe_force_min"] and flat_cos >= self.cfg["flat_cos_min"]
        n_new = 0
        under = None
        if good:
            under = self._in_quad(self.grid_xy, quad)
            self.grid_hit |= under
            newly = self.dirt_alive & self._in_quad(self.dirt_xy, quad)
            if newly.any():
                self.dirt_alive[newly] = False
                self.sim.model.geom_rgba[self.dirt_geom_ids[newly], 3] = 0.0
                n_new = int(newly.sum())
                self.cloth_load += n_new
                if self.t95_steps is None and self.dirt_alive.mean() <= 0.05:
                    self.t95_steps = len(self.force_log)
        if self.cfg["streaks"] and self.pad_force >= self.cfg["streak_contact_min"]:
            self._update_streaks(quad, centre, prev, good, under)
        return n_new

    def _update_streaks(self, quad, centre, prev, good, under):
        """DESIGN D11. Called only while the pad touches the desk."""
        saturated = self.cloth_load > self.cfg["load_cap"]
        if good and not saturated:
            if under.any() and self.streak[under].any():
                self.streak[under] = False
                self._streak_vis_dirty = True
            return
        if prev is None:
            return
        v = centre - prev
        speed = float(np.linalg.norm(v))
        if speed < self.cfg["streak_min_speed"]:
            return
        u = v / speed
        if under is None:
            under = self._in_quad(self.grid_xy, quad)
        s_cells = (self.grid_xy - centre) @ u
        s_edge = float(np.min((quad - centre) @ u))  # trailing edge position along the motion direction
        trailing = under & (s_cells <= s_edge + self.cfg["trailing_width"])
        if trailing.any() and not self.streak[trailing].all():
            self.streak |= trailing
            self._streak_vis_dirty = True

    def _refresh_streak_vis(self):
        """Move the visual pool onto streaked cells, spread evenly over all of them when there are more streaked
        cells than markers (so the picture shows where streaks are, not just the first few hundred); hide the rest."""
        ids = self.streak_geom_ids
        cells = np.flatnonzero(self.streak)
        if len(cells) > len(ids):
            cells = cells[np.linspace(0, len(cells) - 1, len(ids)).astype(int)]
        k = len(cells)
        if k:
            self.sim.model.geom_pos[ids[:k], 0] = self.grid_xy[cells, 0]
            self.sim.model.geom_pos[ids[:k], 1] = self.grid_xy[cells, 1]
            self.sim.model.geom_pos[ids[:k], 2] = self.desk_offset[2] + 0.0003
            self.sim.model.geom_rgba[ids[:k], 3] = 0.85
        self.sim.model.geom_rgba[ids[k:], 3] = 0.0
        self._streak_vis_dirty = False

    def _fingers_on_ridge(self) -> int:
        """Number of distinct finger geoms (of the 2 fingers) touching the cloth ridge."""
        d = self.sim.data._data
        touching = set()
        for i in range(d.ncon):
            c = d.contact[i]
            if c.geom1 == self.ridge_geom_id and c.geom2 in self.finger_geom_ids:
                touching.add(c.geom2)
            elif c.geom2 == self.ridge_geom_id and c.geom1 in self.finger_geom_ids:
                touching.add(c.geom1)
        names = {self.sim.model.geom_id2name(g) for g in touching}
        return int(any("finger1" in n for n in names)) + int(any("finger2" in n for n in names))

    def _update_weld(self, gripper_cmd: float):
        if self.weld_id < 0:
            return
        m, d = self.sim.model._model, self.sim.data._data
        if not self.grasp_attached and gripper_cmd > 0 and self._fingers_on_ridge() == 2:
            # lock the current relative pose: relpos = R1^T (p2 - p1), relquat = q1^-1 * q2 (anchor = 0)
            p1, p2 = d.xpos[self.hand_body_id], d.xpos[self.cloth_body_id]
            q1, q2 = d.xquat[self.hand_body_id], d.xquat[self.cloth_body_id]
            R1 = d.xmat[self.hand_body_id].reshape(3, 3)
            q1inv = np.zeros(4)
            mujoco.mju_negQuat(q1inv, q1)
            rq = np.zeros(4)
            mujoco.mju_mulQuat(rq, q1inv, q2)
            m.eq_data[self.weld_id, 0:3] = 0.0
            m.eq_data[self.weld_id, 3:6] = R1.T @ (p2 - p1)
            m.eq_data[self.weld_id, 6:10] = rq
            m.eq_data[self.weld_id, 10] = 1.0
            d.eq_active[self.weld_id] = 1
            self.grasp_attached = True
        elif self.grasp_attached and gripper_cmd < 0:
            d.eq_active[self.weld_id] = 0
            self.grasp_attached = False

    def _pre_action(self, action, policy_step=False):
        super()._pre_action(action, policy_step)
        if policy_step:
            self._update_weld(float(action[-1]))

    def _post_action(self, action):
        self._n_wiped_this_step = self._update_wipe()
        if self._streak_vis_dirty:
            self._refresh_streak_vis()
        return super()._post_action(action)

    # ---------------------------------------------------------- reward/metrics
    def reward(self, action=None):
        return float(getattr(self, "_n_wiped_this_step", 0)) / self.cfg["n_dirt"]

    def metrics(self) -> dict:
        f = np.array(self.force_log) if self.force_log else np.zeros(1)
        lo, hi = self.cfg["force_ok_range"]
        in_contact = f >= self.cfg["wipe_force_min"]
        ok = (f[in_contact] >= lo) & (f[in_contact] <= hi)
        return dict(
            dirt_removed=float(1.0 - self.dirt_alive.mean()),
            coverage=float(self.grid_hit.mean()),
            force_in_range=float(ok.mean()) if in_contact.any() else 0.0,
            force_max=float(f.max()),
            time_s=len(self.force_log) / self.control_freq,
            # Time until 95% of the dirt was gone (None if never). Fair across policies: a learned policy has no
            # "done" and always runs the full horizon, so time_s alone is meaningless for it.
            t95_s=None if self.t95_steps is None else self.t95_steps / self.control_freq,
            streak_frac=float(self.streak.mean()),
            cloth_load=int(self.cloth_load),
        )

    def progress_features(self) -> np.ndarray:
        """10 numbers a real robot could know from its own clock, kinematics and force sensing (DESIGN D13):
        elapsed fraction of the 60 s budget, fraction of the desk pressed so far, and the pressed fraction in 8 desk
        regions (4 bands from back to front x 2 halves left/right). No dirt, cloth pose or desk height."""
        t = len(self.force_log) / self.horizon if self.force_log is not None else 0.0
        if self.grid_hit is None:
            return np.zeros(10)
        nx, ny = (np.round(self.desk_size[:2] / self.cfg["grid_res"])).astype(int)
        g = self.grid_hit.reshape(nx, ny).astype(float)  # [x: front->back, y: right->left]
        regions = g.reshape(4, nx // 4, 2, ny // 2).mean(axis=(1, 3)).ravel()
        return np.concatenate([[t, g.mean()], regions])

    def _check_success(self):
        return bool(self.dirt_alive is not None and self.dirt_alive.mean() <= 0.05)

    # --------------------------------------------------------------- helpers
    @property
    def desk_top_z(self) -> float:
        return float(self.desk_offset[2])

    def robot_base_pos(self) -> np.ndarray:
        rid = self.sim.model.body_name2id(self.robots[0].robot_model.root_body)
        return np.array(self.sim.data.body_xpos[rid])

    def robot_base_xy(self) -> np.ndarray:
        return self.robot_base_pos()[:2]

    def eef_pos(self) -> np.ndarray:
        return np.array(self.sim.data.site_xpos[self.robots[0].eef_site_id["right"]])

    def cloth_grasp_pos(self) -> np.ndarray:
        return np.array(self.sim.data.site_xpos[self.grasp_site_id])

    def cloth_yaw(self) -> float:
        R = np.array(self.sim.data.body_xmat[self.cloth_body_id]).reshape(3, 3)
        return float(np.arctan2(R[1, 0], R[0, 0]))
