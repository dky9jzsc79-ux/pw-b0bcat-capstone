"""
Hazard classification and bounding box generation.

Stage 5 of the PointCloud processing pipeline.

Detection Thresholds (TDC-86 spec):
- All spatial values in meters (1.0 = 1 meter)
- Minimum hazard size: 20cm (0.20m)

In Phase 2 (differential analysis) crater bounding boxes arrive pre-computed
from Alt A (negative-Z DBSCAN) and Alt B (cold-region connected components).
This module now focuses on rock classification from positive clusters and
merging all hazard bounding boxes into a single list.
"""

import numpy as np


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
