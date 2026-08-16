"""
Accuracy metrics for Tier 2 end-to-end hazard detection evaluation.

Provides:
  - ``load_manifest(path)``  — parse a ground-truth manifest JSON
  - ``match_detections(gt_objects, detections, tolerance_m)``
        — 1:1 greedy distance-based matching
  - ``compute_metrics(matches, gt_objects, detections)``
        — TP / FP / FN / detection rate / precision / distance errors
"""

import json
from pathlib import Path

import numpy as np


# ── Manifest loading ──────────────────────────────────────────────────

def load_manifest(path):
    """Load a ground-truth manifest JSON file.

    Expected schema::

        {
          "csv_file": "some_log.csv",
          "baseline_z": -2.0,
          "objects": [
            {"type": "rock",   "material": "foam",   "approx_distance_m": 5.0},
            {"type": "crater", "material": "gravel", "approx_distance_m": 7.0}
          ]
        }

    Returns the parsed dict.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Manifest not found: {p}")
    with open(p) as f:
        manifest = json.load(f)
    # Basic validation
    if "objects" not in manifest or not isinstance(manifest["objects"], list):
        raise ValueError(f"Manifest must contain an 'objects' list: {p}")
    if "baseline_z" not in manifest:
        raise ValueError(f"Manifest must contain 'baseline_z': {p}")
    return manifest


# ── Detection ↔ Ground-truth matching ─────────────────────────────────

def match_detections(gt_objects, detections, tolerance_m=1.5):
    """Greedy 1:1 matching of ground-truth objects to pipeline detections.

    Parameters
    ----------
    gt_objects : list[dict]
        Each entry has ``type`` (str) and ``approx_distance_m`` (float).
        Objects are assumed to be placed on-axis (X ≈ 0).
    detections : list[dict]
        Pipeline bbox dicts, each with ``type`` (str) and ``center`` ([x, y, z]).
    tolerance_m : float
        Maximum allowed 3D distance between a ground-truth object and a
        detection for them to be considered a candidate match.

    Returns
    -------
    matches : list[dict]
        Each entry: ``{"gt_idx", "det_idx", "distance_error_m"}``.
    false_negatives : list[int]
        Indices into *gt_objects* that were not matched.
    false_positives : list[int]
        Indices into *detections* that were not matched.
    """
    # Step 1 — Build candidate pairs (type must match, within tolerance)
    # GT objects are placed on-axis, so expected position is (0, dist, 0).
    # Use Euclidean distance from (0, gt_dist, 0) to det center to rank,
    # which penalises off-axis clutter that happens to have a similar Y.
    candidates = []
    for gt_idx, gt in enumerate(gt_objects):
        for det_idx, det in enumerate(detections):
            if gt.get("type") != det.get("type"):
                continue
            det_center = det["center"]
            gt_pos = [0.0, gt["approx_distance_m"], 0.0]
            dx = det_center[0] - gt_pos[0]
            dy = det_center[1] - gt_pos[1]
            dz = det_center[2] - gt_pos[2]
            dist_3d = (dx**2 + dy**2 + dz**2) ** 0.5
            if dist_3d <= tolerance_m:
                y_error = abs(det_center[1] - gt["approx_distance_m"])
                candidates.append((gt_idx, det_idx, dist_3d, round(y_error, 4)))

    # Step 2 — Sort by 3D distance ascending (best matches first)
    candidates.sort(key=lambda c: c[2])

    # Step 3 — Greedy 1:1 assignment
    matched_gt = set()
    matched_det = set()
    matches = []

    for gt_idx, det_idx, dist_3d, y_error in candidates:
        if gt_idx in matched_gt or det_idx in matched_det:
            continue
        matches.append({
            "gt_idx": gt_idx,
            "det_idx": det_idx,
            "distance_error_m": y_error,
        })
        matched_gt.add(gt_idx)
        matched_det.add(det_idx)

    # Step 4 — Classify leftovers
    false_negatives = [i for i in range(len(gt_objects)) if i not in matched_gt]
    false_positives = [i for i in range(len(detections)) if i not in matched_det]

    return matches, false_negatives, false_positives


# ── Metric computation ────────────────────────────────────────────────

def compute_metrics(matches, false_negatives, false_positives):
    """Compute detection-level accuracy metrics.

    Returns
    -------
    dict with keys:
        true_positives, false_negatives, false_positives,
        detection_rate, precision, distance_errors_m
    """
    tp = len(matches)
    fn = len(false_negatives)
    fp = len(false_positives)

    detection_rate = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0

    distance_errors = [m["distance_error_m"] for m in matches]

    return {
        "true_positives": tp,
        "false_negatives": fn,
        "false_positives": fp,
        "detection_rate": round(detection_rate, 4),
        "precision": round(precision, 4),
        "distance_errors_m": distance_errors,
        "mean_distance_error_m": round(float(np.mean(distance_errors)), 4) if distance_errors else None,
    }
