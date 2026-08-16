# Optical Rock Segmentation (U-Net)

A 4-stage U-Net (7.77 M params) that segments large rocks from rendered lunar
terrain imagery, trained on the *Artificial Lunar Rocky Landscape Dataset*
(Pessia & Jamieson).

Originally submitted as the EE 4323 (Digital Image Processing) final project
by Mason Smith; folded into this repository as a companion study to the radar
pipeline. The full write-up is in
[`Final_Report_masonsmith.pdf`](Final_Report_masonsmith.pdf).

---

## How this relates to the radar pipeline

**It is a parallel investigation, not a component.** Nothing in the main
pipeline imports from here, and nothing here imports from the pipeline.

The root [README](../README.md) explains that mmWave radar was chosen
*because* the Lunar South Pole's low sun angle casts shadows that defeat
cameras — the radar path deliberately avoids GPUs and neural nets to hold an
80 ms real-time budget on a Raspberry Pi. This project asks the opposite
question: given dense optical imagery and no latency constraint, how well can
a CNN find the same hazards?

The two therefore differ on every axis:

| | Radar pipeline | This project |
|---|---|---|
| Sensor | IWR6843 mmWave, sparse point cloud | Rendered RGB imagery |
| Compute | CPU, real-time, Raspberry Pi 5 | GPU, offline batch, SLURM cluster |
| Budget | 80 ms/frame (ADR-011) | Hours per training run |
| Method | DBSCAN + geometric classification | Supervised U-Net segmentation |
| Output | Tracked 3D bounding boxes | Per-pixel binary mask |

See [ADR-024](../adr/ADR-024_Optical_Segmentation_Companion_Study.md) for why
it lives here and what the next team might do with it.

---

## ⚠️ Do not install this into the radar venv

TensorFlow and Open3D do not coexist comfortably — they disagree on NumPy and
protobuf versions, and resolving it tends to break both. This subproject keeps
its own environment under [`environment/`](environment/), and the root
`requirements.txt` is unrelated to it.

```bash
conda env create -f environment/environment.yml
conda activate tf-gpu
# or, without conda:
# pip install -r environment/requirements.txt
```

`environment/activate_gpu.sh` is what the SLURM jobs source; it loads the
cluster modules and activates the env.

---

## Data

`src/fetch_data.py` pulls the dataset from Kaggle and **requires your own API
token** at `~/.kaggle/kaggle.json` (`chmod 600`). No credentials are stored in
this repository — you must supply your own.

The dataset itself is not vendored here, only the fetch script. Raw images,
TFRecords, checkpoints, and generated figures are all gitignored; the pipeline
regenerates them.

---

## Pipeline

Four stages, scripted for SLURM but each runnable as plain Python. Run them in
order from *this* directory:

| # | Stage | SLURM | Direct |
|---|---|---|---|
| 1 | Fetch | `sbatch slurm/fetch.slurm` | `python -m src.fetch_data --out data/raw` |
| 2 | Preprocess | `sbatch slurm/preprocess.slurm` | `python -m src.preprocess --config configs/train.yaml` |
| 3 | Train | `sbatch slurm/train.slurm` | `python -m src.train --config configs/train.yaml` |
| 4 | Evaluate | `sbatch slurm/evaluate.slurm` | `python -m src.evaluate --config configs/train.yaml` |

**Preprocess** pairs renders with ground-truth masks, extracts the binary
large-rock channel (blue, `mask_channel: 2`), drops the 773 anomalous IDs
listed in `configs/train.yaml`, and writes TFRecords for an 80/10/10 split.

**Train** runs 60 epochs at 256×256 with mixed precision under a
`0.5·BCE + 0.5·(1−Dice)` loss, checkpointing best validation Dice.

**Evaluate** loads the best checkpoint, computes test metrics, sweeps the
decision threshold over `[0.30, 0.70]`, and writes a pixel-wise confusion
matrix. `python -m src.infer` produces qualitative overlays.

---

## Running on a different cluster

The SLURM scripts were written for the Texas State LEAP cluster and will not
transfer unchanged. Each carries a header block listing what to check; the
short version:

- `#SBATCH -p` — partitions `gpu1`, `gpu2`, and `shared` are site-specific. Run
  `sinfo` to find yours.
- `#SBATCH -A engr` — replace with your own account code.
- `#SBATCH --exclude=gpu1-004` in `train.slurm` — a node that was misbehaving
  in 2026; drop it unless you hit the same thing.

Paths are no longer hardcoded: logs resolve to `slurm/logs/` and each job
`cd`s to `$SLURM_SUBMIT_DIR`, so submit from this directory and everything
lands in the right place. The `.out` logs from the original runs are kept in
[`slurm/logs/`](slurm/logs/) as a reference for what a healthy run looks like.

---

## Layout

```text
configs/train.yaml     mask channel, splits, hyperparameters, exclusion lists
environment/           conda + pip specs, cluster activation script
slurm/                 the four jobs, plus logs/ from the original runs
src/
  fetch_data.py        Kaggle fetch
  preprocess.py        pair renders + masks, split, write TFRecords
  data_pipeline.py     tf.data input pipelines
  model.py             4-stage U-Net (7.77 M params)
  losses.py            0.5*BCE + 0.5*(1-Dice)
  metrics.py           Dice, BinaryMeanIoU, precision, recall
  train.py             training entry point (mixed precision)
  evaluate.py          test metrics, threshold sweep, confusion matrix
  infer.py             qualitative overlays
  utils/{io,viz}.py    checkpoint/config IO and plotting helpers
```

The random seed is fixed in `configs/train.yaml`, so the split is reproducible.
All five exclusion lists are enabled by default — the dataset author recommends
this for rock-segmentation tasks, and `shadow_IDs` and `top200_largerocks_IDs`
in particular are called out as unreliable supervision.
