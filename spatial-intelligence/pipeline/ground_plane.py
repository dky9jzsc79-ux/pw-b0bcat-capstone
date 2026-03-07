"""
DEPRECATED — Ground plane segmentation and pre-cluster filtering.

This module is superseded by ``differential_analysis.py`` as of Phase 2.
The IWR6843 firmware does NOT return ground points; it only returns
anomalies.  Therefore RANSAC ground-plane segmentation is architecturally
invalid for this sensor.  This file is retained for git history only.

Do NOT import from this module.  Use ``differential_analysis`` instead.
"""

import warnings
warnings.warn(
    "ground_plane.py is deprecated — use differential_analysis.py instead",
    DeprecationWarning,
    stacklevel=2,
)

import numpy as np
import open3d as o3d


class GroundPlaneReliabilityError(Exception):
    """Raised when ground plane segmentation fails reliability check."""
    pass


def segment_and_filter(pcd_frame, config, verbose=True):
    """
    Execute Stages 1 & 2: Ground plane segmentation and pre-cluster filtering.
    
    Stage 1: Uses RANSAC to segment ground plane from point cloud.
    Stage 2: Splits non-ground points into positive (above) and negative (below) sets.
    
    Coordinate assumptions (TDC-86 spec):
    - Sensor at Z = +sensor.height_m (default 0.5m)
    - Ground expected at Z = sensor.expected_ground_z_m (default -0.5m relative to sensor)
    - All distances in meters
    
    Args:
        pcd_frame: Open3D PointCloud object containing the frame to process
        config: Configuration dictionary with 'ransac', 'thresholds', and 'sensor' sections
        verbose: Print detailed output (default: True)
    
    Returns:
        tuple: (ground_PC, positive_points_PC, negative_points_PC, plane_equation, reliability_warning)
            - ground_PC: Open3D PointCloud of ground plane inliers (green)
            - positive_points_PC: Open3D PointCloud of points above plane (potential rocks)
            - negative_points_PC: Open3D PointCloud of points below plane (potential craters)
            - plane_equation: NumPy array [a, b, c, d] where ax+by+cz+d=0, normalized with c>0
            - reliability_warning: Boolean flag indicating if ground plane may be unreliable
    """
    
    # ========== STAGE 1: Ground Plane Segmentation ==========
    
    # Extract RANSAC parameters from config
    distance_threshold = config['ransac']['distance_threshold']
    ransac_n = config['ransac']['ransac_n']
    num_iterations = config['ransac']['num_iterations']
    
    # Run RANSAC plane segmentation
    plane_equation, inlier_indices = pcd_frame.segment_plane(
        distance_threshold=distance_threshold,
        ransac_n=ransac_n,
        num_iterations=num_iterations
    )
    
    # Calculate inlier ratio
    total_points = len(pcd_frame.points)
    num_inliers = len(inlier_indices)
    inlier_ratio = num_inliers / total_points
    
    if verbose:
        print(f"Stage 1: Ground Plane Segmentation")
        print(f"  Plane equation: {plane_equation}")
        print(f"  Inliers (ground): {num_inliers}")
        print(f"  Outliers (non-ground): {total_points - num_inliers}")
        print(f"  Inlier ratio: {inlier_ratio:.3f}")
    
    # Reliability check - warn but continue processing
    min_inlier_ratio = config['thresholds']['inlier_ratio']
    reliability_warning = False
    if inlier_ratio < min_inlier_ratio:
        reliability_warning = True
        if verbose:
            print(f"  ⚠ WARNING: Ground plane may be unreliable (ratio {inlier_ratio:.3f} < {min_inlier_ratio})")
    else:
        if verbose:
            print(f"  ✓ Ground plane is reliable (ratio ≥ {min_inlier_ratio})")
    
    # Split into ground and non-ground PointClouds
    ground_PC = pcd_frame.select_by_index(inlier_indices)
    non_ground_PC = pcd_frame.select_by_index(inlier_indices, invert=True)
    
    if verbose:
        print(f"  Ground PointCloud: {len(ground_PC.points)} points")
        print(f"  Non-ground PointCloud: {len(non_ground_PC.points)} points")
    
    # ========== STAGE 2: Pre-cluster Filtering ==========
    
    # Ensure plane normal points "up" (positive Z component)
    a, b, c, d = plane_equation
    normal = np.array([a, b, c])
    
    if verbose:
        print(f"\nStage 2: Pre-cluster Filtering")
        print(f"  Original plane equation: [{a:.6f}, {b:.6f}, {c:.6f}, {d:.6f}]")
    
    # If Z component is negative, invert the plane equation
    if c < 0:
        plane_equation = np.array([-a, -b, -c, -d])
        normal = -normal
        if verbose:
            print(f"  Inverted plane equation to point up: {plane_equation}")
    else:
        plane_equation = np.array(plane_equation)
    
    # Calculate signed distance from plane for each non-ground point
    non_ground_points = np.asarray(non_ground_PC.points)
    
    # Signed distance formula: a*x + b*y + c*z + d
    distances = (
        plane_equation[0] * non_ground_points[:, 0] +
        plane_equation[1] * non_ground_points[:, 1] +
        plane_equation[2] * non_ground_points[:, 2] +
        plane_equation[3]
    )
    
    if verbose:
        print(f"  Distance statistics:")
        print(f"    Min: {np.min(distances):.6f}m")
        print(f"    Max: {np.max(distances):.6f}m")
        print(f"    Mean: {np.mean(distances):.6f}m")
    
    # Split into positive (above) and negative (below) points
    positive_mask = distances > 0
    negative_mask = distances < 0
    
    positive_indices = np.where(positive_mask)[0]
    negative_indices = np.where(negative_mask)[0]
    
    # Create positive_points_PC and negative_points_PC
    positive_points_PC = non_ground_PC.select_by_index(positive_indices.tolist())
    negative_points_PC = non_ground_PC.select_by_index(negative_indices.tolist())
    
    if verbose:
        print(f"  Positive points (above plane): {len(positive_points_PC.points)} → Stage 3")
        print(f"  Negative points (below plane): {len(negative_points_PC.points)} → Stage 4")
        print(f"  ✓ Stage 2 complete")
    
    return ground_PC, positive_points_PC, negative_points_PC, plane_equation, reliability_warning
