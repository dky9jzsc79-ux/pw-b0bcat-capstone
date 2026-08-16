#!/bin/bash
#SBATCH -J lunar_eval
#SBATCH -p gpu1
#SBATCH -A engr
#SBATCH --gres=gpu:1
#SBATCH -t 01:00:00
#SBATCH -c 4
#SBATCH --mem=16G
#SBATCH --exclude=gpu1-004
#SBATCH -o slurm/logs/evaluate_%j.out
#SBATCH -e slurm/logs/evaluate_%j.err

# ---------------------------------------------------------------------------
# CLUSTER-SPECIFIC SETTINGS -- review before first run on a new cluster.
#   -p (partition), -A (account), and any --exclude below were set for the
#   Texas State LEAP cluster. They will not transfer as-is; check `sinfo` for
#   partition names and your own account code.
# Submit from the optical-segmentation/ directory:  sbatch slurm/<job>.slurm
# Log paths and the cd below resolve against SLURM_SUBMIT_DIR, so no absolute
# paths are baked in.
# ---------------------------------------------------------------------------

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?submit with: sbatch slurm/evaluate.slurm}"

echo "=== node: $(hostname)  date: $(date) ==="
source environment/activate_gpu.sh

python -m src.evaluate --config configs/train.yaml
python -m src.infer    --config configs/train.yaml

echo "=== DONE: $(date) ==="
