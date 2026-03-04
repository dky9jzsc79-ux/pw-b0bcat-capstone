"""
Positive and negative hazard detection.

Stages 3 & 4 of the PointCloud processing pipeline.

Spatial Parameters (TDC-86 spec):
- All values in meters (1.0 = 1 meter)
- Voxel size: 4cm (0.04m)
- Max operational range: 30m
- Minimum detectable hazard: 20cm (0.20m)
- Uses sparse grid representation to handle 30m range efficiently
"""

import numpy as np
import open3d as o3d
from scipy.ndimage import grey_dilation


def detect_positive_hazards(positive_points_PC, config, verbose=True):
    """
    Execute Stage 3: Positive Hazard Detection (DBSCAN clustering).
    
    Clusters above-ground points to identify potential rock hazards.
    
    Args:
        positive_points_PC: Open3D PointCloud of points above ground plane
        config: Configuration dictionary with 'dbscan' section
        verbose: If True, print detailed progress information
    
    Returns:
        tuple: (positive_cluster_list, noise_PC)
            - positive_cluster_list: List of Open3D PointCloud objects (one per cluster)
            - noise_PC: Open3D PointCloud of noise points (label -1)
    """
    
    if verbose:
        print(f"\nStage 3: Positive Hazard Detection")
    
    # Extract DBSCAN parameters from config
    eps = config['dbscan']['eps']
    min_points = config['dbscan']['min_points']
    
    if verbose:
        print(f"  DBSCAN parameters: eps={eps}, min_points={min_points}")
        print(f"  Positive points to cluster: {len(positive_points_PC.points)}")
    
    # Run DBSCAN clustering on positive points
    labels_array = np.array(positive_points_PC.cluster_dbscan(
        eps=eps,
        min_points=min_points,
        print_progress=False
    ))
    
    # Count clusters and noise
    num_clusters = len(set(labels_array)) - (1 if -1 in labels_array else 0)
    num_noise = np.sum(labels_array == -1)
    
    if verbose:
        print(f"  Number of clusters: {num_clusters}")
        print(f"  Number of noise points: {num_noise}")
    
    # Post-DBSCAN cluster grouping
    positive_cluster_list = []
    noise_PC = o3d.geometry.PointCloud()
    
    # Group points by label
    for label_id in range(-1, num_clusters):
        indices = np.where(labels_array == label_id)[0]
        
        if label_id == -1:
            # Noise points
            if len(indices) > 0:
                noise_PC = positive_points_PC.select_by_index(indices.tolist())
                if verbose:
                    print(f"  Noise: {len(noise_PC.points)} points")
        else:
            # Cluster points
            if len(indices) > 0:
                cluster_pc = positive_points_PC.select_by_index(indices.tolist())
                positive_cluster_list.append(cluster_pc)
                if verbose:
                    print(f"  Cluster {label_id}: {len(cluster_pc.points)} points")
    
    if verbose:
        print(f"  ✓ Stage 3 complete: Found {num_clusters} cluster(s) with {num_noise} noise point(s)")
    
    return positive_cluster_list, noise_PC


def detect_negative_hazards(ground_PC, negative_points_PC, plane_equation, config, verbose=True):
    """
    DEPRECATED — Execute Stage 4: Negative Hazard Detection (Hybrid Depth Map).

    .. deprecated::
        This function is superseded by ``differential_analysis.cluster_negative_hazards()``
        (Alt A) and ``differential_analysis.cluster_cold_regions()`` (Alt B) in Phase 2.
        It is no longer called by the active pipeline flow.

    Builds a depth map from ground points, adds partial measurements from negative points,
    generates a baseline via grey dilation, and infers unseen areas to detect craters.
    
    Args:
        ground_PC: Open3D PointCloud of ground plane
        negative_points_PC: Open3D PointCloud of points below ground plane
        plane_equation: NumPy array [a, b, c, d] of ground plane equation
        config: Configuration dictionary with 'thresholds' section
        verbose: If True, print detailed progress information
    
    Returns:
        tuple: (depth_map_array, grid_metadata)
            - depth_map_array: 1D NumPy array of depth values (flattened 2D grid)
            - grid_metadata: dict with 'grid_x_size', 'grid_y_size', 'min_bound', 
                           'height_map_2d', 'voxel_size', 'crater_grid_x', 'crater_grid_y'
    """
    
    if verbose:
        print(f"\nStage 4: Negative Hazard Detection (Hybrid Depth Map)")
    
    # Parameters from config
    voxel_size = config['thresholds']['voxel_size']
    depth_window_m = config['thresholds']['depth_window']
    depth_threshold = config['thresholds']['depth_threshold']
    
    # 1) Height map from ground_PC only
    if verbose:
        print("  1. Quantizing ground points into height map grid...")
    
    ground_points = np.asarray(ground_PC.points)
    assert ground_points.size > 0, "No ground points available"
    
    min_xy = ground_points[:, :2].min(axis=0)
    max_xy = ground_points[:, :2].max(axis=0)
    
    grid_x_size = int(np.floor((max_xy[0] - min_xy[0]) / voxel_size)) + 1
    grid_y_size = int(np.floor((max_xy[1] - min_xy[1]) / voxel_size)) + 1
    
    min_bound = np.array([min_xy[0], min_xy[1], ground_points[:, 2].min()])
    
    x_indices = np.floor((ground_points[:, 0] - min_bound[0]) / voxel_size).astype(int)
    y_indices = np.floor((ground_points[:, 1] - min_bound[1]) / voxel_size).astype(int)
    
    x_indices = np.clip(x_indices, 0, grid_x_size - 1)
    y_indices = np.clip(y_indices, 0, grid_y_size - 1)
    
    height_map_2d = np.full((grid_y_size, grid_x_size), np.nan, dtype=float)
    sum_map = np.zeros((grid_y_size, grid_x_size), dtype=float)
    count_map = np.zeros((grid_y_size, grid_x_size), dtype=int)
    
    for xi, yi, z in zip(x_indices, y_indices, ground_points[:, 2]):
        sum_map[yi, xi] += z
        count_map[yi, xi] += 1
    
    mask = count_map > 0
    height_map_2d[mask] = sum_map[mask] / count_map[mask]
    
    initial_holes = int(np.sum(~mask))
    if verbose:
        print(f"     Grid: {grid_x_size}x{grid_y_size} cells, ground covered: {int(np.sum(mask))}, NaN holes: {initial_holes}")
    
    # 2) Project negative_points_PC measurements
    if verbose:
        print("  2. Projecting partial negative measurements into height map...")
    neg_points = np.asarray(negative_points_PC.points)
    measurements_added = 0
    
    if neg_points.size > 0:
        nx = np.floor((neg_points[:, 0] - min_bound[0]) / voxel_size).astype(int)
        ny = np.floor((neg_points[:, 1] - min_bound[1]) / voxel_size).astype(int)
        in_bounds = (nx >= 0) & (nx < grid_x_size) & (ny >= 0) & (ny < grid_y_size)
        nx = nx[in_bounds]
        ny = ny[in_bounds]
        nz = neg_points[in_bounds, 2]
        
        for xi, yi, z in zip(nx, ny, nz):
            if np.isnan(height_map_2d[yi, xi]):
                height_map_2d[yi, xi] = z
                measurements_added += 1
            else:
                if z < height_map_2d[yi, xi]:
                    height_map_2d[yi, xi] = z
    
    if verbose:
        print(f"     Partial measurements added: {measurements_added}")
    
    # 3) Generate baseline map via grey_dilation with slope compensation
    # Per ADR-005: The baseline should represent the expected surface WITHOUT craters.
    # For sloped terrain, pure dilation exaggerates depths on the low side.
    # Solution: Compute deviation from plane, dilate that, then add back plane heights.
    if verbose:
        print("  3. Generating baseline map via grey_dilation (slope-compensated)...")
    
    window_size_vox = max(1, int(round(depth_window_m / voxel_size)))
    if window_size_vox % 2 == 0:
        window_size_vox += 1
    if verbose:
        print(f"     Dilation window: {depth_window_m:.2f} m = {window_size_vox} cells")
    
    # Compute expected plane heights for all grid cells
    a, b, c, d = plane_equation
    yi_grid, xi_grid = np.mgrid[0:grid_y_size, 0:grid_x_size]
    world_x_grid = min_bound[0] + xi_grid * voxel_size
    world_y_grid = min_bound[1] + yi_grid * voxel_size
    
    if abs(c) < 1e-8:
        plane_z_grid = np.full((grid_y_size, grid_x_size), np.median(ground_points[:, 2]))
    else:
        plane_z_grid = -(a * world_x_grid + b * world_y_grid + d) / c
    
    # Fill NaN cells with plane estimates for dilation input
    height_map_for_dilation = height_map_2d.copy()
    nan_mask_for_filling = np.isnan(height_map_for_dilation)
    if np.any(nan_mask_for_filling):
        height_map_for_dilation[nan_mask_for_filling] = plane_z_grid[nan_mask_for_filling]
        if verbose:
            print(f"     Filled {int(np.sum(nan_mask_for_filling))} NaN cells with plane estimates")
    
    # Compute deviation from plane (positive = above plane, negative = below)
    deviation_map = height_map_for_dilation - plane_z_grid
    
    # Apply dilation to the deviation map (finds local maximum deviation above plane)
    # This isolates craters (negative deviations) from slope effects
    deviation_dilated = grey_dilation(deviation_map, size=(window_size_vox, window_size_vox))
    
    # Baseline = plane + dilated deviation (what surface would be without craters)
    baseline_map_2d = plane_z_grid + deviation_dilated
    
    # Track which cells have actual measurements (ground or negative points)
    measured_cells = ~np.isnan(height_map_2d)
    
    # 4) Initial depth map (baseline - measured heights)
    if verbose:
        print("  4. Computing initial depth map...")
    
    depth_map_init = baseline_map_2d - height_map_2d
    nan_mask = np.isnan(depth_map_init)
    
    if verbose:
        print(f"     Measured cells: {int(np.sum(measured_cells))}")
        print(f"     Unmeasured cells (NaN): {int(np.sum(nan_mask))}")
    
    # 5) Handle NaN and depth map processing (ADR-005 compliance)
    # Key insight per ADR-005: Only cells with ACTUAL MEASUREMENTS showing depth
    # below baseline should indicate craters. NaN cells are UNKNOWN, not hazards.
    # 
    # However, crater walls are often sparse - measured points have gaps between them.
    # To properly detect a contiguous crater region from sparse measurements:
    # 1. Compute depth only where we have measurements
    # 2. Apply small dilation to bridge tiny gaps between measured crater points
    # 3. Keep zeros for truly unmeasured regions (no hazard inference)
    if verbose:
        print("  5. Processing depth map with measurement awareness...")
    
    depth_map_2d = depth_map_init.copy()
    
    # Clamp negative depths to zero (baseline below actual = not a crater)
    depth_map_2d = np.maximum(np.nan_to_num(depth_map_2d, nan=0.0), 0.0)
    
    # Apply morphological closing to bridge gaps between sparse crater measurements
    # This connects nearby depth-exceeding cells without creating false positives in 
    # regions with no measurements at all.
    # Kernel size should be ~2x the expected gap between sparse measurements
    # Configurable via thresholds.closing_kernel (default 7)
    from scipy.ndimage import grey_dilation as depth_dilation, grey_erosion
    closing_kernel = config['thresholds'].get('closing_kernel', 7)
    if closing_kernel % 2 == 0:
        closing_kernel += 1  # ensure odd
    depth_dilated = depth_dilation(depth_map_2d, size=(closing_kernel, closing_kernel))
    depth_closed = grey_erosion(depth_dilated, size=(closing_kernel, closing_kernel))
    
    # Only use the closed result where original had some signal nearby
    # Use same kernel to track measurement proximity
    measurement_dilated = grey_dilation(measured_cells.astype(float), size=(closing_kernel, closing_kernel)) > 0
    depth_map_2d = np.where(measurement_dilated, depth_closed, 0.0)
    
    depth_map_array = depth_map_2d.flatten()
    
    # Find crater location for Stage 5
    max_idx_flat = int(np.argmax(depth_map_2d))
    crater_grid_y, crater_grid_x = np.unravel_index(max_idx_flat, depth_map_2d.shape)
    
    # Calculate ground coverage ratio for reliability assessment
    total_cells = grid_x_size * grid_y_size
    ground_coverage_ratio = np.sum(measured_cells) / total_cells if total_cells > 0 else 0.0
    
    if verbose:
        print(f"  ✓ Stage 4 complete: Hybrid depth map computed")
        print(f"     Depth map size: {depth_map_2d.shape[1]} x {depth_map_2d.shape[0]} = {depth_map_2d.size}")
        print(f"     Ground coverage: {np.sum(measured_cells)}/{total_cells} ({ground_coverage_ratio*100:.1f}%)")
        print(f"     Max depth: {np.max(depth_map_2d):.3f}m at grid (x={crater_grid_x}, y={crater_grid_y})")
    
    # Package metadata for Stage 5
    grid_metadata = {
        'grid_x_size': grid_x_size,
        'grid_y_size': grid_y_size,
        'min_bound': min_bound,
        'height_map_2d': height_map_2d,
        'voxel_size': voxel_size,
        'crater_grid_x': crater_grid_x,
        'crater_grid_y': crater_grid_y,
        'ground_coverage_ratio': ground_coverage_ratio
    }
    
    return depth_map_array, grid_metadata
