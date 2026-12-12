# All targets assume the venv is active and a headless-safe GL backend.
export MUJOCO_GL ?= egl
EPISODES ?= 150
SEEDS ?= 0-49
DEVICE ?= cuda
# Set to "null" only where download.pytorch.org is blocked (e.g. some sandboxes). Default keeps ImageNet weights.
BACKBONE ?= ResNet18_Weights.IMAGENET1K_V1

.PHONY: install test test-fast baseline demos train-act train-dp eval-act eval-dp compare clean

install:
	uv venv -p 3.12 .venv && . .venv/bin/activate && uv pip install -e ".[dev]"

test:
	pytest -q

test-fast:
	pytest -q -m "not slow"

baseline:
	python scripts/eval_policy.py --policy scripted --seeds $(SEEDS) --out results/scripted

demos:
	python scripts/record_demos.py --n-episodes $(EPISODES) --out data/deskwipe

train-act:
	lerobot-train --dataset.repo_id=local/deskwipe --dataset.root=data/deskwipe \
	  --policy.type=act --policy.device=$(DEVICE) --policy.push_to_hub=false \
	  --policy.pretrained_backbone_weights=$(BACKBONE) \
	  --policy.chunk_size=50 --policy.n_action_steps=25 \
	  --batch_size=32 --steps=40000 --save_freq=10000 --log_freq=200 --num_workers=4 \
	  --output_dir=outputs/train/act_deskwipe --job_name=act_deskwipe

train-dp:
	lerobot-train --dataset.repo_id=local/deskwipe --dataset.root=data/deskwipe \
	  --policy.type=diffusion --policy.device=$(DEVICE) --policy.push_to_hub=false \
	  --policy.pretrained_backbone_weights=$(BACKBONE) \
	  --batch_size=32 --steps=60000 --save_freq=10000 --log_freq=200 --num_workers=4 \
	  --output_dir=outputs/train/dp_deskwipe --job_name=dp_deskwipe

eval-act:
	python scripts/eval_policy.py --policy outputs/train/act_deskwipe/checkpoints/last/pretrained_model \
	  --seeds $(SEEDS) --device $(DEVICE) --out results/act

eval-dp:
	python scripts/eval_policy.py --policy outputs/train/dp_deskwipe/checkpoints/last/pretrained_model \
	  --seeds $(SEEDS) --device $(DEVICE) --out results/diffusion

compare:
	python scripts/compare.py results/scripted results/act results/diffusion | tee results/comparison.md

clean:
	rm -rf results outputs
