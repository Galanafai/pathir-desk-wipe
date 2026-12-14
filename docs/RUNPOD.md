# Running the GPU part on RunPod

One script does everything: `scripts/runpod_pipeline.sh` (preflight, tests, demos in parallel shards, merge,
ACT training, room evals in parallel, comparison tables, commit and push of `results/`). It skips stages whose
output exists, so after any failure you fix the cause and run it again.

The whole script was smoke-tested on CPU on 2026-12-13 with tiny settings (see its header). It has **not** run on
a GPU yet, so times below are estimates.

## 1. Human steps (about 10 minutes)

1. **Create the pod.** RTX 3090 (24 GB) with **at least 12 vCPUs** (16 is typical for that card on RunPod).
   PyTorch template. Disks: **Volume disk 60 GB** (mounted at /workspace, survives stopping the pod) and container
   disk 30 GB (wiped on every stop). In the pod picker's CUDA filter, choose **13.x**: the default torch wheel is a
   CUDA 13.2 build and needs NVIDIA driver >= 580. On an older host torch can't see the GPU.
2. **Open a terminal** on the pod (web terminal or SSH).
3. **Give the pod push access to the repo.** Easiest: `apt-get install -y gh` (or see cli.github.com), then
   `gh auth login` (pick HTTPS, log in with a one-time code from your phone or laptop) and `gh auth setup-git`.
   Alternative: a fine-grained personal access token limited to `Galanafai/pathir-desk-wipe` with Contents
   read/write.
4. **Clone and install Claude Code** (everything project-related lives in /workspace so a stop doesn't break it;
   uv would otherwise put its Python under /root on the container disk and the venv would break after a stop):
   ```bash
   echo 'export UV_PYTHON_INSTALL_DIR=/workspace/.uv/python UV_CACHE_DIR=/workspace/.uv/cache' >> ~/.bashrc
   source ~/.bashrc
   cd /workspace && git clone https://github.com/Galanafai/pathir-desk-wipe.git && cd pathir-desk-wipe
   curl -fsSL https://claude.ai/install.sh | bash      # then open a new shell; `claude --version` should work
   claude                                              # logs in on first use
   ```
5. **Paste the prompt below** into Claude Code. Then you can leave. When it's done, stop the pod (billing is per
   second). A stopped pod keeps /workspace (dataset, checkpoints, venv) but loses the container disk, so after a
   restart re-run the `~/.bashrc` line above, `gh auth login`, and the Claude Code install. Terminating deletes
   /workspace too.

## 2. Prompt for Claude Code on the pod

```
Read CLAUDE.md and docs/RUNPOD.md, then run the GPU part of the project on this pod.

1. Install: pip install uv, then `make install`, then `source .venv/bin/activate`.
2. Run `bash scripts/runpod_pipeline.sh` in the background with output to results/logs/run.out, and check on it
   every ~10 minutes (tail results/logs/pipeline.log). Defaults are right for this pod; don't change EPISODES,
   STEPS or ROOM_SEEDS unless a stage fails for a reason that requires it.
3. If the GPU preflight fails, stop and tell me what nvidia-smi and torch report. Don't train on CPU.
4. If a stage fails, read its log, fix only what's needed, and re-run the script (finished stages are skipped).
   If you change code, run `make test` first and commit the fix with a message saying why.
5. When it finishes, check that results/comparison_rooms.md has privileged, nominal and act columns for all 5 room
   settings, then make sure results/ is committed and pushed (the script does this with PUSH=1).
6. Add one row per room setting to the Results log in docs/MILESTONES.md (ACT numbers, seeds 0-19, commit hash),
   mark M4 and M5 done, commit and push.
7. Report: the comparison table, total wall time per stage, and anything that went wrong.

Do not commit data/ or outputs/ (datasets and checkpoints are large and git-ignored). Do not push anything to the
Hugging Face Hub. Do not change pinned versions.
```

## 3. What comes back, and where

Everything Claude needs to write up the results goes into `results/` and is pushed to GitHub (~10 MB):

| Path | What |
|---|---|
| `results/comparison_rooms.md` | One table per room setting: privileged script, nominal script, ACT |
| `results/rooms/<setting>/<policy>/summary.json`, `episodes.jsonl` | Per-episode metrics (dirt, coverage, streaks, force, t95) and the room for each seed |
| `results/rooms/<setting>/<policy>/seed*.mp4` | 1 to 2 short videos per policy and setting (96 px, top view + wrist view) |
| `results/demos/record_log.jsonl` | Every recorded demo: metrics, room, noisy or not, kept or dropped |
| `results/logs/` | pipeline.log (stage times), train_act.log (loss curve) |

Not pushed: `data/` (the dataset) and `outputs/` (checkpoints, ~200 MB each). They stay on the pod's disk. If you
want the trained model later, keep the pod's volume or copy `outputs/train/act_deskwipe/checkpoints/last/` off it.

Then tell Claude (in the claude.ai chat where this repo was set up) that results are pushed. It pulls the repo and
writes the comparison, video captions and the half page.

## 4. Expected time and cost (estimates, not measured on GPU)

| Stage | Estimate on a 16 vCPU / RTX 3090 pod |
|---|---|
| Install + tests | 5 min |
| 150 demos, 15 shards | 40 to 60 min (measured 220 s per episode on a 2-core box; per-core speed on the pod unknown) |
| ACT, 40k steps, batch 32 | 1 to 2 h |
| Room evals (5 settings x 20 seeds x 3 policies, parallel) | 30 to 60 min |
| **Total** | **about 2.5 to 4 h, roughly $1.50 to $2 at $0.50/h** |

## 5. Knobs and troubleshooting

| Problem | Fix |
|---|---|
| Preflight: torch can't see the GPU | Host driver too old for the CUDA 13.2 wheel. New pod with the CUDA 13.x filter. (Reinstalling torch for the host's CUDA from download.pytorch.org may work but is untested here.) |
| MuJoCo rendering fails (EGL errors) in tests or recording | Untested on RunPod: the container may lack NVIDIA's EGL library. Try `apt-get install -y libegl1 libgl1`; if it still fails, `apt-get install -y libosmesa6` and run with `MUJOCO_GL=osmesa` (slower, CPU rendering). Note what worked in VERIFIED_STACK. |
| Processes killed / evals fail with no traceback | Out of memory. Lower `MAX_JOBS` (default: min(cores, free RAM / 2.5 GB)). |
| Fewer than ~120 demos kept | Check `results/demos/record_log.jsonl` for which rooms fail; see DESIGN D12 for the reach limits. |
| ACT never grasps in eval | VERIFIED_STACK 3.10 (processor files) and the image flip in `lerobot_io.py`; then try `n_action_steps=10`. |
| Want a quicker first pass | `EPISODES=60 STEPS=20000 ROOM_SEEDS=0-9 bash scripts/runpod_pipeline.sh` |

Env vars: `EPISODES` (150), `SHARDS` (auto), `STEPS` (40000), `ROOM_SEEDS` (0-19), `DEVICE` (cuda), `BACKBONE`
(ImageNet ResNet-18), `MAX_JOBS` (auto), `PUSH` (1).
