# Verified stack

Everything here was installed and run together on 2026-12-11 in a headless Linux container (Python 3.12,
2 vCPU, no GPU). Numbers are measured, not quoted from docs. If you change a pin, rerun section 6.

## 1. Versions

| Package | Version | Why this one |
|---|---|---|
| Python | 3.12 | lerobot 0.7.1 requires >= 3.12 |
| robosuite | **1.5.1** | 1.5.2 pins `mink==0.0.5`, which needs `numpy<2`; lerobot 0.7.1 needs `numpy>=2` |
| mujoco | **3.3.7** | 4.x: robosuite XML fails (`unrecognized attribute: 'solmix'`). 3.10 and 3.17 fail inside robosuite (`mj_fullM(): incompatible function arguments`, `AssertionError`) |
| mink | **1.1.0** | Newest mink that accepts mujoco 3.3.7 and numpy 2. Unused at runtime (only robosuite's whole-body IK uses it) but robosuite requires it |
| lerobot | 0.7.1 `[dataset,training,diffusion]` | Bare `lerobot` cannot import `lerobot.datasets` (needs `datasets`). `diffusion` extra brings `diffusers` |
| numpy | 2.5.5 | resolved |
| torch / torchvision | 2.15.0 / 0.29.2 | resolved by lerobot |
| huggingface-hub | 1.33.0 | `diffusers` downgrades it from 2.x; `uv pip check` still passes |
| imageio, imageio-ffmpeg | 2.38.2, 0.8.2 | mp4 writing in eval |

`uv pip check` reports "All installed packages are compatible" with this set.

## 2. Install

```bash
uv venv -p 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
export MUJOCO_GL=egl
make test
```

On the RunPod GPU container: same commands. EGL works with or without a GPU (verified CPU-only here).

## 3. Gotchas found during verification (each one cost time once)

1. **robosuite 1.5.2 + lerobot 0.7.1 cannot be co-installed** (numpy conflict via mink). Use 1.5.1.
2. **mujoco resolves to 4.x by default** and robosuite breaks. Pin 3.3.7.
3. **Panda default "down" orientation is yaw = pi/2 in `down_rot()`**, not 0. Assuming 0 made the wrist
   twist 90 degrees and some reach targets fail.
4. **Fingers close along the tool x axis** (world y at default yaw). Assuming y made the fingers land on the
   ends of the cloth ridge (seen in contact positions at y = -0.451 and -0.351, the ridge's two ends).
5. **robosuite renders collision geoms invisibly.** `MujocoXMLObject(..., duplicate_collision_geoms=True)`
   is needed or the cloth does not appear in camera images.
6. **robosuite squeezes 1-element observables to 0-d arrays** (`pad_force`). `np.concatenate` fails without
   `np.atleast_1d`.
7. **robosuite camera images are vertically flipped.** Flip with `[::-1]` before saving or training.
8. **ACT and Diffusion download ImageNet ResNet-18 weights** from `download.pytorch.org` at train start. In a
   sandbox that blocks it, pass `--policy.pretrained_backbone_weights=null` (and for Diffusion also
   `--policy.use_group_norm=true`). On RunPod, keep the default.
9. **`lerobot-train` 0.7.1 has no `--eval_freq`**. With no `--env` it simply doesn't evaluate. We evaluate
   with our own `scripts/eval_policy.py`.
10. **Normalization lives in processor files, not the model.** Checkpoints contain
    `policy_preprocessor*.safetensors/json` and `policy_postprocessor*`. Load with
    `make_pre_post_processors(policy_cfg=cfg, pretrained_path=path, ...)`. Skipping them gives
    garbage actions with no error.
11. **Force spikes from fixed press depth.** See DESIGN D6. Use the force loop.
12. **MuJoCo friction uses the max of the two geoms.** A slippery pad on a 0.6-friction desk still slides at
    0.6. Desk friction is 0.3 in the default config.
13. **z noise in DART demos causes 160 N spikes.** Noise is on x and y only.
14. **`checkpoints/last`** is a symlink to the newest checkpoint dir. Safe to use in commands.
15. **MuJoCo never generates contacts between two fixed bodies** (robot mount and desk are both welded to the
    world). So "no contacts" does not prove no overlap. Use `mujoco.mj_geomDistance` instead. The stock robosuite
    pedestal overlaps the desk front edge by 2 cm at base_x -0.44 (found 2026-12-13; visual only).
16. **OSC lags far behind a moving target in contact**: median 16 cm at a 0.30 m/s carrot. Path-following code
    must gate on tracking error at corners, or it silently cuts them (DESIGN D12).
17. **Panda joint-limit trap at the far corners**: once q2 hits +1.76 with the elbow straight, OSC cannot pull
    the arm back out. Keep targets within `max_reach` (0.77 m from the base). Changing posture targets did not help.
18. **robosuite's robot init noise uses NumPy's global RNG**, not the env seed. Same seed gave force-in-range 94%
    vs 97% on reruns. `DeskWipe` now re-seeds the global RNG from its own seed at every reset (tested).
19. **A RunPod PyTorch pod may lack the EGL loader** (seen 2026-12-14, RTX 3090, driver 595): `import mujoco`
    fails with "PyOpenGL found no EGL library". `apt-get install -y libegl1 libgl1` fixes it; the NVIDIA EGL
    vendor file is already there. apt installs are lost when the pod stops.
20. **In a container `nproc` shows the host's cores** (256 on a 32 vCPU pod), and `nproc` also obeys
    `OMP_NUM_THREADS`. For `runpod_pipeline.sh`, set `SHARDS=16 MAX_JOBS=16 OMP_NUM_THREADS=2` explicitly.

21. **ffmpeg rounds video sizes up to a multiple of 16** (`--video-size 540` gives 544 x 544 frames). Harmless;
    `make_video.py` resizes anyway.
22. **ACT v2 changed the state to 20-D.** The v1 checkpoint can only be run from commit `149d5bb` (CLAUDE.md).
    `scripts/runpod_v2.sh` was smoke-tested end to end on CPU on 2026-12-14 (demos with hold-after-done, merge,
    training, validation pick, room evals with and without ensembling, v1 vs v2 tables, HD render, video).
23. **A learned-policy episode does not reproduce across CPU and GPU.** Seed 0 on desk 0.86 gave v1 8% / v2 92% dirt
    on the pod's GPU and 53% / 35% on CPU (2026-12-14): tiny numeric differences change the trajectory. Scripted
    episodes are unaffected. Render video clips for learned policies on the same device as the eval, and judge
    policies on the 20-desk averages, not single episodes. Running a checkpoint offline also needs
    `pretrained_backbone_weights: null` in its config.json (the weights are in model.safetensors anyway).

## 4. Measured numbers

### Contact force readout
Cloth resting on the desk: `pad_force` = 1.572 N; cloth mass 0.160 kg x 9.81 = 1.57 N. (Unit test.)

### Reach (eef position error after a goto, eef 4.5 cm above the desk, base at -0.40, default yaw)
Front and middle rows reach within 0.5 cm across the full width, except near the base at y = 0. Back row
corners (x = 0.27, y = +/-0.57) end ~5 cm short. At the default base (-0.46) the back corners end 16 to 20 cm
short.

### Scripted baseline (20x20 pad, base -0.44, weld grasp, after M1 and M2, seeds 0 to 19, reproducible)
| Metric | Mean |
|---|---|
| Dirt removed | 97.7% |
| Coverage | 95.6% |
| Desk left streaked | 0.13% |
| Force in range (2 to 30 N, in contact) | 94.7% |
| Peak force | ~77 N (mean of per-episode peaks; transients at corners) |
| Time per desk | 46.4 s |
| Success (>= 95% dirt, <= 1% streaked, 95% reached in <= 60 s) | 16/20 |

The M1 numbers in DESIGN D12 (92.7% force in range etc.) were measured before seeding was fixed; they are one
noisy sample of the same setup.

Before M1 (8 seeds, 1 to 8): dirt 95.6%, coverage 91.8%, force in range 95.6%, ~40 s.

### Speed (2 vCPU, no GPU)
- Scripted episode, no rendering: ~6 to 10 s wall time for 800 steps.
- Recording a demo with two 96x96 cameras + video encoding: ~150 s per episode. 150 demos would take ~6 h on
  this box. On RunPod use parallel shards (section 5).
- ACT training on CPU: ~0.7 s per step at batch 4 (52M params). Diffusion: ~3.3 s per step (278M params).
  Train on GPU only.

## 5. Parallel demo recording and merging (verified 2026-12-13)

Run N shards with disjoint seeds into separate roots, then merge. Verified here with 2 shards x 2 short episodes:
the merged dataset had 4 episodes and 480 frames (exactly the sum), 10-D state, both cameras, and ACT trained on it.

```bash
N=12; EP=13   # shards x episodes per shard ~ 150
for i in $(seq 0 $((N-1))); do
  MUJOCO_GL=egl python scripts/record_demos.py --n-episodes $EP --seed0 $((1000 + i*1000)) \
      --out data/shard$i --repo-id local/deskwipe_shard$i > data/shard$i.log 2>&1 &
done; wait
IDS=$(python -c "print(','.join(f'\"local/deskwipe_shard{i}\"' for i in range($N)))")
ROOTS=$(python -c "print(','.join(f'\"data/shard{i}\"' for i in range($N)))")
lerobot-edit-dataset --operation.type=merge --operation.repo_ids="[$IDS]" --operation.roots="[$ROOTS]" \
    --new_repo_id=local/deskwipe --new_root=data/deskwipe
```

`scripts/runpod_pipeline.sh` does exactly this (see docs/RUNPOD.md). Seeds 1000 + i*1000 keep shards disjoint
from each other and from eval seeds (0 to 59) as long as EP < 1000.

## 6. Re-verification checklist (after any pin change)

1. `uv pip check` passes.
2. `make test` passes (6 tests).
3. `python scripts/record_demos.py --n-episodes 2 --out /tmp/dw_smoke` writes `meta/`, `data/`, `videos/`.
4. `lerobot-train ... --dataset.root=/tmp/dw_smoke --policy.type=act --steps=10` ends with "End of training".
5. Same with `--policy.type=diffusion`.
6. `python scripts/eval_policy.py --policy <ckpt>/pretrained_model --seeds 0 --max-steps 40 --device cpu`
   prints a SUMMARY line.
All six passed on 2026-12-11, and again on 2026-12-13 after the 10-D state change (plus: fresh clone from GitHub
installs and passes `make test`; 2 shards merge correctly; `scripts/runpod_pipeline.sh` completes end to end on CPU
with tiny settings).
7. The default torch wheel is `2.15.0+cu132` (CUDA 13.2): on the GPU box, `torch.cuda.is_available()` must be True
   (driver >= 580). The pipeline's preflight checks this and stops otherwise.
