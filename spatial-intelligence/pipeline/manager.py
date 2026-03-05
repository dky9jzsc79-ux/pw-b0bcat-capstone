import queue
import threading
import numpy as np
import open3d as o3d
from pipeline.coordinate_transform import radar_to_world
from pipeline.differential_analysis import (
    identify_ground_cluster,
    segment_by_plane,
)
from pipeline.hazard_detection import run_dbscan
from pipeline.classification import classify_hazards_v2
from pipeline.rendering import generate_render_dict, generate_dbscan_only_render_dict


def _downsample_if_needed(pcd_frame, config):
    """Optionally voxel-downsample a stacked frame to control latency."""
    stack_cfg = config.get('stack', {}) if isinstance(config, dict) else {}
    max_points = stack_cfg.get('max_points', 0) or 0
    if max_points:
        point_count = len(np.asarray(pcd_frame.points))
        if point_count > max_points:
            voxel = (
                stack_cfg.get('output_voxel_size')
                or stack_cfg.get('prefilter_voxel_size')
                or config.get('thresholds', {}).get('voxel_size', 0.05)
            )
            if voxel:
                pcd_frame = pcd_frame.voxel_down_sample(voxel)
    return pcd_frame


def process_frame_dbscan_only(pcd_frame, config, verbose=True):
    """
    Execute a reduced pipeline: coordinate transform → DBSCAN → render.

    Skips ground plane segmentation (RANSAC), negative hazard detection,
    and hazard classification.  All points are fed directly into DBSCAN
    clustering, and the result is packaged into a render dictionary.

    Args:
        pcd_frame: Open3D PointCloud to process
        config: Configuration dictionary (must contain 'dbscan' section)
        verbose: Print detailed pipeline output (default: True)

    Returns:
        dict: render_dict with cluster and noise visualisation data
    """

    # Stage 0: Radar-to-world coordinate transform
    pcd_frame = radar_to_world(pcd_frame, config)
    pcd_frame = _downsample_if_needed(pcd_frame, config)

    if verbose:
        print("\n" + "="*60)
        print("STARTING PIPELINE EXECUTION (DBSCAN-Only Mode)")
        print("="*60)

    # Stage 3 only: DBSCAN clustering on the entire point cloud
    cluster_list, noise_PC = run_dbscan(pcd_frame, config, verbose=verbose)

    # Stage 6: Render dictionary (no ground plane / no negative hazards)
    render_dict = generate_dbscan_only_render_dict(
        cluster_list, noise_PC, verbose=verbose)

    if verbose:
        print("\n" + "="*60)
        print("PIPELINE EXECUTION COMPLETE (DBSCAN-Only)")
        print("="*60)

    return render_dict


def process_frame(pcd_frame, config, parallel=True, verbose=True, baseline_z=None):
    """Execute the complete hazard detection pipeline on a single frame.

    When a ``baseline_z`` is provided the pipeline identifies the ground
    cluster, separates non-ground points above/below the baseline plane,
    runs parallel DBSCAN on each subset, and classifies the results.

    When ``baseline_z is None`` the pipeline falls back to DBSCAN-only mode
    and sets ``calibration_required=True`` in the render dict.

    Args:
        pcd_frame: Open3D PointCloud to process.
        config: Configuration dictionary.
        parallel: Run positive/negative DBSCAN in parallel (default: True).
        verbose: Print detailed pipeline output (default: True).
        baseline_z: Calibrated Baseline Plane Z (float), or None.

    Returns:
        dict: render_dict with all visualisation data and hazard metadata.
              Includes ``calibration_required`` (bool).
    """

    # Stage 0: Radar-to-world coordinate transform (ADR-018)
    pcd_frame = radar_to_world(pcd_frame, config)
    pcd_frame = _downsample_if_needed(pcd_frame, config)

    # If uncalibrated, run DBSCAN-only and flag calibration_required
    if baseline_z is None:
        if verbose:
            print("[process_frame] ⚠ No calibration baseline — running DBSCAN-only")
        render_dict = process_frame_dbscan_only(pcd_frame, config, verbose=verbose)
        render_dict['calibration_required'] = True
        return render_dict

    if verbose:
        print("\n" + "="*60)
        print(f"STARTING PIPELINE EXECUTION {'(Parallel)' if parallel else '(Sequential)'}")
        print(f"  Baseline Z = {baseline_z:.4f} m")
        print("="*60)

    # Stage 1: DBSCAN on full cloud
    all_clusters, all_noise = run_dbscan(pcd_frame, config, verbose=verbose)

    # Stage 2: Identify the ground cluster (closest centroid-Z to baseline)
    ground_PC, non_ground_clusters = identify_ground_cluster(all_clusters, baseline_z)

    # Collect non-ground points (remaining cluster points + noise)
    non_ground_arrays = []
    non_ground_colors = []
    for c in non_ground_clusters:
        pts = np.asarray(c.points)
        if len(pts) > 0:
            non_ground_arrays.append(pts)
            clr = np.asarray(c.colors)
            if clr.shape[0] == pts.shape[0]:
                non_ground_colors.append(clr)
    noise_pts = np.asarray(all_noise.points)
    if len(noise_pts) > 0:
        non_ground_arrays.append(noise_pts)
        noise_clr = np.asarray(all_noise.colors)
        if noise_clr.shape[0] == noise_pts.shape[0]:
            non_ground_colors.append(noise_clr)

    non_ground_PC = o3d.geometry.PointCloud()
    if non_ground_arrays:
        merged_pts = np.vstack(non_ground_arrays)
        non_ground_PC.points = o3d.utility.Vector3dVector(merged_pts)
        if non_ground_colors and sum(len(c) for c in non_ground_colors) == len(merged_pts):
            non_ground_PC.colors = o3d.utility.Vector3dVector(np.vstack(non_ground_colors))

    # Stage 3: Split non-ground points above/below baseline plane
    positive_PC, negative_PC = segment_by_plane(non_ground_PC, baseline_z)

    if verbose:
        print(f"  Ground cluster: {len(ground_PC.points)} pts")
        print(f"  Non-ground: {len(non_ground_PC.points)} pts "
              f"(+{len(positive_PC.points)} / -{len(negative_PC.points)})")

    # Stage 4: Parallel DBSCAN on positive and negative subsets
    if parallel:
        results_queue = queue.Queue()

        def _worker_positive():
            try:
                cl, ns = run_dbscan(positive_PC, config, verbose=verbose)
                results_queue.put(('pos', cl, ns, None))
            except Exception as e:
                results_queue.put(('pos', None, None, e))

        def _worker_negative():
            try:
                cl, ns = run_dbscan(negative_PC, config, verbose=verbose)
                results_queue.put(('neg', cl, ns, None))
            except Exception as e:
                results_queue.put(('neg', None, None, e))

        t_pos = threading.Thread(target=_worker_positive, name="DBSCAN-Positive")
        t_neg = threading.Thread(target=_worker_negative, name="DBSCAN-Negative")
        t_pos.start()
        t_neg.start()

        results = {}
        for _ in range(2):
            tag, cl, ns, err = results_queue.get()
            if err:
                raise err
            results[tag] = (cl, ns)

        t_pos.join()
        t_neg.join()

        rock_clusters = results['pos'][0]
        crater_clusters = results['neg'][0]
    else:
        rock_clusters, _ = run_dbscan(positive_PC, config, verbose=verbose)
        crater_clusters, _ = run_dbscan(negative_PC, config, verbose=verbose)

    # Stage 5: Classification
    bbox_list, hazard_summary = classify_hazards_v2(
        rock_clusters, crater_clusters, ground_PC, baseline_z, config, verbose=verbose)

    # Stage 6: Render dictionary
    render_dict = generate_render_dict(
        o3d.geometry.PointCloud(),  # noise handled separately
        bbox_list, hazard_summary,
        reliability_warning=False, verbose=verbose,
        cluster_list=rock_clusters,
        negative_PC=negative_PC,
        ground_PC=ground_PC,
        baseline_z=baseline_z,
    )
    render_dict['calibration_required'] = False

    if verbose:
        print("\n" + "="*60)
        print("PIPELINE EXECUTION COMPLETE")
        print("="*60)

    return render_dict
