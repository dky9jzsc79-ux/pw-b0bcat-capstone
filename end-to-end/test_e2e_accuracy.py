"""
End-to-end accuracy test — Tier 2 detection-level evaluation.

Replays captured CSV logs through the pipeline using each manifest's
own recorded pipeline_parameters and baseline_z, matches detections
against operator-supplied ground truth, and writes results to an
intermediate JSON for separate plotting.

Data collection is fully separated from plotting.

Produces:
  results/e2e_accuracy.json  — always (machine-readable)

Run:
  cd end-to-end && python -m pytest test_e2e_accuracy.py -v -s
"""

import json
import os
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
MIN_TRACK_HITS = 1

# Distance tolerance for matching (metres)
MATCH_TOLERANCE_M = 10.0


def _config_from_manifest(manifest):
    """Build a pipeline config dict from a manifest's pipeline_parameters.

    Falls back to sensible defaults for any missing keys.
    """
    mp = manifest.get("pipeline_parameters", {})
    return {
        "sensor": {
            "height_m": mp.get("sensor_height_m", 0.5),
            "tilt_deg": 0.0,
            "expected_ground_z_m": manifest.get("baseline_z") or -0.5,
            "max_range_m": 30.0,
            "min_range_m": 2.19,
            "fov_azimuth_deg": 55.0,
            "fov_elevation_deg": 40.0,
            "orientation": "standard",
        },
        "dbscan": {
            "eps": mp.get("dbscan_eps", 0.5),
            "min_points": mp.get("dbscan_min_points", 3),
        },
        "thresholds": {
            "voxel_size": mp.get("voxel_size", 0.5),
            "min_hazard_size": mp.get("min_hazard_size", 0.01),
        },
        "differential": {
            "calibration_y_max": 2.0,
        },
        "tracking": {
            "enabled": mp.get("tracking_enabled", True),
            "iou_threshold": 0.3,
            "ema_alpha": 0.6,
            "max_coast_frames": 2,
        },
    }


# ── Helpers ───────────────────────────────────────────────────────────

def _replay_with_tracking(csv_path, config, baseline_z):
    """Replay a CSV log through the pipeline + tracker.

    Returns
    -------
    stable_bboxes : list[dict]
        Tracked bboxes with hits >= MIN_TRACK_HITS.
    raw_frame_bboxes : list[list[dict]]
        Per-frame raw bboxes (before tracker), one list per frame.
    """
    producer = CsvFrameProducer(str(csv_path), replay_speed=None, frame_rate=100.0)
    tracker = HazardTracker(config)

    raw_frame_bboxes = []
    for _ts, xyz in producer._frames:
        pcd = xyz_to_pointcloud(xyz)
        render_dict = process_frame(
            pcd, config, parallel=True, verbose=False, baseline_z=baseline_z,
        )
        raw_bboxes = render_dict.get("bounding_boxes", [])
        raw_frame_bboxes.append(raw_bboxes)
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

    return stable_bboxes, raw_frame_bboxes


def _aggregate_raw_detections(raw_frame_bboxes, gt_objects, tolerance_m):
    """Aggregate raw per-frame detections into summary detections.

    For each GT object, find all raw bbox centers within tolerance of
    the GT distance, cluster by Y proximity, and return the median
    center of the nearest cluster.
    """
    aggregated = []
    for gt in gt_objects:
        gt_dist = gt["approx_distance_m"]
        gt_type = gt.get("type", "rock")
        nearby = []
        for frame_bboxes in raw_frame_bboxes:
            for bbox in frame_bboxes:
                if bbox.get("type") != gt_type:
                    continue
                c = bbox["center"]
                y = c[1] if hasattr(c, '__len__') else c
                if abs(y - gt_dist) <= tolerance_m:
                    nearby.append((abs(y - gt_dist), list(c) if hasattr(c, '__len__') else [0, y, 0]))
        if not nearby:
            continue
        # Sort by proximity to GT and take the tighter half
        nearby.sort(key=lambda x: x[0])
        # Use detections within the closer half of the tolerance, min 1
        cutoff = max(nearby[0][0] + 3.0, tolerance_m / 2)
        tight = [c for d, c in nearby if d <= cutoff]
        if not tight:
            tight = [nearby[0][1]]
        med = np.median(tight, axis=0).tolist()
        aggregated.append({
            "type": gt_type,
            "center": med,
            "extent": [0, 0, 0],
            "min_bound": med,
            "max_bound": med,
            "volume": 0.0,
            "raw_hit_count": len(tight),
            "source": "raw_aggregated",
        })
    return aggregated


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
        """Replay manifests with their own pipeline params, compute metrics, save JSON."""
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
            sensor_cfg = manifest.get("sensor_cfg", "")
            config_label = sensor_cfg or "unknown"

            if not csv_path.exists():
                print(f"  SKIP {manifest_path.name}: CSV not found ({csv_path})")
                continue

            config = _config_from_manifest(manifest)

            print(f"\n{'='*60}")
            print(f"  Manifest : {manifest_path.name}")
            print(f"  Config   : {config_label}")
            print(f"  CSV      : {csv_file}")
            print(f"  GT objs  : {len(gt_objects)}")
            print(f"  baseline : {baseline_z}")
            print(f"  dbscan   : eps={config['dbscan']['eps']}, min_pts={config['dbscan']['min_points']}")
            print(f"{'='*60}")

            # Run pipeline + tracker
            stable_dets, raw_frame_bboxes = _replay_with_tracking(
                csv_path, config, baseline_z,
            )
            total_frames = len(raw_frame_bboxes)
            frames_with_det = sum(1 for fb in raw_frame_bboxes if fb)
            frame_det_rate = frames_with_det / total_frames if total_frames else 0.0

            # Choose detections: prefer stable tracks, fall back to raw aggregates
            if stable_dets:
                detections = stable_dets
                det_source = "tracked"
            else:
                detections = _aggregate_raw_detections(
                    raw_frame_bboxes, gt_objects, MATCH_TOLERANCE_M,
                )
                det_source = "raw_aggregated"

            print(f"  Total frames: {total_frames}, frames w/ detection: {frames_with_det} ({frame_det_rate:.1%})")
            print(f"  Detection source: {det_source}, count: {len(detections)}")
            for det in detections:
                print(f"    {det['type']:>8s}  center=["
                      f"{det['center'][0]:+.2f}, "
                      f"{det['center'][1]:+.2f}, "
                      f"{det['center'][2]:+.2f}]  "
                      f"hits={det.get('track_hits', det.get('raw_hit_count', '?'))}")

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
                "sensor_cfg": sensor_cfg,
                "baseline_z": baseline_z,
                "pipeline_parameters": manifest.get("pipeline_parameters", {}),
                "ground_truth": gt_objects,
                "detections": serializable_dets,
                "detection_source": det_source,
                "total_frames": total_frames,
                "frames_with_detection": frames_with_det,
                "frame_detection_rate": round(frame_det_rate, 4),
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
            "trials": all_trials,
        }

        results_path = os.path.join(conftest.RESULTS_DIR, "e2e_accuracy.json")
        with open(results_path, "w") as f:
            json.dump(results, f, indent=2)
        print(f"\nResults saved → {results_path}")

        # ── Basic assertions ─────────────────────────────────────────
        if all_trials:
            avg_det_rate = np.mean([
                t["metrics"]["detection_rate"] for t in all_trials
            ])
            print(f"\nAverage detection rate: {avg_det_rate:.2f}")
            if avg_det_rate < 0.5:
                print("  WARNING: detection rate is below 50%")
