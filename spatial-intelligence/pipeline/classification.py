"""
Hazard classification and bounding box generation.

Stage 5 of the PointCloud processing pipeline.

Detection Thresholds (TDC-86 spec):
- All spatial values in meters (1.0 = 1 meter)
- Minimum hazard size: 20cm (0.20m)
- Slope/incline threshold: 35°
- Voxel grid resolution: 4cm (0.04m)
"""

import numpy as np


def classify_hazards(positive_cluster_list, depth_map_array, plane_equation, grid_metadata, config, verbose=True):
    """
    Execute Stage 5: Hazard Classification.
    
    Analyzes ground plane slope, detects craters from depth map, and identifies rock hazards
    from clusters. Generates bounding boxes for all detected hazards.
    
    Args:
        positive_cluster_list: List of Open3D PointCloud objects (rock candidates)
        depth_map_array: 1D NumPy array of depth values from Stage 4
        plane_equation: NumPy array [a, b, c, d] of ground plane equation
        grid_metadata: dict with grid dimensions and voxel parameters from Stage 4
        config: Configuration dictionary with 'thresholds' section
        verbose: If True, print detailed progress information
    
    Returns:
        tuple: (bounding_box_list, hazard_summary)
            - bounding_box_list: List of dicts with hazard bounding box info
            - hazard_summary: dict with 'slope_hazard', 'slope_angle_deg', 
                            'crater_detected', 'num_rock_hazards', 'total_hazards'
    """
    
    if verbose:
        print(f"\nStage 5: Hazard Classification")
    
    # Unpack grid metadata
    grid_x_size = grid_metadata['grid_x_size']
    grid_y_size = grid_metadata['grid_y_size']
    min_bound = grid_metadata['min_bound']
    height_map_2d = grid_metadata['height_map_2d']
    voxel_size = grid_metadata['voxel_size']
    crater_grid_x = grid_metadata['crater_grid_x']
    crater_grid_y = grid_metadata['crater_grid_y']
    
    # ========== Slope Analysis ==========
    
    a, b, c, d = plane_equation
    normal_vector = np.array([a, b, c])
    z_axis = np.array([0, 0, 1])
    cos_angle = np.dot(normal_vector, z_axis) / (np.linalg.norm(normal_vector) * np.linalg.norm(z_axis))
    slope_angle_deg = np.degrees(np.arccos(np.clip(cos_angle, -1.0, 1.0)))
    slope_threshold = config['thresholds']['slope_degrees']
    slope_hazard = slope_angle_deg > slope_threshold
    
    if verbose:
        print(f"  Slope Analysis:")
        print(f"    Ground plane normal: [{a:.4f}, {b:.4f}, {c:.4f}]")
        print(f"    Slope angle: {slope_angle_deg:.2f}°")
        print(f"    Slope hazard (>{slope_threshold}°): {slope_hazard}")
    
    # ========== Crater Detection ==========
    
    crater_threshold_m = config['thresholds']['depth_threshold']
    crater_detected = np.any(depth_map_array > crater_threshold_m)
    max_crater_depth = np.max(depth_map_array)
    
    if verbose:
        print(f"  Crater Detection:")
        print(f"    Depth threshold: {crater_threshold_m}m")
        print(f"    Max depth found: {max_crater_depth:.3f}m")
        print(f"    Crater hazard detected: {crater_detected}")
        
        if crater_detected:
            crater_cells = np.sum(depth_map_array > crater_threshold_m)
            print(f"    Hazardous cells: {crater_cells} exceeding threshold")
    
    # ========== Rock Detection ==========
    
    rock_clusters = []
    hazard_width = config['thresholds']['hazard_width']
    # TDC-86 spec: minimum hazard size is 20cm (0.20m)
    min_hazard_size = config['thresholds'].get('min_hazard_size', 0.20)
    min_rock_height = min_hazard_size  # Height threshold from spec
    min_rock_width = min_hazard_size   # Width threshold from spec
    
    for idx, cluster_pc in enumerate(positive_cluster_list):
        bbox = cluster_pc.get_axis_aligned_bounding_box()
        extent = bbox.get_extent()
        
        # Rock criteria: height AND width must exceed minimum hazard size (20cm)
        is_rock = extent[2] > min_rock_height and max(extent[0], extent[1]) > min_rock_width
        
        if is_rock:
            rock_clusters.append({
                'index': idx,
                'bbox': bbox,
                'extent': extent,
                'volume': np.prod(extent)
            })
    
    if verbose:
        print(f"  Rock Detection:")
        print(f"    Total clusters analyzed: {len(positive_cluster_list)}")
        print(f"    Rock hazards detected: {len(rock_clusters)}")
        
        for rock in rock_clusters:
            ext = rock['extent']
            print(f"      Cluster {rock['index']}: {ext[0]:.2f}×{ext[1]:.2f}×{ext[2]:.2f}m (Volume: {rock['volume']:.4f}m³)")
    
    # ========== Generate Bounding Box List ==========
    
    bounding_box_list = []
    
    # Add rock hazard bounding boxes (red)
    for rock in rock_clusters:
        bbox = rock['bbox']
        min_bound_rock = np.asarray(bbox.get_min_bound())
        max_bound_rock = np.asarray(bbox.get_max_bound())
        center = np.asarray(bbox.get_center())
        extent = rock['extent']
        
        bounding_box_list.append({
            'type': 'rock',
            'min_bound': min_bound_rock.tolist(),
            'max_bound': max_bound_rock.tolist(),
            'center': center.tolist(),
            'extent': extent.tolist(),
            'volume': rock['volume'],
            'color': [1.0, 0.0, 0.0]  # RGB red
        })
    
    # Add crater bounding box (orange) if detected
    if crater_detected:
        # Convert grid coordinates to world coordinates (center of voxel)
        crater_world_x = min_bound[0] + (crater_grid_x + 0.5) * voxel_size
        crater_world_y = min_bound[1] + (crater_grid_y + 0.5) * voxel_size
        
        # Get the Z coordinate from the height map at this location
        crater_world_z = height_map_2d[crater_grid_y, crater_grid_x] if not np.isnan(height_map_2d[crater_grid_y, crater_grid_x]) else min_bound[2]
        
        # Create a bounding box around the crater area
        crater_size = hazard_width
        crater_depth = max_crater_depth
        
        crater_min_bound = [crater_world_x - crater_size/2, crater_world_y - crater_size/2, crater_world_z - crater_depth]
        crater_max_bound = [crater_world_x + crater_size/2, crater_world_y + crater_size/2, crater_world_z]
        crater_center = [crater_world_x, crater_world_y, crater_world_z - crater_depth/2]
        
        bounding_box_list.append({
            'type': 'crater',
            'min_bound': crater_min_bound,
            'max_bound': crater_max_bound,
            'center': crater_center,
            'extent': [crater_size, crater_size, crater_depth],
            'depth': crater_depth,
            'grid_location': [int(crater_grid_x), int(crater_grid_y)],
            'color': [1.0, 0.5, 0.0]  # RGB orange
        })
    
    # ========== Hazard Summary ==========
    
    hazard_count = int(slope_hazard) + int(crater_detected) + len(rock_clusters)
    
    hazard_summary = {
        'slope_hazard': bool(slope_hazard),
        'slope_angle_deg': float(slope_angle_deg),
        'crater_detected': bool(crater_detected),
        'num_rock_hazards': len(rock_clusters),
        'total_hazards': hazard_count
    }
    
    if verbose:
        print(f"  ✓ Stage 5 complete: {hazard_count} total hazards classified")
        print(f"    - Slope hazards: {int(slope_hazard)}")
        print(f"    - Crater hazards: {int(crater_detected)}")
        print(f"    - Rock hazards: {len(rock_clusters)}")
    
    return bounding_box_list, hazard_summary
