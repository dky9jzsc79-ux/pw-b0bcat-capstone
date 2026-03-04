import queue
import threading
import numpy as np
from pipeline.coordinate_transform import radar_to_world
from pipeline.differential_analysis import (
    CalibrationBaseline,
    differential_segment_and_filter,
    cluster_negative_hazards,
    cluster_cold_regions,
)
from pipeline.hazard_detection import detect_positive_hazards
from pipeline.classification import classify_hazards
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
    cluster_list, noise_PC = detect_positive_hazards(pcd_frame, config, verbose=verbose)

    # Stage 6: Render dictionary (no ground plane / no negative hazards)
    render_dict = generate_dbscan_only_render_dict(
        cluster_list, noise_PC, verbose=verbose)

    if verbose:
        print("\n" + "="*60)
        print("PIPELINE EXECUTION COMPLETE (DBSCAN-Only)")
        print("="*60)

    return render_dict


def process_frame(pcd_frame, config, parallel=True, verbose=True, baseline=None):
    """
    Execute the complete hazard detection pipeline on a single frame.
    
    Uses differential analysis against a calibration baseline.
    When no baseline is provided the pipeline runs DBSCAN-only and sets
    ``calibration_required=True`` in the render_dict so the interface
    can warn the operator.
    
    Args:
        pcd_frame: Open3D PointCloud to process
        config: Configuration dictionary
        parallel: Use parallel execution for Stages 3 & 4 (default: True)
        verbose: Print detailed pipeline output (default: True)
        baseline: CalibrationBaseline instance; if None, runs without
                  differential analysis and flags calibration_required.
    
    Returns:
        dict: render_dict with all visualization data and hazard metadata.
              Includes ``calibration_required`` (bool).
    """

    # Stage 0: Radar-to-world coordinate transform (ADR-018)
    # Converts radar-native axes to pipeline world frame (X=lateral, Y=forward, Z=up).
    # No-op when sensor.orientation is "standard" (test data / simulation).
    pcd_frame = radar_to_world(pcd_frame, config)
    pcd_frame = _downsample_if_needed(pcd_frame, config)

    # If uncalibrated (no baseline), run DBSCAN-only and flag calibration_required
    if baseline is None:
        if verbose:
            print("[process_frame] ⚠ No calibration baseline — running without differential analysis")
        render_dict = process_frame_dbscan_only(pcd_frame, config, verbose=verbose)
        render_dict['calibration_required'] = True
        return render_dict
    
    if verbose:
        print("\n" + "="*60)
        print(f"STARTING PIPELINE EXECUTION {'(Parallel Mode)' if parallel else '(Sequential Mode)'}")
        print("="*60)
    
    # Stage 1 & 2: Differential segmentation against calibration baseline
    positive_PC, negative_candidate_PC, cold_cells, reliability_warning = \
        differential_segment_and_filter(pcd_frame, baseline, config, verbose=verbose)
    
    if parallel:
        # Parallel execution of Stages 3 & 4
        results_queue = queue.Queue()
        
        def worker_stage3():
            """Worker thread for Stage 3: Positive hazard detection"""
            try:
                cluster_list, noise_PC = detect_positive_hazards(positive_PC, config, verbose=verbose)
                results_queue.put(('stage3', cluster_list, noise_PC, None))
            except Exception as e:
                results_queue.put(('stage3', None, None, e))
        
        def worker_stage4_alt_a():
            """Worker thread for Stage 4 Alt A: Negative-Z DBSCAN clustering"""
            try:
                alt_a_bboxes = cluster_negative_hazards(negative_candidate_PC, config, verbose=verbose)
                results_queue.put(('stage4a', alt_a_bboxes, None, None))
            except Exception as e:
                results_queue.put(('stage4a', None, None, e))

        def worker_stage4_alt_b():
            """Worker thread for Stage 4 Alt B: Cold-region connected components"""
            try:
                alt_b_bboxes = cluster_cold_regions(cold_cells, baseline, config, verbose=verbose)
                results_queue.put(('stage4b', alt_b_bboxes, None, None))
            except Exception as e:
                results_queue.put(('stage4b', None, None, e))
        
        # Launch parallel worker threads
        t3 = threading.Thread(target=worker_stage3, name="Stage3-PositiveHazards")
        t4a = threading.Thread(target=worker_stage4_alt_a, name="Stage4-AltA-NegativeZ")
        t4b = threading.Thread(target=worker_stage4_alt_b, name="Stage4-AltB-ColdRegions")
        
        t3.start()
        t4a.start()
        t4b.start()
        
        # Collect results from all threads
        results = {}
        for _ in range(3):
            stage_id, data1, data2, error = results_queue.get()
            if error:
                raise error
            results[stage_id] = (data1, data2)
        
        # Wait for threads to complete
        t3.join()
        t4a.join()
        t4b.join()
        
        # Unpack results
        cluster_list, noise_PC = results['stage3']
        alt_a_bboxes = results['stage4a'][0]
        alt_b_bboxes = results['stage4b'][0]
        
    else:
        # Sequential execution (backward compatible)
        # Stage 3: Positive hazard detection (DBSCAN clustering)
        cluster_list, noise_PC = detect_positive_hazards(positive_PC, config, verbose=verbose)
        
        # Stage 4 Alt A: Negative-Z DBSCAN clustering
        alt_a_bboxes = cluster_negative_hazards(negative_candidate_PC, config, verbose=verbose)

        # Stage 4 Alt B: Cold-region connected-component labelling
        alt_b_bboxes = cluster_cold_regions(cold_cells, baseline, config, verbose=verbose)

    # Merge crater bboxes from Alt A and Alt B
    merged_crater_bboxes = alt_a_bboxes + alt_b_bboxes
    
    # Stage 5: Hazard classification
    bbox_list, hazard_summary = classify_hazards(cluster_list, merged_crater_bboxes, config, verbose=verbose)
    
    # Stage 6: Prepare render dictionary for visualization
    render_dict = generate_render_dict(noise_PC, bbox_list, hazard_summary,
                                       reliability_warning, verbose=verbose,
                                       cluster_list=cluster_list,
                                       negative_PC=negative_candidate_PC)
    render_dict['calibration_required'] = False
    
    if verbose:
        print("\n" + "="*60)
        print("PIPELINE EXECUTION COMPLETE")
        print("="*60)
    
    return render_dict
