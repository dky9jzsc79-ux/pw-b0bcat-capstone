"""
Hazard classification and bounding box generation.

Stage 5 of the PointCloud processing pipeline.

Detection Thresholds (TDC-86 spec):
- All spatial values in meters (1.0 = 1 meter)
- Minimum hazard size: 20cm (0.20m)
"""

import numpy as np
import open3d as o3d


def classify_hazards(positive_cluster_list, crater_bboxes, config, verbose=True):
    """
    Execute Stage 5: Hazard Classification.
    
    Identifies rock hazards from positive clusters, merges with pre-computed
    crater bounding boxes, and returns the final hazard list.
    
    Args:
        positive_cluster_list: List of Open3D PointCloud objects (rock candidates)
        crater_bboxes: List of crater bbox dicts (from Alt A + Alt B, already merged)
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
    
    # ========== Rock Detection ==========
    
    rock_clusters = []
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
    
    # Add pre-computed crater bounding boxes (from Alt A + Alt B)
    for crater_bbox in crater_bboxes:
        # Ensure track_id key is present
        if 'track_id' not in crater_bbox:
            crater_bbox['track_id'] = None
        bounding_box_list.append(crater_bbox)
    
    # ========== Hazard Summary ==========
    
    num_crater_hazards = len(crater_bboxes)
    crater_detected = num_crater_hazards > 0
    hazard_count = num_crater_hazards + len(rock_clusters)
    
    hazard_summary = {
        'slope_hazard': False,
        'slope_angle_deg': 0.0,
        'crater_detected': bool(crater_detected),
        'num_crater_hazards': num_crater_hazards,
        'num_rock_hazards': len(rock_clusters),
        'total_hazards': hazard_count
    }
    
    if verbose:
        print(f"  Crater Detection:")
        print(f"    Crater bboxes (Alt A + Alt B): {num_crater_hazards}")
        print(f"  ✓ Stage 5 complete: {hazard_count} total hazards classified")
        print(f"    - Crater hazards: {num_crater_hazards}")
        print(f"    - Rock hazards: {len(rock_clusters)}")
    
    return bounding_box_list, hazard_summary


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _clusters_to_bboxes(cluster_list, bbox_type, color, min_hazard_size, verbose=True):
    """Convert DBSCAN cluster PCs to AABB bbox dicts, applying size filter.

    Args:
        cluster_list: List of Open3D PointCloud objects.
        bbox_type: ``'rock'`` or ``'crater'``.
        color: ``[r, g, b]`` list for rendering.
        min_hazard_size: Minimum extent in XY or Z to keep (metres).
        verbose: Print per-cluster status.

    Returns:
        list[dict]: Bbox dicts that survived the size filter.
    """
    bboxes = []
    for idx, cluster_pc in enumerate(cluster_list):
        pts = np.asarray(cluster_pc.points)
        if len(pts) == 0:
            continue
        bbox = cluster_pc.get_axis_aligned_bounding_box()
        extent = bbox.get_extent()

        if bbox_type == 'rock':
            passes = extent[2] > min_hazard_size and max(extent[0], extent[1]) > min_hazard_size
        else:  # crater
            passes = max(extent[0], extent[1]) > min_hazard_size

        if not passes:
            if verbose:
                print(f"    {bbox_type} cluster {idx}: FILTERED (< {min_hazard_size}m)")
            continue

        min_bound = np.asarray(bbox.get_min_bound())
        max_bound = np.asarray(bbox.get_max_bound())
        center = np.asarray(bbox.get_center())
        bboxes.append({
            'type': bbox_type,
            'min_bound': min_bound.tolist(),
            'max_bound': max_bound.tolist(),
            'center': center.tolist(),
            'extent': extent.tolist(),
            'volume': float(np.prod(extent)),
            'color': list(color),
            'track_id': None,
        })
        if verbose:
            print(f"    {bbox_type} cluster {idx}: "
                  f"{extent[0]:.2f}×{extent[1]:.2f}×{extent[2]:.2f}m")
    return bboxes


def _ground_bbox(ground_cluster_PC):
    """Build a blue AABB dict for the ground cluster.

    Returns None if the cluster is empty.
    """
    pts = np.asarray(ground_cluster_PC.points)
    if len(pts) == 0:
        return None
    bbox = ground_cluster_PC.get_axis_aligned_bounding_box()
    min_bound = np.asarray(bbox.get_min_bound())
    max_bound = np.asarray(bbox.get_max_bound())
    center = np.asarray(bbox.get_center())
    extent = bbox.get_extent()
    return {
        'type': 'ground',
        'min_bound': min_bound.tolist(),
        'max_bound': max_bound.tolist(),
        'center': center.tolist(),
        'extent': extent.tolist(),
        'volume': float(np.prod(extent)),
        'color': [0.0, 0.4, 1.0],
        'track_id': None,
    }


# ---------------------------------------------------------------------------
# Phase 3 classify (new API — coexists with legacy classify_hazards above)
# ---------------------------------------------------------------------------

def classify_hazards_v2(rock_cluster_list, crater_cluster_list,
                        ground_cluster_PC, baseline_z, config, verbose=True):
    """Classify DBSCAN clusters into Rock, Crater, and Ground bounding boxes.

    This replaces the legacy ``classify_hazards()`` once the manager pipeline
    is rewired in Commit 4.

    Args:
        rock_cluster_list: Open3D PCs from DBSCAN on above-plane points.
        crater_cluster_list: Open3D PCs from DBSCAN on below-plane points.
        ground_cluster_PC: Open3D PC of the identified ground cluster.
        baseline_z: The calibrated Baseline Plane Z (float).
        config: Pipeline config dict (uses ``thresholds.min_hazard_size``).
        verbose: Print status.

    Returns:
        tuple: ``(bounding_box_list, hazard_summary)``
    """
    if verbose:
        print(f"\nStage 5: Hazard Classification (v2)")

    min_hazard_size = config.get('thresholds', {}).get('min_hazard_size', 0.20)

    # Rocks (red)
    rock_bboxes = _clusters_to_bboxes(
        rock_cluster_list, 'rock', [1.0, 0.0, 0.0], min_hazard_size, verbose)

    # Craters (orange)
    crater_bboxes = _clusters_to_bboxes(
        crater_cluster_list, 'crater', [1.0, 0.5, 0.0], min_hazard_size, verbose)

    # Ground (blue) — no size filter
    g_bbox = _ground_bbox(ground_cluster_PC)

    bounding_box_list = []
    if g_bbox is not None:
        bounding_box_list.append(g_bbox)
    bounding_box_list.extend(rock_bboxes)
    bounding_box_list.extend(crater_bboxes)

    num_rocks = len(rock_bboxes)
    num_craters = len(crater_bboxes)
    hazard_summary = {
        'slope_hazard': False,
        'slope_angle_deg': 0.0,
        'crater_detected': num_craters > 0,
        'num_crater_hazards': num_craters,
        'num_rock_hazards': num_rocks,
        'total_hazards': num_rocks + num_craters,
    }

    if verbose:
        print(f"  ✓ Stage 5 complete: {hazard_summary['total_hazards']} hazards")
        print(f"    Rocks: {num_rocks}, Craters: {num_craters}, "
              f"Ground: {'yes' if g_bbox else 'no'}")

    return bounding_box_list, hazard_summary
