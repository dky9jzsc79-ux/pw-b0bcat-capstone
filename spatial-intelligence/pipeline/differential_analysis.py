"""
Differential Analysis — Baseline-Plane Geometry.

Provides the calibration and geometry primitives for the scalar-Z
baseline approach:

1. ``capture_ground_z`` — Extract mean Z of the ground cluster from a
   single calibration frame (Y ≤ calibration_y_max filter).
2. ``build_baseline_z`` — Average per-frame Z values into a single
   Baseline Plane Z.
3. ``identify_ground_cluster`` — Select the DBSCAN cluster closest to
   the baseline Z during live processing.
4. ``segment_by_plane`` — Split non-ground points into positive
   (above baseline) and negative (below baseline) sets.

All spatial values are in meters (1.0 = 1 meter).
"""

import numpy as np
import open3d as o3d


def capture_ground_z(cluster_list, config):
    """Compute the mean Z of ground clusters for a single calibration frame.

    During calibration the operator ensures only the ground cluster is
    present.  This function filters clusters to those whose centroid falls
    within ``Y ∈ [0, calibration_y_max]`` (default 2 m) and returns the
    mean Z of all surviving points, plus the merged AABB dict for GUI
    display.

    Args:
        cluster_list: List of Open3D PointCloud objects (from ``run_dbscan``).
        config: Pipeline config dict (uses ``differential.calibration_y_max``).

    Returns:
        tuple: ``(mean_z, ground_bbox_dict)``
            - mean_z (float): Mean Z of ground points.
            - ground_bbox_dict (dict): AABB dict with ``type='ground'``,
              ``color=[0.0, 0.4, 1.0]``.

    Raises:
        ValueError: If no clusters survive the Y-filter.
    """
    y_max = config.get('differential', {}).get('calibration_y_max', 2.0)

    ground_points = []
    for cluster_pc in cluster_list:
        pts = np.asarray(cluster_pc.points)
        if pts.size == 0:
            continue
        centroid_y = pts[:, 1].mean()
        if 0 <= centroid_y <= y_max:
            ground_points.append(pts)

    if not ground_points:
        raise ValueError(
            f"No clusters with centroid Y in [0, {y_max}] — "
            "ensure the ground cluster is visible during calibration"
        )

    all_pts = np.vstack(ground_points)
    mean_z = float(all_pts[:, 2].mean())

    min_bound = all_pts.min(axis=0)
    max_bound = all_pts.max(axis=0)
    center = ((min_bound + max_bound) / 2.0).tolist()
    extent = (max_bound - min_bound).tolist()

    ground_bbox = {
        'type': 'ground',
        'min_bound': min_bound.tolist(),
        'max_bound': max_bound.tolist(),
        'center': center,
        'extent': extent,
        'volume': float(np.prod(max_bound - min_bound)),
        'color': [0.0, 0.4, 1.0],
        'track_id': None,
    }
    return mean_z, ground_bbox


def build_baseline_z(frame_z_values):
    """Average the per-frame ground-Z values into a single Baseline Plane Z.

    Args:
        frame_z_values: Iterable of floats (one per calibration frame).

    Returns:
        float: The Baseline Plane Z (arithmetic mean).

    Raises:
        ValueError: If ``frame_z_values`` is empty.
    """
    vals = list(frame_z_values)
    if not vals:
        raise ValueError("frame_z_values is empty — need at least 1 frame")
    return float(np.mean(vals))


def identify_ground_cluster(cluster_list, baseline_z):
    """Select the DBSCAN cluster whose centroid Z is closest to *baseline_z*.

    Args:
        cluster_list: List of Open3D PointCloud objects (from ``run_dbscan``).
        baseline_z: The calibrated Baseline Plane Z (float).

    Returns:
        tuple: ``(ground_cluster_PC, remaining_clusters)``
            - ground_cluster_PC: Open3D PointCloud of the ground cluster.
            - remaining_clusters: list of Open3D PointClouds (everything else).
    """
    if not cluster_list:
        return o3d.geometry.PointCloud(), []

    best_idx = None
    best_dist = float('inf')
    for idx, cluster_pc in enumerate(cluster_list):
        pts = np.asarray(cluster_pc.points)
        if pts.size == 0:
            continue
        centroid_z = float(pts[:, 2].mean())
        dist = abs(centroid_z - baseline_z)
        if dist < best_dist:
            best_dist = dist
            best_idx = idx

    if best_idx is None:
        return o3d.geometry.PointCloud(), []

    ground_cluster = cluster_list[best_idx]
    remaining = [c for i, c in enumerate(cluster_list) if i != best_idx]
    return ground_cluster, remaining


def segment_by_plane(points_PC, baseline_z):
    """Split a point cloud into points above and below the Baseline Plane.

    Points with ``Z >= baseline_z`` go to **positive_PC** (potential rocks).
    Points with ``Z < baseline_z`` go to **negative_PC** (potential craters).

    Args:
        points_PC: Open3D PointCloud to segment.
        baseline_z: The calibrated Baseline Plane Z (float).

    Returns:
        tuple: ``(positive_PC, negative_PC)`` — two Open3D PointClouds.
    """
    pts = np.asarray(points_PC.points)
    positive_PC = o3d.geometry.PointCloud()
    negative_PC = o3d.geometry.PointCloud()

    if pts.size == 0:
        return positive_PC, negative_PC

    above_mask = pts[:, 2] >= baseline_z
    below_mask = ~above_mask

    colors = np.asarray(points_PC.colors)
    has_colors = colors.shape[0] == pts.shape[0] and colors.shape[1] >= 3

    if np.any(above_mask):
        positive_PC.points = o3d.utility.Vector3dVector(pts[above_mask])
        if has_colors:
            positive_PC.colors = o3d.utility.Vector3dVector(colors[above_mask])

    if np.any(below_mask):
        negative_PC.points = o3d.utility.Vector3dVector(pts[below_mask])
        if has_colors:
            negative_PC.colors = o3d.utility.Vector3dVector(colors[below_mask])

    return positive_PC, negative_PC
