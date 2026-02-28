import queue
import threading
import numpy as np
from pipeline.coordinate_transform import radar_to_world
from pipeline.ground_plane import segment_and_filter
from pipeline.hazard_detection import detect_positive_hazards, detect_negative_hazards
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


def process_frame(pcd_frame, config, parallel=True, verbose=True):
    """
    Execute the complete hazard detection pipeline on a single frame.
    
    Args:
        pcd_frame: Open3D PointCloud to process
        config: Configuration dictionary
        parallel: Use parallel execution for Stages 3 & 4 (default: True)
        verbose: Print detailed pipeline output (default: True)
    
    Returns:
        dict: render_dict with all visualization data and hazard metadata
        
    Raises:
        GroundPlaneReliabilityError: If ground plane segmentation fails reliability check
    """

    # Stage 0: Radar-to-world coordinate transform (ADR-018)
    # Converts radar-native axes to pipeline world frame (X=lateral, Y=forward, Z=up).
    # No-op when sensor.orientation is "standard" (test data / simulation).
    pcd_frame = radar_to_world(pcd_frame, config)
    pcd_frame = _downsample_if_needed(pcd_frame, config)
    
    if verbose:
        print("\n" + "="*60)
        print(f"STARTING PIPELINE EXECUTION {'(Parallel Mode)' if parallel else '(Sequential Mode)'}")
        print("="*60)
    
    # Stage 1 & 2: Ground plane segmentation and filtering
    ground_PC, positive_PC, negative_PC, plane_eq, reliability_warning = segment_and_filter(pcd_frame, config, verbose=verbose)
    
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
        
        def worker_stage4():
            """Worker thread for Stage 4: Negative hazard detection"""
            try:
                depth_map, grid_meta = detect_negative_hazards(ground_PC, negative_PC, plane_eq, config, verbose=verbose)
                results_queue.put(('stage4', depth_map, grid_meta, None))
            except Exception as e:
                results_queue.put(('stage4', None, None, e))
        
        # Launch parallel worker threads
        t3 = threading.Thread(target=worker_stage3, name="Stage3-PositiveHazards")
        t4 = threading.Thread(target=worker_stage4, name="Stage4-NegativeHazards")
        
        t3.start()
        t4.start()
        
        # Collect results from both threads
        results = {}
        for _ in range(2):
            stage_id, data1, data2, error = results_queue.get()
            if error:
                raise error
            results[stage_id] = (data1, data2)
        
        # Wait for threads to complete
        t3.join()
        t4.join()
        
        # Unpack results
        cluster_list, noise_PC = results['stage3']
        depth_map, grid_meta = results['stage4']
        
    else:
        # Sequential execution (backward compatible)
        # Stage 3: Positive hazard detection (DBSCAN clustering)
        cluster_list, noise_PC = detect_positive_hazards(positive_PC, config, verbose=verbose)
        
        # Stage 4: Negative hazard detection (hybrid depth map)
        depth_map, grid_meta = detect_negative_hazards(ground_PC, negative_PC, plane_eq, config, verbose=verbose)
    
    # Stage 5: Hazard classification
    bbox_list, hazard_summary = classify_hazards(cluster_list, depth_map, plane_eq, grid_meta, config, verbose=verbose)
    
    # Stage 6: Prepare render dictionary for visualization
    # Pass cluster points and negative points so hazard points are visible
    render_dict = generate_render_dict(ground_PC, noise_PC, bbox_list, hazard_summary, plane_eq, 
                                       reliability_warning, verbose=verbose,
                                       cluster_list=cluster_list, negative_PC=negative_PC)
    
    if verbose:
        print("\n" + "="*60)
        print("PIPELINE EXECUTION COMPLETE")
        print("="*60)
    
    return render_dict
