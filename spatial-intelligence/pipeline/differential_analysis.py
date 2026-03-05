"""
Differential Analysis module for the PointCloud processing pipeline.

Replaces the RANSAC ground-plane segmentation (ground_plane.py) with a
calibration-baseline approach:

1. A CalibrationBaseline captures the static environment as a voxelised
   height + SNR grid.
2. differential_segment_and_filter() compares a live frame against the
   baseline to produce positive candidates (new objects above baseline),
   negative candidates (depressions below baseline), and cold cells
   (baseline had returns but live frame does not).
3. cluster_negative_hazards() (Alt A) runs DBSCAN on negative-candidate
   points and converts clusters to AABBs.
4. cluster_cold_regions() (Alt B) runs connected-component labelling on
   the cold-cell grid to detect deep voids / absorbing surfaces.

All spatial values are in meters (1.0 = 1 meter).
"""

import os
import numpy as np
import open3d as o3d
from scipy.ndimage import label as cc_label


# ---------------------------------------------------------------------------
# Calibration Baseline
# ---------------------------------------------------------------------------

class CalibrationBaseline:
    """Voxelised static-environment baseline for differential analysis.

    The baseline stores per-cell:
    - ``height``: mean Z of points that fell into each cell.
    - ``snr``: mean SNR value (from colors[:,2]) per cell.
    - ``count``: number of points accumulated per cell.

    Attributes:
        voxel_size (float): XY grid cell size in metres.
        grid_bounds (dict | None): ``{'min_xy': [x,y], 'max_xy': [x,y]}``
            computed during calibration.
        grid_x_size (int): Number of columns.
        grid_y_size (int): Number of rows.
        height_map (np.ndarray): 2-D float array (grid_y, grid_x) — mean Z.
        snr_map (np.ndarray): 2-D float array — mean SNR per cell.
        count_map (np.ndarray): 2-D int array — # accumulated points per cell.
    """

    def __init__(self, voxel_size: float = 0.50, grid_bounds=None):
        self.voxel_size = voxel_size
        self.grid_bounds = grid_bounds  # set during calibration
        self.grid_x_size = 0
        self.grid_y_size = 0
        self.height_map = np.empty((0, 0))
        self.snr_map = np.empty((0, 0))
        self.count_map = np.empty((0, 0), dtype=int)

    # ------------------------------------------------------------------ #
    # Single-frame calibration
    # ------------------------------------------------------------------ #
    def calibrate(self, pcd_frame, config):
        """Build the baseline from a single Open3D PointCloud frame.

        Args:
            pcd_frame: Open3D PointCloud.
            config: Pipeline configuration dict (uses ``thresholds.voxel_size``
                    and ``differential`` section).
        """
        self.calibrate_from_frames([pcd_frame], config)

    # ------------------------------------------------------------------ #
    # Multi-frame calibration
    # ------------------------------------------------------------------ #
    def calibrate_from_frames(self, pcd_frames, config):
        """Build the baseline by averaging across multiple frames.

        The XY bounding box is determined from the union of all frames.
        Height and SNR are averaged per cell across all contributing frames.

        Args:
            pcd_frames: Iterable of Open3D PointCloud objects.
            config: Pipeline config dict.
        """
        voxel_size = config.get('thresholds', {}).get('voxel_size', self.voxel_size)
        self.voxel_size = voxel_size

        # Collect all points and SNR values
        all_points = []
        all_snr = []
        for pcd in pcd_frames:
            pts = np.asarray(pcd.points)
            if pts.size == 0:
                continue
            all_points.append(pts)
            colors = np.asarray(pcd.colors)
            if colors.shape[0] == pts.shape[0] and colors.shape[1] >= 3:
                all_snr.append(colors[:, 2])
            else:
                all_snr.append(np.zeros(pts.shape[0]))

        if not all_points:
            raise ValueError("No points available for calibration")

        points = np.vstack(all_points)
        snr_vals = np.concatenate(all_snr)

        min_xy = points[:, :2].min(axis=0)
        max_xy = points[:, :2].max(axis=0)
        self.grid_bounds = {'min_xy': min_xy.tolist(), 'max_xy': max_xy.tolist()}

        self.grid_x_size = int(np.floor((max_xy[0] - min_xy[0]) / voxel_size)) + 1
        self.grid_y_size = int(np.floor((max_xy[1] - min_xy[1]) / voxel_size)) + 1

        height_sum = np.zeros((self.grid_y_size, self.grid_x_size))
        snr_sum = np.zeros((self.grid_y_size, self.grid_x_size))
        count = np.zeros((self.grid_y_size, self.grid_x_size), dtype=int)

        xi = np.clip(
            np.floor((points[:, 0] - min_xy[0]) / voxel_size).astype(int),
            0, self.grid_x_size - 1,
        )
        yi = np.clip(
            np.floor((points[:, 1] - min_xy[1]) / voxel_size).astype(int),
            0, self.grid_y_size - 1,
        )

        np.add.at(height_sum, (yi, xi), points[:, 2])
        np.add.at(snr_sum, (yi, xi), snr_vals)
        np.add.at(count, (yi, xi), 1)

        mask = count > 0
        self.height_map = np.full((self.grid_y_size, self.grid_x_size), np.nan)
        self.snr_map = np.full((self.grid_y_size, self.grid_x_size), np.nan)
        self.height_map[mask] = height_sum[mask] / count[mask]
        self.snr_map[mask] = snr_sum[mask] / count[mask]
        self.count_map = count

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save(self, path: str):
        """Save baseline to a ``.npz`` file."""
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        np.savez(
            path,
            voxel_size=self.voxel_size,
            min_xy=np.array(self.grid_bounds['min_xy']),
            max_xy=np.array(self.grid_bounds['max_xy']),
            grid_x_size=self.grid_x_size,
            grid_y_size=self.grid_y_size,
            height_map=self.height_map,
            snr_map=self.snr_map,
            count_map=self.count_map,
        )

    @classmethod
    def load(cls, path: str) -> 'CalibrationBaseline':
        """Construct a CalibrationBaseline from a saved ``.npz`` file."""
        data = np.load(path)
        voxel_size = float(data['voxel_size'])
        baseline = cls(voxel_size=voxel_size)
        baseline.grid_bounds = {
            'min_xy': data['min_xy'].tolist(),
            'max_xy': data['max_xy'].tolist(),
        }
        baseline.grid_x_size = int(data['grid_x_size'])
        baseline.grid_y_size = int(data['grid_y_size'])
        baseline.height_map = data['height_map']
        baseline.snr_map = data['snr_map']
        baseline.count_map = data['count_map']
        return baseline


# ---------------------------------------------------------------------------
# Differential Segmentation  (replaces Stages 1 + 2)
# ---------------------------------------------------------------------------

def differential_segment_and_filter(pcd_frame, baseline, config, verbose=True):
    """Compare a live frame against the calibration baseline.

    For each live point the corresponding baseline cell is looked up.
    * **Positive candidate** — live Z is *above* baseline Z by more than
      ``z_threshold``.  These are potential new objects (rocks).
    * **Negative candidate** — live Z is *below* baseline Z by more than
      ``z_threshold``.  These are potential depressions (craters).
    * **Cold cells** — baseline cells that had strong SNR returns but the
      live frame has none or very weak returns (``ΔSNR < snr_cold_threshold``).

    Args:
        pcd_frame: Open3D PointCloud (live frame).
        baseline: A calibrated ``CalibrationBaseline`` instance.
        config: Pipeline configuration dict (uses ``differential`` section).
        verbose: Print status messages.

    Returns:
        tuple: ``(positive_PC, negative_candidate_PC, cold_cells, reliability_warning)``
            - positive_PC: Open3D PointCloud of positive candidates.
            - negative_candidate_PC: Open3D PointCloud of negative candidates.
            - cold_cells: 2-D bool ndarray (grid_y, grid_x) — True where cold.
            - reliability_warning: bool — True when the live frame is suspiciously
              sparse compared to the baseline.
    """
    diff_cfg = config.get('differential', {})
    z_threshold = diff_cfg.get('z_threshold', 0.10)
    snr_cold_threshold = diff_cfg.get('snr_cold_threshold', -200)

    points = np.asarray(pcd_frame.points)
    colors = np.asarray(pcd_frame.colors)
    has_colors = (colors.shape[0] == points.shape[0] and colors.shape[1] >= 3)

    if verbose:
        print(f"\nStage 1+2: Differential Segmentation")
        print(f"  Live points: {len(points)}")
        print(f"  z_threshold: {z_threshold}m, snr_cold_threshold: {snr_cold_threshold}")

    min_xy = np.array(baseline.grid_bounds['min_xy'])
    voxel = baseline.voxel_size

    # Map live points → grid cells
    xi = np.clip(
        np.floor((points[:, 0] - min_xy[0]) / voxel).astype(int),
        0, baseline.grid_x_size - 1,
    )
    yi = np.clip(
        np.floor((points[:, 1] - min_xy[1]) / voxel).astype(int),
        0, baseline.grid_y_size - 1,
    )

    # Per-point ΔZ  (live Z  -  baseline Z)
    baseline_z = baseline.height_map[yi, xi]
    delta_z = points[:, 2] - baseline_z

    # Handle NaN baseline cells (never seen during calibration) — treat as
    # neutral so they don't produce false detections.
    nan_mask = np.isnan(baseline_z)
    delta_z[nan_mask] = 0.0

    positive_mask = delta_z > z_threshold
    negative_mask = delta_z < -z_threshold
    # Points that are within the threshold or on NaN baseline cells are
    # considered "matched" and ignored.

    # Build Open3D point clouds
    positive_PC = o3d.geometry.PointCloud()
    if np.any(positive_mask):
        positive_PC.points = o3d.utility.Vector3dVector(points[positive_mask])
        if has_colors:
            positive_PC.colors = o3d.utility.Vector3dVector(colors[positive_mask])

    negative_candidate_PC = o3d.geometry.PointCloud()
    if np.any(negative_mask):
        negative_candidate_PC.points = o3d.utility.Vector3dVector(points[negative_mask])
        if has_colors:
            negative_candidate_PC.colors = o3d.utility.Vector3dVector(colors[negative_mask])

    if verbose:
        print(f"  Positive candidates (ΔZ > +{z_threshold}m): {np.sum(positive_mask)}")
        print(f"  Negative candidates (ΔZ < -{z_threshold}m): {np.sum(negative_mask)}")

    # ---- Cold-cell detection ----
    # Build a live SNR accumulation grid
    live_snr_sum = np.zeros((baseline.grid_y_size, baseline.grid_x_size))
    live_snr_count = np.zeros((baseline.grid_y_size, baseline.grid_x_size), dtype=int)

    if has_colors:
        snr_vals = colors[:, 2]
    else:
        snr_vals = np.zeros(len(points))

    np.add.at(live_snr_sum, (yi, xi), snr_vals)
    np.add.at(live_snr_count, (yi, xi), 1)

    live_snr_mean = np.full_like(live_snr_sum, np.nan)
    has_live = live_snr_count > 0
    live_snr_mean[has_live] = live_snr_sum[has_live] / live_snr_count[has_live]

    # A cell is "cold" when the baseline had points (count > 0) with
    # non-NaN SNR, but the live frame either has no points or the
    # mean SNR dropped by more than |snr_cold_threshold|.
    baseline_had_returns = baseline.count_map > 0
    baseline_snr_valid = ~np.isnan(baseline.snr_map)

    delta_snr = np.full_like(live_snr_sum, 0.0)
    both_valid = has_live & baseline_snr_valid
    delta_snr[both_valid] = live_snr_mean[both_valid] - baseline.snr_map[both_valid]

    cold_cells = np.zeros((baseline.grid_y_size, baseline.grid_x_size), dtype=bool)
    # Case 1: baseline had returns but live has none
    cold_cells |= (baseline_had_returns & ~has_live)
    # Case 2: live SNR dropped below threshold relative to baseline
    cold_cells |= (baseline_had_returns & baseline_snr_valid & has_live &
                   (delta_snr < snr_cold_threshold))

    # Reliability warning: if live frame covers < 25 % of baseline cells
    baseline_cell_count = int(np.sum(baseline_had_returns))
    live_cell_count = int(np.sum(has_live))
    reliability_warning = False
    if baseline_cell_count > 0:
        coverage = live_cell_count / baseline_cell_count
        if coverage < 0.25:
            reliability_warning = True
            if verbose:
                print(f"  ⚠ Reliability warning: live coverage {coverage*100:.1f}% < 25%")

    if verbose:
        cold_count = int(np.sum(cold_cells))
        print(f"  Cold cells: {cold_count}")
        print(f"  ✓ Differential segmentation complete")

    return positive_PC, negative_candidate_PC, cold_cells, reliability_warning


# ---------------------------------------------------------------------------
# Alt A: Cluster Negative Candidates via DBSCAN
# ---------------------------------------------------------------------------

def cluster_negative_hazards(negative_candidate_PC, config, verbose=True):
    """Cluster negative-Z candidate points into crater AABBs using DBSCAN.

    Args:
        negative_candidate_PC: Open3D PointCloud of negative candidates.
        config: Pipeline config dict (uses ``dbscan`` section).
        verbose: Print status messages.

    Returns:
        list[dict]: Crater bbox dicts with ``type='crater'``,
        ``track_id=None``, ``color=[1.0, 0.5, 0.0]``.
    """
    if verbose:
        print(f"\n  Alt A: Negative-Z DBSCAN Clustering")

    pts = np.asarray(negative_candidate_PC.points)
    if pts.size == 0:
        if verbose:
            print(f"    No negative candidates — skipping")
        return []

    eps = config['dbscan']['eps']
    min_points = config['dbscan']['min_points']

    labels = np.array(negative_candidate_PC.cluster_dbscan(
        eps=eps, min_points=min_points, print_progress=False,
    ))

    num_clusters = len(set(labels)) - (1 if -1 in labels else 0)
    if verbose:
        print(f"    Points: {len(pts)}, Clusters: {num_clusters}")

    min_hazard_size = config.get('thresholds', {}).get('min_hazard_size', 0.20)
    crater_bboxes = []

    for cid in range(num_clusters):
        mask = labels == cid
        cluster_pts = pts[mask]
        if len(cluster_pts) == 0:
            continue

        min_bound = cluster_pts.min(axis=0)
        max_bound = cluster_pts.max(axis=0)
        extent = max_bound - min_bound

        # Filter by minimum hazard size
        if max(extent[0], extent[1]) < min_hazard_size:
            if verbose:
                print(f"    Cluster {cid}: FILTERED (diameter {max(extent[0], extent[1]):.2f}m < {min_hazard_size}m)")
            continue

        center = ((min_bound + max_bound) / 2.0).tolist()
        crater_bboxes.append({
            'type': 'crater',
            'min_bound': min_bound.tolist(),
            'max_bound': max_bound.tolist(),
            'center': center,
            'extent': extent.tolist(),
            'volume': float(np.prod(extent)),
            'color': [1.0, 0.5, 0.0],
            'track_id': None,
        })
        if verbose:
            print(f"    Cluster {cid}: Crater AABB {extent[0]:.2f}×{extent[1]:.2f}×{extent[2]:.2f}m")

    if verbose:
        print(f"    ✓ Alt A complete: {len(crater_bboxes)} crater bbox(es)")

    return crater_bboxes


# ---------------------------------------------------------------------------
# Alt B: Cold-Region Connected-Component Labelling
# ---------------------------------------------------------------------------

def cluster_cold_regions(cold_cells, baseline, config, verbose=True):
    """Detect craters from SNR cold-cell regions via connected-component labelling.

    ``cold_cells`` is a 2-D boolean grid mask where the baseline had strong
    SNR returns but the live frame has none or weak returns.  This catches
    deep voids and absorbing surfaces that produce *no returns at all*.

    Each connected region is converted to an AABB in world coordinates using
    the baseline's voxel size and grid origin.

    Args:
        cold_cells: 2-D bool ndarray (grid_y, grid_x).
        baseline: ``CalibrationBaseline`` instance (provides geometry).
        config: Pipeline config dict.
        verbose: Print status messages.

    Returns:
        list[dict]: Crater bbox dicts (same schema as ``cluster_negative_hazards``).
    """
    if verbose:
        print(f"\n  Alt B: Cold-Region Connected-Component Labelling")

    if not np.any(cold_cells):
        if verbose:
            print(f"    No cold cells — skipping")
        return []

    labeled, num_regions = cc_label(cold_cells)

    if verbose:
        print(f"    Cold cells: {int(np.sum(cold_cells))}, Regions: {num_regions}")

    min_xy = np.array(baseline.grid_bounds['min_xy'])
    voxel = baseline.voxel_size
    min_hazard_size = config.get('thresholds', {}).get('min_hazard_size', 0.20)

    crater_bboxes = []

    for region_id in range(1, num_regions + 1):
        ys, xs = np.where(labeled == region_id)
        if len(xs) == 0:
            continue

        # World-coordinate AABB from grid cell coordinates
        world_x_min = min_xy[0] + xs.min() * voxel
        world_x_max = min_xy[0] + (xs.max() + 1) * voxel
        world_y_min = min_xy[1] + ys.min() * voxel
        world_y_max = min_xy[1] + (ys.max() + 1) * voxel

        width = world_x_max - world_x_min
        height = world_y_max - world_y_min

        if max(width, height) < min_hazard_size:
            if verbose:
                print(f"    Region {region_id}: FILTERED ({max(width, height):.2f}m < {min_hazard_size}m)")
            continue

        # Use baseline mean Z for the affected cells as rough Z bounds
        region_heights = baseline.height_map[ys, xs]
        valid_heights = region_heights[~np.isnan(region_heights)]
        if len(valid_heights) > 0:
            z_top = float(np.max(valid_heights))
            z_bottom = float(np.min(valid_heights)) - 0.5 * voxel  # pessimistic
        else:
            z_top = 0.0
            z_bottom = -voxel

        min_bound = [world_x_min, world_y_min, z_bottom]
        max_bound = [world_x_max, world_y_max, z_top]
        center = [(world_x_min + world_x_max) / 2,
                   (world_y_min + world_y_max) / 2,
                   (z_bottom + z_top) / 2]
        extent = [width, height, z_top - z_bottom]

        crater_bboxes.append({
            'type': 'crater',
            'min_bound': min_bound,
            'max_bound': max_bound,
            'center': center,
            'extent': extent,
            'volume': float(width * height * (z_top - z_bottom)),
            'color': [1.0, 0.5, 0.0],
            'track_id': None,
        })
        if verbose:
            print(f"    Region {region_id}: Crater AABB {width:.2f}×{height:.2f}m at Z=[{z_bottom:.2f}, {z_top:.2f}]")

    if verbose:
        print(f"    ✓ Alt B complete: {len(crater_bboxes)} crater bbox(es)")

    return crater_bboxes


# ---------------------------------------------------------------------------
# Phase 3: Baseline-Plane approach  (new API — coexists with legacy above)
# ---------------------------------------------------------------------------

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
