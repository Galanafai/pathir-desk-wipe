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

        for s in [cloth_pos, cloth_quat, pad_force, dirt_remaining, coverage]:
            observables[s.__name__] = Observable(name=s.__name__, sensor=s, sampling_rate=self.control_freq)
        return observables

    # ------------------------------------------------------------------ reset
    def _reset_internal(self):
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

        # cloth pose
        cx = rng.uniform(*self.cfg["cloth_x_range"])
        cy = rng.uniform(*self.cfg["cloth_y_range"])
        yaw = rng.uniform(*self.cfg["cloth_yaw_range"])
        z = self.desk_offset[2] + 0.0065
        quat_wxyz = np.array([np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)])
        self.sim.data.set_joint_qpos(self.cloth.joints[0], np.concatenate([[cx, cy, z], quat_wxyz]))
        self.sim.forward()

        self.pad_force = 0.0
        self.force_log = []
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
        if self.pad_force < self.cfg["wipe_force_min"] or flat_cos < self.cfg["flat_cos_min"]:
            return 0
        self.grid_hit |= self._in_quad(self.grid_xy, quad)
        newly = self.dirt_alive & self._in_quad(self.dirt_xy, quad)
        if newly.any():
            self.dirt_alive[newly] = False
            self.sim.model.geom_rgba[self.dirt_geom_ids[newly], 3] = 0.0
        return int(newly.sum())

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
        )

    def _check_success(self):
        return bool(self.dirt_alive is not None and self.dirt_alive.mean() <= 0.05)

    # --------------------------------------------------------------- helpers
    @property
    def desk_top_z(self) -> float:
        return float(self.desk_offset[2])

    def robot_base_xy(self) -> np.ndarray:
        rid = self.sim.model.body_name2id(self.robots[0].robot_model.root_body)
        return np.array(self.sim.data.body_xpos[rid][:2])

    def eef_pos(self) -> np.ndarray:
        return np.array(self.sim.data.site_xpos[self.robots[0].eef_site_id["right"]])

    def cloth_grasp_pos(self) -> np.ndarray:
        return np.array(self.sim.data.site_xpos[self.grasp_site_id])

    def cloth_yaw(self) -> float:
        R = np.array(self.sim.data.body_xmat[self.cloth_body_id]).reshape(3, 3)
        return float(np.arctan2(R[1, 0], R[0, 0]))
