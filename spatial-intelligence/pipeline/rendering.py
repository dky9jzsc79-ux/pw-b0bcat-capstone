"""
Render dictionary generation for visualization.

Stage 6 of the PointCloud processing pipeline.

Output Format:
- All coordinates in meters (1.0 = 1 meter)
- Operational range: 30m
- Visualization axes: X/Y ±15m, Z 0-10m
"""

import numpy as np
import open3d as o3d


def generate_render_dict(ground_PC, noise_PC, bounding_box_list, hazard_summary, plane_equation, 
                        reliability_warning=False, verbose=True, cluster_list=None, negative_PC=None):
    """
    Execute Stage 6: Output Generation.
    
    Assembles all pipeline results into a render dictionary for the interface subsystem.
    Converts Open3D PointClouds to NumPy arrays and packages metadata for matplotlib/tkinter.
    
    Args:
        ground_PC: Open3D PointCloud of ground plane
        noise_PC: Open3D PointCloud of noise points from DBSCAN
        bounding_box_list: List of dicts with hazard bounding box info from Stage 5
        hazard_summary: dict with hazard counts and metadata from Stage 5
        plane_equation: NumPy array [a, b, c, d] of ground plane equation
        reliability_warning: Boolean flag if ground plane may be unreliable
        verbose: Print detailed output (default: True)
        cluster_list: List of Open3D PointClouds for rock clusters (optional)
        negative_PC: Open3D PointCloud of negative points below ground (optional)
    
    Returns:
        dict: render_dict with keys:
            - 'ground_points': Nx3 NumPy array (x, y, z)
            - 'ground_colors': Nx3 NumPy array (r, g, b) - blue
            - 'noise_points': Nx3 NumPy array (x, y, z)
            - 'noise_colors': Nx3 NumPy array (r, g, b) - grey
            - 'bounding_boxes': List of dicts with min/max bounds, center, extent, color
            - 'hazard_summary': dict with hazard counts and analysis results
            - 'plane_equation': dict with coefficients and normal vector
    """
    
    if verbose:
        print(f"\nStage 6: Output Generation")
    
    render_dict = {}
    
    # 1. Ground plane - convert to numpy arrays with RGB colors
    ground_points = np.asarray(ground_PC.points)
    ground_colors = np.tile([0.2, 0.4, 0.8], (len(ground_points), 1))  # Blue
    render_dict['ground_points'] = ground_points  # Nx3 array (x, y, z)
    render_dict['ground_colors'] = ground_colors  # Nx3 array (r, g, b)
    if verbose:
        print(f"  ✓ Ground plane: {len(ground_points)} points (blue)")
    
    # 2. Noise/Hazard points - combine DBSCAN noise + cluster points + negative points
    # Start with DBSCAN noise points
    all_noise_points = [np.asarray(noise_PC.points)] if len(noise_PC.points) > 0 else []
    
    # Add all cluster points (rocks)
    if cluster_list:
        for cluster_pc in cluster_list:
            if len(cluster_pc.points) > 0:
                all_noise_points.append(np.asarray(cluster_pc.points))
    
    # Add negative points (crater walls)
    if negative_PC is not None and len(negative_PC.points) > 0:
        all_noise_points.append(np.asarray(negative_PC.points))
    
    # Combine all noise/hazard points
    if all_noise_points:
        noise_points = np.vstack(all_noise_points)
    else:
        noise_points = np.empty((0, 3))
    
    noise_colors = np.tile([0.5, 0.5, 0.5], (len(noise_points), 1))  # Grey
    render_dict['noise_points'] = noise_points  # Nx3 array (x, y, z)
    render_dict['noise_colors'] = noise_colors  # Nx3 array (r, g, b)
    if verbose:
        dbscan_noise = len(noise_PC.points)
        cluster_pts = sum(len(c.points) for c in cluster_list) if cluster_list else 0
        negative_pts = len(negative_PC.points) if negative_PC else 0
        print(f"  ✓ Hazard points: {len(noise_points)} total (grey)")
        print(f"    - DBSCAN noise: {dbscan_noise}")
        print(f"    - Cluster points: {cluster_pts}")
        print(f"    - Negative points: {negative_pts}")
    
    # 3. Add bounding boxes from Stage 5 (already in correct format)
    render_dict['bounding_boxes'] = bounding_box_list
    
    if verbose:
        for bbox in bounding_box_list:
            if bbox['type'] == 'rock':
                center = bbox['center']
                extent = bbox['extent']
                print(f"  ✓ Rock hazard: BBox at ({center[0]:.2f}, {center[1]:.2f}, {center[2]:.2f})")
                print(f"    Dimensions: {extent[0]:.2f}m × {extent[1]:.2f}m × {extent[2]:.2f}m (W×D×H)")
            elif bbox['type'] == 'crater':
                center = bbox['center']
                grid_loc = bbox['grid_location']
                depth = bbox['depth']
                print(f"  ✓ Crater hazard: BBox at ({center[0]:.2f}, {center[1]:.2f}, {center[2]:.2f})")
                print(f"    Grid location: ({grid_loc[0]}, {grid_loc[1]})")
                print(f"    Max depth: {depth:.3f}m")
    
    # 4. Add hazard metadata
    render_dict['hazard_summary'] = hazard_summary
    
    # 4.5 Add reliability warning flag
    render_dict['reliability_warning'] = reliability_warning
    
    # 5. Add plane equation for reference (for drawing plane in 3D view)
    render_dict['plane_equation'] = {
        'coefficients': [float(x) for x in plane_equation],  # [a, b, c, d]
        'normal': [float(plane_equation[0]), float(plane_equation[1]), float(plane_equation[2])]
    }
    
    if verbose:
        print(f"\n  === RENDER DICTIONARY ASSEMBLED ===")
        print(f"  Contents:")
        print(f"    - ground_points: {len(ground_points)} × 3 array")
        print(f"    - ground_colors: {len(ground_points)} × 3 array")
        print(f"    - noise_points: {len(noise_points)} × 3 array")
        print(f"    - noise_colors: {len(noise_points)} × 3 array")
        print(f"    - bounding_boxes: {len(bounding_box_list)} hazard boxes")
        print(f"    - hazard_summary: {hazard_summary['total_hazards']} total hazards")
        print(f"      • Slope: {'HAZARDOUS' if hazard_summary['slope_hazard'] else 'SAFE'} ({hazard_summary['slope_angle_deg']:.1f}°)")
        print(f"      • Craters: {hazard_summary.get('num_crater_hazards', int(hazard_summary['crater_detected']))}")
        print(f"      • Rocks: {hazard_summary['num_rock_hazards']}")
        print(f"    - plane_equation: coefficients and normal vector")
        
        print(f"\n  Data types (matplotlib/tkinter compatible):")
        print(f"    - All point clouds: NumPy arrays")
        print(f"    - All colors: NumPy arrays (RGB values 0-1)")
        print(f"    - Bounding boxes: Python dicts with min/max bounds as lists")
        print(f"    - Metadata: Python primitives (bool, int, float)")
        
        print(f"\n  ✓ Stage 6 complete: Render dictionary ready for interface subsystem")
    
    return render_dict


def generate_dbscan_only_render_dict(cluster_list, noise_PC, verbose=True):
    """
    Create a render dictionary from DBSCAN-only pipeline results.

    In this mode there is no ground plane segmentation and no negative hazard
    detection.  All original points have been partitioned by DBSCAN into
    clusters (potential objects) and noise (unclustered points).

    Cluster points are coloured per-cluster using a simple colour wheel;
    noise points are rendered in grey.

    Args:
        cluster_list: List of Open3D PointClouds (one per DBSCAN cluster).
        noise_PC: Open3D PointCloud of noise points (DBSCAN label -1).
        verbose: Print a short status line (default: True).

    Returns:
        dict: render_dict compatible with the streaming GUI.
    """
    # Build per-cluster colour array
    CLUSTER_COLOURS = [
        [1.0, 0.0, 0.0],   # red
        [0.0, 1.0, 0.0],   # green
        [0.0, 0.5, 1.0],   # blue
        [1.0, 1.0, 0.0],   # yellow
        [1.0, 0.0, 1.0],   # magenta
        [0.0, 1.0, 1.0],   # cyan
        [1.0, 0.5, 0.0],   # orange
        [0.5, 0.0, 1.0],   # purple
    ]

    cluster_point_arrays = []
    cluster_color_arrays = []
    for idx, cluster_pc in enumerate(cluster_list):
        pts = np.asarray(cluster_pc.points)
        if len(pts) == 0:
            continue
        colour = CLUSTER_COLOURS[idx % len(CLUSTER_COLOURS)]
        cluster_point_arrays.append(pts)
        cluster_color_arrays.append(np.tile(colour, (len(pts), 1)))

    if cluster_point_arrays:
        all_cluster_pts = np.vstack(cluster_point_arrays)
        all_cluster_clr = np.vstack(cluster_color_arrays)
    else:
        all_cluster_pts = np.empty((0, 3))
        all_cluster_clr = np.empty((0, 3))

    noise_points = np.asarray(noise_PC.points)
    noise_colors = np.tile([0.5, 0.5, 0.5], (len(noise_points), 1))

    # Put noise in ground_points (rendered first / larger layer) and clusters
    # in noise_points (rendered on top) so clusters stand out visually.
    render_dict = {
        'ground_points': noise_points,
        'ground_colors': noise_colors,
        'noise_points': all_cluster_pts,
        'noise_colors': all_cluster_clr,
        'bounding_boxes': [],
        'hazard_summary': {
            'total_hazards': 0,
            'slope_hazard': False,
            'slope_angle_deg': 0.0,
            'crater_detected': False,
            'num_crater_hazards': 0,
            'num_rock_hazards': len(cluster_list),
        },
        'plane_equation': {
            'coefficients': [0.0, 0.0, 1.0, 0.0],
            'normal': [0.0, 0.0, 1.0],
        },
        'reliability_warning': False,
    }

    if verbose:
        print(f"\n  === RENDER DICTIONARY ASSEMBLED (DBSCAN-Only) ===")
        print(f"  Clusters: {len(cluster_list)} ({len(all_cluster_pts)} pts)")
        print(f"  Noise:    {len(noise_points)} pts")

    return render_dict


def generate_passthrough_render_dict(pcd_frame, verbose=True):
    """
    Create a render dictionary directly from a raw Open3D PointCloud,
    bypassing all spatial-intelligence pipeline processing.

    This is used for the ``--passthrough`` mode where the operator wants to
    see raw sensor data without ground-plane segmentation, clustering, or
    hazard detection.

    Args:
        pcd_frame: Open3D PointCloud with points set.
        verbose: Print a short status line (default: True).

    Returns:
        dict: render_dict compatible with the streaming GUI, containing:
            - 'ground_points' / 'ground_colors': raw points rendered in cyan
            - 'noise_points' / 'noise_colors': empty arrays
            - 'bounding_boxes': empty list
            - 'hazard_summary': stub with zero hazards
            - 'plane_equation': identity stub
            - 'reliability_warning': False
    """
    points = np.asarray(pcd_frame.points)
    colors = np.tile([1.0, 0.2, 0.0], (len(points), 1))  # Bright red-orange

    render_dict = {
        'ground_points': points,
        'ground_colors': colors,
        'ground_point_size': 30,
        'noise_points': np.empty((0, 3)),
        'noise_colors': np.empty((0, 3)),
        'bounding_boxes': [],
        'hazard_summary': {
            'total_hazards': 0,
            'slope_hazard': False,
            'slope_angle_deg': 0.0,
            'crater_detected': False,
            'num_crater_hazards': 0,
            'num_rock_hazards': 0,
        },
        'plane_equation': {
            'coefficients': [0.0, 0.0, 1.0, 0.0],
            'normal': [0.0, 0.0, 1.0],
        },
        'reliability_warning': False,
    }

    if verbose:
        print(f"  ✓ Passthrough: {len(points)} raw points (no processing)")

    return render_dict
