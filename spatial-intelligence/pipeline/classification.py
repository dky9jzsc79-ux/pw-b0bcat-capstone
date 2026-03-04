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
from scipy.ndimage import label, find_objects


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
    ground_coverage_ratio = grid_metadata.get('ground_coverage_ratio', 1.0)
    
    # Minimum ground coverage threshold for reliable crater detection (ADR-014)
    # Below 5% coverage, data is too sparse to distinguish real craters from noise
    min_coverage_for_crater = 0.05  # 5% minimum per ADR-014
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
    min_hazard_size = config['thresholds'].get('min_hazard_size', 0.20)
    
    # Check if ground coverage is sufficient for reliable crater detection
    crater_regions = []
    if ground_coverage_ratio < min_coverage_for_crater:
        if verbose:
            print(f"  Crater Detection:")
            print(f"    SKIPPED: Ground coverage {ground_coverage_ratio*100:.1f}% < {min_coverage_for_crater*100:.0f}% minimum")
            print(f"    (Data too sparse for reliable crater detection)")
    else:
        # Reshape depth map to 2D for connected component analysis
        depth_map_2d = depth_map_array.reshape((grid_y_size, grid_x_size))
        
        # Create binary mask of cells exceeding depth threshold
        crater_mask = depth_map_2d > crater_threshold_m
        
        # Find connected components (separate crater regions)
        labeled_craters, num_crater_regions = label(crater_mask)
        
        if verbose:
            print(f"  Crater Detection:")
            print(f"    Ground coverage: {ground_coverage_ratio*100:.1f}%")
            print(f"    Depth threshold: {crater_threshold_m}m")
            print(f"    Max depth found: {np.max(depth_map_2d):.3f}m")
            print(f"    Connected crater regions found: {num_crater_regions}")
        
        # Analyze each crater region
        crater_slices = find_objects(labeled_craters)
        
        for region_idx, slices in enumerate(crater_slices):
            if slices is None:
                continue
            
            region_label = region_idx + 1  # Labels are 1-indexed
            region_mask = labeled_craters == region_label
            
            # Get grid coordinates of this crater region
            y_indices, x_indices = np.where(region_mask)
            
            # Compute region extent in grid cells
            grid_x_min, grid_x_max = x_indices.min(), x_indices.max()
            grid_y_min, grid_y_max = y_indices.min(), y_indices.max()
            
            # Compute physical dimensions
            width_m = (grid_x_max - grid_x_min + 1) * voxel_size
            height_m = (grid_y_max - grid_y_min + 1) * voxel_size
            diameter_m = max(width_m, height_m)
            
            # Get max depth within this region
            region_depths = depth_map_2d[region_mask]
            max_depth = np.max(region_depths)
            
            # Find location of max depth within region
            max_depth_idx = np.argmax(region_depths)
            max_depth_y = y_indices[max_depth_idx]
            max_depth_x = x_indices[max_depth_idx]
            
            # Minimum cell count for valid crater (prevents noise artifacts)
            # For 20cm minimum hazard at 4cm voxels: (0.20/0.04)^2 * π/4 ≈ 20 cells
            min_cells_for_hazard = int((min_hazard_size / voxel_size) ** 2 * 0.5)  # ~50% fill
            min_cells_for_hazard = max(min_cells_for_hazard, 10)  # At least 10 cells
            
            # Filter by minimum hazard size AND minimum cell count
            num_cells = len(x_indices)
            if diameter_m >= min_hazard_size and num_cells >= min_cells_for_hazard:
                crater_regions.append({
                    'label': region_label,
                    'grid_x_min': int(grid_x_min),
                    'grid_x_max': int(grid_x_max),
                    'grid_y_min': int(grid_y_min),
                    'grid_y_max': int(grid_y_max),
                    'max_depth_x': int(max_depth_x),
                    'max_depth_y': int(max_depth_y),
                    'width_m': width_m,
                    'height_m': height_m,
                    'diameter_m': diameter_m,
                    'max_depth': max_depth,
                    'num_cells': num_cells
                })
                
                if verbose:
                    print(f"    Crater {region_label}: {width_m:.2f}×{height_m:.2f}m, depth={max_depth:.3f}m, cells={num_cells}")
            else:
                if verbose:
                    if diameter_m < min_hazard_size:
                        print(f"    Crater {region_label}: FILTERED (diameter {diameter_m:.2f}m < {min_hazard_size}m minimum)")
                    else:
                        print(f"    Crater {region_label}: FILTERED (cells {num_cells} < {min_cells_for_hazard} minimum for sparse data)")
        
        if verbose:
            print(f"    Crater hazards detected: {len(crater_regions)}")
    
    crater_detected = len(crater_regions) > 0
    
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
            'color': [1.0, 0.0, 0.0],  # RGB red
            'track_id': None,
        })
    
    # Add crater bounding boxes (orange) for each detected crater region
    for crater in crater_regions:
        # Convert grid coordinates to world coordinates
        # Use the full extent of the crater region
        crater_world_x_min = min_bound[0] + crater['grid_x_min'] * voxel_size
        crater_world_x_max = min_bound[0] + (crater['grid_x_max'] + 1) * voxel_size
        crater_world_y_min = min_bound[1] + crater['grid_y_min'] * voxel_size
        crater_world_y_max = min_bound[1] + (crater['grid_y_max'] + 1) * voxel_size
        
        # Get the Z coordinate from the height map at the max depth location
        crater_z = height_map_2d[crater['max_depth_y'], crater['max_depth_x']]
        if np.isnan(crater_z):
            crater_z = min_bound[2]
        
        # Bounding box extends from crater bottom to surface
        crater_min_bound = [
            crater_world_x_min, 
            crater_world_y_min, 
            crater_z - crater['max_depth']
        ]
        crater_max_bound = [
            crater_world_x_max, 
            crater_world_y_max, 
            crater_z
        ]
        crater_center = [
            (crater_world_x_min + crater_world_x_max) / 2,
            (crater_world_y_min + crater_world_y_max) / 2,
            crater_z - crater['max_depth'] / 2
        ]
        
        bounding_box_list.append({
            'type': 'crater',
            'min_bound': crater_min_bound,
            'max_bound': crater_max_bound,
            'center': crater_center,
            'extent': [crater['width_m'], crater['height_m'], crater['max_depth']],
            'depth': crater['max_depth'],
            'diameter': crater['diameter_m'],
            'grid_location': [crater['max_depth_x'], crater['max_depth_y']],
            'num_cells': crater['num_cells'],
            'color': [1.0, 0.5, 0.0],  # RGB orange
            'track_id': None,
        })
    
    # ========== Hazard Summary ==========
    
    num_crater_hazards = len(crater_regions)
    hazard_count = int(slope_hazard) + num_crater_hazards + len(rock_clusters)
    
    hazard_summary = {
        'slope_hazard': bool(slope_hazard),
        'slope_angle_deg': float(slope_angle_deg),
        'crater_detected': bool(crater_detected),
        'num_crater_hazards': num_crater_hazards,
        'num_rock_hazards': len(rock_clusters),
        'total_hazards': hazard_count
    }
    
    if verbose:
        print(f"  ✓ Stage 5 complete: {hazard_count} total hazards classified")
        print(f"    - Slope hazards: {int(slope_hazard)}")
        print(f"    - Crater hazards: {num_crater_hazards}")
        print(f"    - Rock hazards: {len(rock_clusters)}")
    
    return bounding_box_list, hazard_summary
