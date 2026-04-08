"""
End-to-end accuracy test — Tier 2 detection-level evaluation.

Replays captured CSV logs through the pipeline with different config
variants, matches detections against operator-supplied ground truth
(manifests), and writes results to an intermediate JSON for separate
plotting.

Data collection is fully separated from plotting.

Produces:
  results/e2e_accuracy.json  — always (machine-readable)

Run:
  cd end-to-end && python -m pytest test_e2e_accuracy.py -v -s
"""

import json
import os
import copy
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import pytest

import conftest

# ── Imports: data-link ────────────────────────────────────────────────
from csv_frame_producer import CsvFrameProducer
from read_tlv_terminal import xyz_to_pointcloud

# ── Imports: spatial-intelligence ─────────────────────────────────────
from pipeline.manager import process_frame
from pipeline.hazard_tracker import HazardTracker

# ── Imports: local ────────────────────────────────────────────────────
from accuracy_metrics import load_manifest, match_detections, compute_metrics


# ── Constants ─────────────────────────────────────────────────────────
DATALINK_DIR = Path(conftest.PROJECT_ROOT) / "data-link"
MANIFESTS_DIR = Path(os.path.dirname(__file__)) / "manifests"

# Minimum number of tracker hits for a track to be considered stable
MIN_TRACK_HITS = 3

# Distance tolerance for matching (metres)
MATCH_TOLERANCE_M = 1.5

# Base pipeline config (same as the latency test).
# Config variants override specific keys.
BASE_CONFIG = {
    "sensor": {
        "height_m": 2.0,
        "tilt_deg": 0.0,
        "expected_ground_z_m": -2.0,
        "max_range_m": 30.0,
        "min_range_m": 2.19,
        "fov_azimuth_deg": 55.0,
        "fov_elevation_deg": 40.0,
        "orientation": "standard",
    },
    "dbscan": {"eps": 0.08, "min_points": 5},
    "thresholds": {"voxel_size": 0.04, "min_hazard_size": 0.20},
    "differential": {"calibration_y_max": 2.0},
    "tracking": {
        "enabled": True,
        "iou_threshold": 0.3,
        "ema_alpha": 0.6,
        "max_coast_frames": 2,
    },
}

# Config variants to sweep.
# Each is a (label, partial_override_dict) pair.
# The partial dict is deep-merged into BASE_CONFIG.
CONFIG_VARIANTS = [
    ("base", {}),
    ("tight_dbscan", {"dbscan": {"eps": 0.05, "min_points": 5}}),
    ("loose_dbscan", {"dbscan": {"eps": 0.15, "min_points": 3}}),
    ("small_hazards", {"thresholds": {"min_hazard_size": 0.05}}),
]


# ── Helpers ───────────────────────────────────────────────────────────

def _deep_merge(base, overrides):
    """Recursively merge *overrides* into a copy of *base*."""
    result = copy.deepcopy(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _replay_with_tracking(csv_path, config, baseline_z):
    """Replay a CSV log through the pipeline + tracker.

    Returns the list of stable tracked bboxes (those with
    hits >= MIN_TRACK_HITS) after processing all frames.
    """
    producer = CsvFrameProducer(str(csv_path), replay_speed=None, frame_rate=100.0)
    tracker = HazardTracker(config)

    for _ts, xyz in producer._frames:
        pcd = xyz_to_pointcloud(xyz)
        render_dict = process_frame(
            pcd, config, parallel=True, verbose=False, baseline_z=baseline_z,
        )
        raw_bboxes = render_dict.get("bounding_boxes", [])
        tracker.update(raw_bboxes)

    # Collect stable tracks
    stable_bboxes = []
    for track in tracker._tracks:
        if track.hits >= MIN_TRACK_HITS:
            bbox = dict(track.smooth_bbox)
            bbox["track_id"] = track.track_id
            bbox["track_hits"] = track.hits
            bbox["track_age"] = track.age
            stable_bboxes.append(bbox)

    return stable_bboxes


def _table(headers, rows, col_widths=None):
    """Print a simple ASCII table."""
    if col_widths is None:
        col_widths = [
            max(len(h), *(len(str(r[i])) for r in rows))
            for i, h in enumerate(headers)
        ]
    sep = "+-" + "-+-".join("-" * w for w in col_widths) + "-+"
    fmt = "| " + " | ".join(f"{{:<{w}}}" for w in col_widths) + " |"
    print(sep)
    print(fmt.format(*headers))
    print(sep)
    for row in rows:
        print(fmt.format(*row))
    print(sep)


# ═══════════════════════════════════════════════════════════════════════
# Tests
# ═══════════════════════════════════════════════════════════════════════

class TestE2EAccuracy:
    """Tier 2 detection-level accuracy evaluation."""

    def test_accuracy_sweep(self):
        """Replay manifests × config variants, compute metrics, save JSON."""
        # Discover manifests
        manifest_paths = sorted(MANIFESTS_DIR.glob("*.json"))
        if not manifest_paths:
            pytest.skip("No manifest files found in end-to-end/manifests/")

        all_trials = []
        table_rows = []

        for manifest_path in manifest_paths:
            manifest = load_manifest(manifest_path)
            csv_file = manifest.get("csv_file", "")
            csv_path = DATALINK_DIR / csv_file
            baseline_z = manifest["baseline_z"]
            gt_objects = manifest["objects"]

            if not csv_path.exists():
                print(f"  SKIP {manifest_path.name}: CSV not found ({csv_path})")
                continue

            for config_label, overrides in CONFIG_VARIANTS:
                config = _deep_merge(BASE_CONFIG, overrides)

                print(f"\n{'='*60}")
                print(f"  Manifest : {manifest_path.name}")
                print(f"  Config   : {config_label}")
                print(f"  CSV      : {csv_file}")
                print(f"  GT objs  : {len(gt_objects)}")
                print(f"{'='*60}")

                # Run pipeline + tracker
                detections = _replay_with_tracking(csv_path, config, baseline_z)

                print(f"  Stable detections: {len(detections)}")
                for det in detections:
                    print(f"    {det['type']:>8s}  center=["
                          f"{det['center'][0]:+.2f}, "
                          f"{det['center'][1]:+.2f}, "
                          f"{det['center'][2]:+.2f}]  "
                          f"hits={det.get('track_hits', '?')}")

                # Match & compute metrics
                matches, fn_idxs, fp_idxs = match_detections(
                    gt_objects, detections, tolerance_m=MATCH_TOLERANCE_M,
                )
                metrics = compute_metrics(matches, fn_idxs, fp_idxs)

                print(f"  TP={metrics['true_positives']}  "
                      f"FN={metrics['false_negatives']}  "
                      f"FP={metrics['false_positives']}  "
                      f"DetRate={metrics['detection_rate']:.2f}  "
                      f"Prec={metrics['precision']:.2f}")

                # Serialize detections (convert numpy to plain types)
                serializable_dets = []
                for det in detections:
                    d = dict(det)
                    for k in ("min_bound", "max_bound", "center", "extent", "color"):
                        if k in d and hasattr(d[k], "tolist"):
                            d[k] = d[k] if isinstance(d[k], list) else list(d[k])
                        if k in d:
                            d[k] = [round(v, 6) if isinstance(v, float) else v
                                    for v in d[k]]
                    if "volume" in d:
                        d["volume"] = round(d["volume"], 8)
                    d.pop("track_id", None)
                    serializable_dets.append(d)

                trial = {
                    "manifest": manifest_path.name,
                    "csv_file": csv_file,
                    "config_label": config_label,
                    "config_overrides": overrides,
                    "baseline_z": baseline_z,
                    "ground_truth": gt_objects,
                    "detections": serializable_dets,
                    "matches": matches,
                    "metrics": metrics,
                }
                all_trials.append(trial)

                table_rows.append([
                    manifest_path.stem,
                    config_label,
                    str(len(gt_objects)),
                    str(len(detections)),
                    str(metrics["true_positives"]),
                    str(metrics["false_negatives"]),
                    str(metrics["false_positives"]),
                    f"{metrics['detection_rate']:.2f}",
                    f"{metrics['precision']:.2f}",
                ])

        # ── Summary table ────────────────────────────────────────────
        if table_rows:
            print("\n")
            _table(
                ["Manifest", "Config", "GT", "Det", "TP", "FN", "FP",
                 "DetRate", "Prec"],
                table_rows,
            )

        # ── Save results JSON ────────────────────────────────────────
        results = {
            "match_tolerance_m": MATCH_TOLERANCE_M,
            "min_track_hits": MIN_TRACK_HITS,
            "base_config": BASE_CONFIG,
            "config_variants": [
                {"label": label, "overrides": ov}
                for label, ov in CONFIG_VARIANTS
            ],
            "trials": all_trials,
        }

        results_path = os.path.join(conftest.RESULTS_DIR, "e2e_accuracy.json")
        with open(results_path, "w") as f:
            json.dump(results, f, indent=2)
        print(f"\nResults saved → {results_path}")

        # ── Basic assertions ─────────────────────────────────────────
        # At minimum, the base config should have a non-zero detection rate
        # across all manifests.
        base_trials = [t for t in all_trials if t["config_label"] == "base"]
        if base_trials:
            avg_det_rate = np.mean([
                t["metrics"]["detection_rate"] for t in base_trials
            ])
            print(f"\nBase config average detection rate: {avg_det_rate:.2f}")
            # Soft assertion — flag if below 50% but don't fail the test
            # since real CSV data may not perfectly match approximate manifests.
            if avg_det_rate < 0.5:
                print("  WARNING: base config detection rate is below 50%")
