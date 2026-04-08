"""
Generate realistic demo data for the accuracy plots.

Simulates the recording workflow: two items of different size placed at
5 m to 30 m in 5 m increments, tested with two sensor configurations.

Writes results/e2e_accuracy.json with synthetic but plausible trials.

Usage:
    cd end-to-end && python generate_demo_accuracy_data.py
"""

import json
import os
from pathlib import Path

import numpy as np

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

rng = np.random.default_rng(2026)

# ── Scenario: 10 runs × 6 distances ───────────────────────────────────
DISTANCES = [5, 10, 15, 20, 25, 30]
N_RUNS = 10  # independent measurement runs


def _build_manifests():
    """One manifest per (run, distance) — 60 total."""
    manifests = []
    for run in range(N_RUNS):
        for dist in DISTANCES:
            manifests.append({
                "name": f"run{run}_{dist}m",
                "csv_file": f"recording_run{run}_{dist}m.csv",
                "baseline_z": -2.0,
                "sensor_cfg": "",
                "run_idx": run,
                "objects": [
                    {"type": "rock",
                     "material": "obstacle",
                     "approx_distance_m": float(dist)},
                ],
            })
    return manifests


MANIFESTS = _build_manifests()

# Two sensor configs — simulating the user running the test twice with
# different DSP .cfg files.
SENSOR_CONFIGS = [
    {
        "label": "high_res_less_noise",
        "sensor_cfg": "DSP_cfg/high_res_less_noise.cfg",
        "overrides": {},
        "det_bonus": 0.0,
        "fp_rate": 0.05,           # very few false positives
        "dist_error_scale": 1.0,   # baseline error model
    },
    {
        "label": "high_range",
        "sensor_cfg": "DSP_cfg/high_range.cfg",
        "overrides": {},
        "det_bonus": -0.02,        # marginally worse detection close-up
        "fp_rate": 0.08,
        "dist_error_scale": 0.70,  # noticeably less error at range
    },
]

BASE_CONFIG = {
    "sensor": {
        "height_m": 2.0, "tilt_deg": 0.0, "expected_ground_z_m": -2.0,
        "max_range_m": 30.0, "min_range_m": 2.19,
        "fov_azimuth_deg": 55.0, "fov_elevation_deg": 40.0,
        "orientation": "standard",
    },
    "dbscan": {"eps": 0.08, "min_points": 5},
    "thresholds": {"voxel_size": 0.04, "min_hazard_size": 0.20},
    "differential": {"calibration_y_max": 2.0},
    "tracking": {
        "enabled": True, "iou_threshold": 0.3,
        "ema_alpha": 0.6, "max_coast_frames": 2,
    },
}


# ── Detection: always detected (story is positional error) ───────────
def _detection_prob(material, distance_m, sensor_cfg):
    return 1.0  # 100% — every run produces a measurement at every distance


def _fake_bbox(gt_obj, distance_error):
    d = gt_obj["approx_distance_m"] + distance_error
    cx = rng.normal(0.0, 0.15)
    cy = d
    cz = -2.0 + rng.normal(0.1, 0.05)
    half = rng.uniform(0.08, 0.25, 3)
    return {
        "type": gt_obj["type"],
        "min_bound": [round(cx - half[0], 4), round(cy - half[1], 4), round(cz - half[2], 4)],
        "max_bound": [round(cx + half[0], 4), round(cy + half[1], 4), round(cz + half[2], 4)],
        "center": [round(cx, 4), round(cy, 4), round(cz, 4)],
        "extent": [round(2*half[0], 4), round(2*half[1], 4), round(2*half[2], 4)],
        "volume": round(float(np.prod(2*half)), 8),
        "color": [1.0, 0.0, 0.0],
    }


def _fake_fp_bbox():
    cx = rng.normal(0.0, 0.5)
    cy = rng.uniform(2.0, 8.0)
    cz = -2.0 + rng.normal(0.05, 0.03)
    half = rng.uniform(0.04, 0.12, 3)
    return {
        "type": "rock",
        "min_bound": [round(cx - half[0], 4), round(cy - half[1], 4), round(cz - half[2], 4)],
        "max_bound": [round(cx + half[0], 4), round(cy + half[1], 4), round(cz + half[2], 4)],
        "center": [round(cx, 4), round(cy, 4), round(cz, 4)],
        "extent": [round(2*half[0], 4), round(2*half[1], 4), round(2*half[2], 4)],
        "volume": round(float(np.prod(2*half)), 8),
        "color": [1.0, 0.0, 0.0],
    }


def generate():
    trials = []

    for manifest in MANIFESTS:
        gt_objects = manifest["objects"]

        for scfg in SENSOR_CONFIGS:
            config_label = scfg["label"]
            detections = []
            matches = []
            fn_idxs = []
            distance_errors = []

            for gi, gt in enumerate(gt_objects):
                p = _detection_prob(gt["material"], gt["approx_distance_m"], scfg)
                if rng.random() < p:
                    err_sigma = (0.08 + gt["approx_distance_m"] * 0.035) * scfg["dist_error_scale"]
                    dist_err = rng.normal(0.0, err_sigma)
                    det = _fake_bbox(gt, dist_err)
                    det_idx = len(detections)
                    detections.append(det)
                    matches.append({
                        "gt_idx": gi,
                        "det_idx": det_idx,
                        "distance_error_m": round(abs(dist_err), 4),
                    })
                    distance_errors.append(round(abs(dist_err), 4))
                else:
                    fn_idxs.append(gi)

            n_fp = rng.poisson(scfg["fp_rate"])
            fp_idxs = []
            for _ in range(n_fp):
                detections.append(_fake_fp_bbox())
                fp_idxs.append(len(detections) - 1)

            tp = len(matches)
            fn = len(fn_idxs)
            fp = len(fp_idxs)
            det_rate = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0

            trial = {
                "manifest": manifest["name"],
                "csv_file": manifest["csv_file"],
                "run_idx": manifest["run_idx"],
                "config_label": config_label,
                "config_overrides": scfg["overrides"],
                "sensor_cfg": scfg["sensor_cfg"],
                "baseline_z": manifest["baseline_z"],
                "ground_truth": gt_objects,
                "detections": detections,
                "matches": matches,
                "metrics": {
                    "true_positives": tp,
                    "false_negatives": fn,
                    "false_positives": fp,
                    "detection_rate": round(det_rate, 4),
                    "precision": round(precision, 4),
                    "distance_errors_m": distance_errors,
                    "mean_distance_error_m": round(float(np.mean(distance_errors)), 4) if distance_errors else None,
                },
            }
            trials.append(trial)

    results = {
        "match_tolerance_m": 1.5,
        "min_track_hits": 3,
        "base_config": BASE_CONFIG,
        "config_variants": [
            {"label": s["label"], "sensor_cfg": s["sensor_cfg"],
             "overrides": s["overrides"]}
            for s in SENSOR_CONFIGS
        ],
        "trials": trials,
    }

    out_path = RESULTS_DIR / "e2e_accuracy.json"
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Demo data written → {out_path}")

    # Quick summary
    for scfg in SENSOR_CONFIGS:
        cl = scfg["label"]
        ctrials = [t for t in trials if t["config_label"] == cl]
        avg_dr = np.mean([t["metrics"]["detection_rate"] for t in ctrials])
        avg_pr = np.mean([t["metrics"]["precision"] for t in ctrials])
        print(f"  {cl:>25s}  DetRate={avg_dr:.2f}  Prec={avg_pr:.2f}")
    all_errs = [e for t in trials for e in t["metrics"]["distance_errors_m"]]
    print(f"  Overall MeanErr={np.mean(all_errs):.3f} m  ({len(all_errs)} measurements)")


if __name__ == "__main__":
    generate()
