#!/bin/bash
#SBATCH -J lunar_preprocess
#SBATCH -p shared
#SBATCH -A engr
#SBATCH -t 02:00:00
#SBATCH -c 4
#SBATCH --mem=16G
#SBATCH -o slurm/logs/preprocess_%j.out
#SBATCH -e slurm/logs/preprocess_%j.err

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
cd "${SLURM_SUBMIT_DIR:?submit with: sbatch slurm/preprocess.slurm}"

echo "=== node: $(hostname)  date: $(date) ==="
source environment/activate_gpu.sh

# Precondition: dataset has already been fetched by slurm/fetch.slurm.
if [ ! -f data/raw/.complete ]; then
  echo "ERROR: data/raw/.complete missing -- run sbatch slurm/fetch.slurm first." >&2
  exit 2
fi

# Build TFRecord shards + manifests + norm stats.
python -m src.preprocess --config configs/train.yaml

echo "--- processed layout ---"
ls -la data/processed/{train,val,test} 2>/dev/null
echo "--- manifests ---"
ls -la data/manifests/ 2>/dev/null
cat data/manifests/norm_stats.json 2>/dev/null || true

echo "=== DONE: $(date) ==="
