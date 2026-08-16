#!/bin/bash
#SBATCH -J lunar_train
#SBATCH -p gpu1
#SBATCH -A engr
#SBATCH --gres=gpu:1
#SBATCH -t 08:00:00
#SBATCH -c 4
#SBATCH --mem=32G
#SBATCH --exclude=gpu1-004
#SBATCH -o slurm/logs/train_%j.out
#SBATCH -e slurm/logs/train_%j.err

# ---------------------------------------------------------------------------
# CLUSTER-SPECIFIC SETTINGS -- review before first run on a new cluster.
#   -p (partition), -A (account), and any --exclude below were set for the
#   Texas State LEAP cluster. They will not transfer as-is; check `sinfo` for
#   partition names and your own account code.
# Submit from the optical-segmentation/ directory:  sbatch slurm/<job>.slurm
# Log paths and the cd below resolve against SLURM_SUBMIT_DIR, so no absolute
# paths are baked in.
# ---------------------------------------------------------------------------
# Fallback partition if gpu1 queue is saturated: change "-p gpu1" -> "-p gpu2".

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?submit with: sbatch slurm/train.slurm}"

echo "=== node: $(hostname)  date: $(date) ==="
nvidia-smi || true
source environment/activate_gpu.sh

python -m src.train --config configs/train.yaml --tag baseline

echo "=== DONE: $(date) ==="
