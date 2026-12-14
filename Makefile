# All targets assume the venv is active and a headless-safe GL backend.
export MUJOCO_GL ?= egl
EPISODES ?= 150
SEEDS ?= 0-49
DEVICE ?= cuda
# Set to "null" only where download.pytorch.org is blocked (e.g. some sandboxes). Default keeps ImageNet weights.
BACKBONE ?= ResNet18_Weights.IMAGENET1K_V1

.PHONY: install test test-fast baseline demos train-act train-dp eval-act eval-dp eval-rooms compare-rooms compare clean

ROOMS ?= nominal random random+cloth_left random+desk_074 random+desk_086
ROOM_SEEDS ?= 0-19
ACT_CKPT ?= outputs/train/act_deskwipe/checkpoints/last/pretrained_model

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

# Johannis's comparison (DESIGN D10): privileged script, nominal script and ACT in every room setting.
# Skips ACT if no checkpoint exists. Learned-policy evals render cameras, so they are the slow part.
eval-rooms:
	@for R in $(ROOMS); do \
	  D=$$(echo $$R | tr '+' '_'); \
	  python scripts/eval_policy.py --policy scripted --wipe-params '{"perception": "privileged"}' \
	    --rooms $$R --seeds $(ROOM_SEEDS) --video 1 --out results/rooms/$$D/privileged; \
	  python scripts/eval_policy.py --policy scripted --wipe-params '{"perception": "nominal"}' \
	    --rooms $$R --seeds $(ROOM_SEEDS) --video 1 --out results/rooms/$$D/nominal; \
	  if [ -d "$(ACT_CKPT)" ]; then \
	    python scripts/eval_policy.py --policy $(ACT_CKPT) --rooms $$R --seeds $(ROOM_SEEDS) --video 2 \
	      --device $(DEVICE) --out results/rooms/$$D/act; \
	  fi; \
	done

compare-rooms:
	@for D in results/rooms/*; do echo "### $$(basename $$D)"; \
	  python scripts/compare.py $$D/privileged $$D/nominal $$( [ -d $$D/act ] && echo $$D/act ); echo; \
	done | tee results/comparison_rooms.md

clean:
	rm -rf results outputs
