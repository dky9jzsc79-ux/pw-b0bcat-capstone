#!/bin/bash
#SBATCH -J lunar_fetch
#SBATCH -p shared
#SBATCH -A engr
#SBATCH -t 00:30:00
#SBATCH -c 2
#SBATCH --mem=4G
#SBATCH -o slurm/logs/fetch_%j.out
#SBATCH -e slurm/logs/fetch_%j.err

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
cd "${SLURM_SUBMIT_DIR:?submit with: sbatch slurm/fetch.slurm}"

echo "=== node: $(hostname)  date: $(date) ==="
source environment/activate_gpu.sh

# Kaggle download (idempotent via data/raw/.complete marker)
python -m src.fetch_data --out data/raw

# Snapshot real_moon_images for qualitative eval (no network, just copy)
if [ -d data/raw/real_moon_images ]; then
  mkdir -p data/processed/real
  cp -n data/raw/real_moon_images/*.{png,jpg,jpeg} data/processed/real/ 2>/dev/null || true
  echo "real_moon_images snapshot count: $(ls data/processed/real | wc -l)"
fi

echo "--- raw layout ---"
ls -la data/raw/ | head -30
du -sh data/raw/

echo "=== DONE: $(date) ==="
