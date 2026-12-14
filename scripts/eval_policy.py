"""Evaluate the scripted baseline or a trained LeRobot policy on DeskWipe, on a fixed set of seeds.

Writes one JSON line per episode plus a summary, and optionally an mp4 per episode.

Usage:
    # scripted baseline
    MUJOCO_GL=egl python scripts/eval_policy.py --policy scripted --seeds 0-49 --out results/scripted
    # trained policy (ACT or Diffusion; type is read from the checkpoint's config.json)
    MUJOCO_GL=egl python scripts/eval_policy.py \
        --policy outputs/train/act_deskwipe/checkpoints/last/pretrained_model --seeds 0-49 --out results/act
    # robustness: shifted desk height, heavier dirt
    ... --task-config '{"desk_top_z": 0.78, "n_dirt": 250}'

Eval seeds (0-49 by default) never overlap the recording seeds (1000+), so this is held-out.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from robosuite.controllers import load_composite_controller_config  # noqa: E402

from deskwipe.env import DeskWipe  # noqa: E402
from deskwipe.lerobot_io import CAMERAS, TASK, env_kwargs, obs_to_frame  # noqa: E402
from deskwipe.rooms import room  # noqa: E402
from deskwipe.scripted import ScriptedWiper, WipeParams  # noqa: E402

SUCCESS_DIRT = 0.95
SUCCESS_TIME = 60.0
SUCCESS_STREAK = 0.01  # Johannis: streaks left behind are the failure that matters (DESIGN D11)


def parse_seeds(s: str) -> list[int]:
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def load_learned(path: str, device: str, temporal_ensemble: float | None = None):
    import torch
    from lerobot.configs.policies import PreTrainedConfig
    from lerobot.policies import make_pre_post_processors
    from lerobot.policies.factory import get_policy_class
    from lerobot.policies.utils import prepare_observation_for_inference

    cfg = PreTrainedConfig.from_pretrained(path)
    cfg.device = device
    if temporal_ensemble is not None:  # ACT only: query every step and average overlapping chunks (ACT paper: 0.01)
        cfg.temporal_ensemble_coeff = temporal_ensemble
        cfg.n_action_steps = 1
    policy = get_policy_class(cfg.type).from_pretrained(path, config=cfg)
    policy.to(device).eval()
    pre, post = make_pre_post_processors(
        policy_cfg=cfg, pretrained_path=path, preprocessor_overrides={"device_processor": {"device": device}}
    )

    class Learned:
        def reset(self, env):
            policy.reset()

        def act(self, env, obs):
            frame = obs_to_frame(obs)
            batch = prepare_observation_for_inference(frame, torch.device(device), task=TASK, robot_type="panda")
            batch = pre(batch)
            with torch.inference_mode():
                a = policy.select_action(batch)
            a = post(a)
            return np.asarray(a.squeeze(0).cpu().numpy(), dtype=np.float64)

        done = False

    return Learned()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", default="scripted", help="'scripted' or a pretrained_model directory")
    ap.add_argument("--seeds", default="0-49")
    ap.add_argument("--out", default="results/scripted")
    ap.add_argument("--video", type=int, default=3, help="save mp4 for the first N episodes (0 = none)")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--task-config", default="{}", help="JSON overrides for DeskWipe task_config")
    ap.add_argument("--max-steps", type=int, default=None, help="cap steps per episode (smoke tests only)")
    ap.add_argument("--wipe-params", default="{}", help="JSON overrides for the scripted policy's WipeParams")
    ap.add_argument(
        "--temporal-ensemble", type=float, default=None, help="ACT only: temporal ensembling coefficient (0.01)"
    )
    ap.add_argument(
        "--video-size",
        type=int,
        default=0,
        help="if > 0, videos come from a separate NxN render of the deskview camera (for presentation). The policy "
        "still sees its normal 96 px images; extra renders don't change the episode (checked 2026-12-14)",
    )
    ap.add_argument("--rooms", default="nominal", help="'nominal', 'random', or 'random+<ood>' (see deskwipe/rooms.py)")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    learned = args.policy != "scripted"
    if learned:
        import torch

        if args.device == "cuda" and not torch.cuda.is_available():
            args.device = "mps" if torch.backends.mps.is_available() else "cpu"
        agent = load_learned(args.policy, args.device, args.temporal_ensemble)
    ctrl = load_composite_controller_config(controller="BASIC", robot="Panda")
    task_cfg = json.loads(args.task_config)

    rows = []
    for k, seed in enumerate(parse_seeds(args.seeds)):
        want_video = k < args.video
        kw = env_kwargs() if (learned or want_video) else {}
        ep_cfg = room(args.rooms, seed)
        ep_cfg.update(task_cfg)
        env = DeskWipe(controller_configs=ctrl, seed=seed, task_config=ep_cfg, **kw)
        obs = env.reset()
        pol = agent if learned else ScriptedWiper(WipeParams(**json.loads(args.wipe_params)))
        pol.reset(env)
        frames = []
        t0 = time.time()
        for _ in range(args.max_steps or env.horizon):
            a = pol.act(env, obs) if learned else pol.act(env)
            obs, _, done, _ = env.step(np.clip(a, -1, 1))
            if want_video and args.video_size > 0:
                s = args.video_size
                frames.append(np.ascontiguousarray(env.sim.render(width=s, height=s, camera_name="deskview")[::-1]))
            elif want_video:
                frames.append(np.concatenate([obs[f"{c}_image"][::-1] for c in CAMERAS], axis=1))
            if done or (not learned and pol.done):
                break
        m = env.metrics()
        m["success"] = bool(
            m["dirt_removed"] >= SUCCESS_DIRT
            and m["t95_s"] is not None
            and m["t95_s"] <= SUCCESS_TIME
            and m["streak_frac"] <= SUCCESS_STREAK
        )
        m.update(seed=seed, wall_s=round(time.time() - t0, 1), room=ep_cfg)
        rows.append(m)
        print(json.dumps({kk: (round(v, 3) if isinstance(v, float) else v) for kk, v in m.items()}), flush=True)
        if want_video and frames:
            import imageio

            name = f"seed{seed}_hd.mp4" if args.video_size > 0 else f"seed{seed}.mp4"
            imageio.mimsave(out / name, frames, fps=env.control_freq, quality=8)
        env.close()

    keys = ["dirt_removed", "coverage", "streak_frac", "force_in_range", "force_max", "time_s", "success"]
    summary = {kk: float(np.mean([r[kk] for r in rows])) for kk in keys}
    t95 = [r["t95_s"] for r in rows if r["t95_s"] is not None]
    summary["reached_95"] = len(t95) / len(rows)
    summary["t95_s"] = float(np.median(t95)) if t95 else None
    summary.update(
        n=len(rows),
        policy=args.policy,
        rooms=args.rooms,
        temporal_ensemble=args.temporal_ensemble,
        task_config=task_cfg,
        wipe_params=json.loads(args.wipe_params),
    )
    (out / "episodes.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print("SUMMARY", json.dumps(summary))


if __name__ == "__main__":
    main()
