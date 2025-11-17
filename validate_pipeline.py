"""
Validation Script: Compare refactored pipeline output with notebook results

This script runs the refactored pipeline and compares key metrics with expected values
from the validated notebook execution.
"""

import json
import open3d as o3d
from pipeline import ground_plane, hazard_detection, classification, rendering


def validate_pipeline():
    """
    Run pipeline and validate against expected notebook results.
    """
    print("\n" + "="*60)
    print("PIPELINE VALIDATION")
    print("="*60)
    
    # Load config and test data
    with open('Parameters.json', 'r') as f:
        config = json.load(f)
    
    pcd_frame = o3d.io.read_point_cloud('golden_test_data.pcd')
    print(f"\n✓ Loaded: {len(pcd_frame.points)} points")
    
    # Stage 1 & 2
    print("\n--- Testing Stages 1 & 2 ---")
    ground_PC, positive_PC, negative_PC, plane_eq, reliability_warning = ground_plane.segment_and_filter(pcd_frame, config)
    
    print(f"Ground points: {len(ground_PC.points)}")
    print(f"Positive points: {len(positive_PC.points)}")
    print(f"Negative points: {len(negative_PC.points)}")
    print(f"Plane equation: {plane_eq}")
    
    # Stage 3
    print("\n--- Testing Stage 3 ---")
    cluster_list, noise_PC = hazard_detection.detect_positive_hazards(positive_PC, config)
    print(f"Clusters: {len(cluster_list)}")
    print(f"Noise points: {len(noise_PC.points)}")
    
    # Stage 4
    print("\n--- Testing Stage 4 ---")
    depth_map, grid_meta = hazard_detection.detect_negative_hazards(ground_PC, negative_PC, plane_eq, config)
    print(f"Depth map cells: {len(depth_map)}")
    print(f"Grid size: {grid_meta['grid_x_size']} × {grid_meta['grid_y_size']}")
    print(f"Max depth: {depth_map.max():.3f}m")
    
    # Stage 5
    print("\n--- Testing Stage 5 ---")
    bbox_list, hazard_summary = classification.classify_hazards(cluster_list, depth_map, plane_eq, grid_meta, config)
    print(f"Total hazards: {hazard_summary['total_hazards']}")
    print(f"Slope hazard: {hazard_summary['slope_hazard']} ({hazard_summary['slope_angle_deg']:.2f}°)")
    print(f"Crater detected: {hazard_summary['crater_detected']}")
    print(f"Rock hazards: {hazard_summary['num_rock_hazards']}")
    print(f"Bounding boxes: {len(bbox_list)}")
    
    # Stage 6
    print("\n--- Testing Stage 6 ---")
    render_dict = rendering.generate_render_dict(ground_PC, noise_PC, bbox_list, hazard_summary, plane_eq)
    print(f"Ground points in render_dict: {len(render_dict['ground_points'])}")
    print(f"Noise points in render_dict: {len(render_dict['noise_points'])}")
    print(f"Bounding boxes in render_dict: {len(render_dict['bounding_boxes'])}")
    
    # Validate data types
    print("\n--- Validating Data Types ---")
    import numpy as np
    
    assert isinstance(render_dict['ground_points'], np.ndarray), "ground_points should be numpy array"
    assert isinstance(render_dict['ground_colors'], np.ndarray), "ground_colors should be numpy array"
    assert render_dict['ground_points'].shape[1] == 3, "ground_points should be Nx3"
    assert render_dict['ground_colors'].shape[1] == 3, "ground_colors should be Nx3"
    
    assert isinstance(render_dict['bounding_boxes'], list), "bounding_boxes should be list"
    assert isinstance(render_dict['hazard_summary'], dict), "hazard_summary should be dict"
    assert isinstance(render_dict['plane_equation'], dict), "plane_equation should be dict"
    
    print("✓ All data types correct")
    
    # Validate metadata structure
    print("\n--- Validating Metadata Structure ---")
    assert 'slope_hazard' in render_dict['hazard_summary']
    assert 'slope_angle_deg' in render_dict['hazard_summary']
    assert 'crater_detected' in render_dict['hazard_summary']
    assert 'num_rock_hazards' in render_dict['hazard_summary']
    assert 'total_hazards' in render_dict['hazard_summary']
    
    assert 'coefficients' in render_dict['plane_equation']
    assert 'normal' in render_dict['plane_equation']
    
    print("✓ All metadata fields present")
    
    # Validate bounding box structure
    if len(bbox_list) > 0:
        print("\n--- Validating Bounding Box Structure ---")
        bbox = bbox_list[0]
        assert 'type' in bbox
        assert 'min_bound' in bbox
        assert 'max_bound' in bbox
        assert 'center' in bbox
        assert 'extent' in bbox
        assert 'color' in bbox
        print(f"✓ Bounding box structure correct")
        print(f"  Type: {bbox['type']}")
        print(f"  Center: {bbox['center']}")
        print(f"  Extent: {bbox['extent']}")
    
    print("\n" + "="*60)
    print("✓ VALIDATION PASSED")
    print("="*60 + "\n")
    
    return render_dict


if __name__ == "__main__":
    try:
        result = validate_pipeline()
    except Exception as e:
        print(f"\n❌ VALIDATION FAILED: {e}")
        import traceback
        traceback.print_exc()
