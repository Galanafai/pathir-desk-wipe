"""Record scripted-baseline demos into a local LeRobotDataset, with DART-style noise injection.

For a fraction of episodes, Gaussian noise is added to the *executed* position action, but the *clean* expert
action is what gets recorded as the label. The learned policy then sees off-nominal states paired with the
correct recovery action (this is what keeps behavior cloning from drifting).

Usage:
    MUJOCO_GL=egl python scripts/record_demos.py --n-episodes 150 --out data/deskwipe
    MUJOCO_GL=egl python scripts/record_demos.py --n-episodes 2 --out /tmp/dw_smoke   # smoke test
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402
from robosuite.controllers import load_composite_controller_config  # noqa: E402

from deskwipe.env import DeskWipe  # noqa: E402
from deskwipe.lerobot_io import FPS, TASK, env_kwargs, features, obs_to_frame  # noqa: E402
from deskwipe.rooms import room  # noqa: E402
from deskwipe.scripted import ScriptedWiper  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-episodes", type=int, default=150)
    ap.add_argument("--out", type=str, default="data/deskwipe")
    ap.add_argument("--repo-id", type=str, default="local/deskwipe")
    ap.add_argument("--seed0", type=int, default=1000, help="episode i uses env seed seed0 + i")
    ap.add_argument("--noise-frac", type=float, default=0.5, help="fraction of episodes with DART noise")
    ap.add_argument("--noise-std", type=float, default=0.10, help="std of noise on normalized x,y actions")
    ap.add_argument("--min-dirt", type=float, default=0.85, help="drop episodes the expert itself fails")
    ap.add_argument("--images", action="store_true", help="store PNG frames instead of videos (debugging)")
    ap.add_argument("--rooms", default="random", help="room sampler (deskwipe/rooms.py); demos use random rooms")
    ap.add_argument("--max-steps", type=int, default=None, help="cap steps per episode (smoke tests only)")
    ap.add_argument(
        "--hold-after-done",
        action="store_true",
        help="keep recording until the 60 s horizon after the script finishes, holding still (ACT v2): the learned "
        "policy always runs 60 s, so it should see what to do once the desk is done",
    )
    args = ap.parse_args()

    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    ds = LeRobotDataset.create(
        repo_id=args.repo_id,
        fps=FPS,
        features=features(use_videos=not args.images),
        root=out,
        robot_type="panda",
        use_videos=not args.images,
    )
    ctrl = load_composite_controller_config(controller="BASIC", robot="Panda")
    rng = np.random.default_rng(args.seed0)
    log = []
    kept = 0
    for i in range(args.n_episodes):
        seed = args.seed0 + i
        env = DeskWipe(controller_configs=ctrl, seed=seed, task_config=room(args.rooms, seed), **env_kwargs())
        obs = env.reset()
        pol = ScriptedWiper()
        pol.reset(env)
        noisy = rng.random() < args.noise_frac
        t0, steps = time.time(), 0
        while (not pol.done or args.hold_after_done) and steps < (args.max_steps or env.horizon):
            a = pol.act(env)
            frame = obs_to_frame(obs)
            frame["action"] = a.astype(np.float32)
            frame["task"] = TASK
            ds.add_frame(frame)
            a_exec = a.copy()
            if noisy and not pol.done:
                a_exec[:2] += rng.normal(0, args.noise_std, 2)  # x,y only: z noise causes force spikes
            obs, _, done, _ = env.step(np.clip(a_exec, -1, 1))
            steps += 1
            if done:
                break
        m = env.metrics()
        m.update(seed=seed, noisy=noisy, steps=steps, wall_s=round(time.time() - t0, 1), room=room(args.rooms, seed))
        if m["dirt_removed"] >= args.min_dirt:
            ds.save_episode()
            kept += 1
            m["kept"] = True
        else:
            ds.clear_episode_buffer()
            m["kept"] = False
        log.append(m)
        env.close()
        print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items()}), flush=True)
    ds.finalize()
    (out / "record_log.jsonl").write_text("".join(json.dumps(m) + "\n" for m in log))
    print(f"kept {kept}/{args.n_episodes} episodes -> {out}")


if __name__ == "__main__":
    main()
