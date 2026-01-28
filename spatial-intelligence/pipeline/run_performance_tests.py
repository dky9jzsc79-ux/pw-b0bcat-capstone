"""
Simplified Unit Test Runner - Performance Tests Only
Measures timing against 80ms budget for the three performance test scenarios
"""

import numpy as np
import open3d as o3d
import json
import time
from pathlib import Path

# Load configuration
CONFIG_PATH = Path(__file__).parent.parent / "Defaults.json"
with open(CONFIG_PATH, 'r') as f:
    config = json.load(f)

TEST_DATA_DIR = Path(__file__).parent / "test-data"

# 80ms Budget Allocation
BUDGET_MS = {
    'stage_1_2': 17.0,   # Ground Plane + Pre-filter
    'stage_3_4': 50.0,   # DBSCAN + Depth Map  
    'stage_5_6': 13.0,   # Classification + Output
    'total': 80.0
}

def run_multiple_iterations(func, num_iterations, *args, **kwargs):
    """Run function multiple times and return timing statistics"""
    timings = []
    last_result = None
    
    for _ in range(num_iterations):
        start = time.time()
        result = func(*args, **kwargs)
        duration_ms = (time.time() - start) * 1000
        timings.append(duration_ms)
        last_result = result
    
    return {
        'mean': np.mean(timings),
        'std': np.std(timings),
        'min': np.min(timings),
        'max': np.max(timings),
    }, last_result

print("\n" + "="*80)
print("PERFORMANCE TEST - 80ms BUDGET ANALYSIS")
print("Target: 80ms total (12.5Hz processing rate)")
print("="*80)

# Import after printing header (in case import fails)
from ground_plane import segment_and_filter
from hazard_detection import detect_positive_hazards, detect_negative_hazards
from classification import classify_hazards
from rendering import generate_render_dict

NUM_ITERATIONS = 10

# ============================================================================
# TEST 8.2.1.5: Stage 1+2 Performance (Ground Plane + Pre-filter)
# ============================================================================
print("\n[TEST 8.2.1.5] Stage 1+2: Ground Plane Segmentation + Pre-filter")
print("-" * 80)

pcd_8_2_1_5 = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.5_performance_6rocks.pcd"))
print(f"Test data: {len(pcd_8_2_1_5.points)} points (6 rocks)")

stats_1_2, (ground_PC, positive_PC, negative_PC, plane_eq, reliability_warning) = run_multiple_iterations(
    segment_and_filter, NUM_ITERATIONS, pcd_8_2_1_5, config, False
)

print(f"\nTiming Results (Stage 1+2):")
print(f"  Mean:   {stats_1_2['mean']:7.3f} ms (±{stats_1_2['std']:.3f})")
print(f"  Range:  [{stats_1_2['min']:7.3f}, {stats_1_2['max']:7.3f}] ms")
print(f"  Budget: {BUDGET_MS['stage_1_2']:7.3f} ms")

over_1_2 = stats_1_2['mean'] - BUDGET_MS['stage_1_2']
speedup_1_2 = stats_1_2['mean'] / BUDGET_MS['stage_1_2']

if over_1_2 > 0:
    print(f"  Status: ❌ OVER budget by {over_1_2:+.3f} ms")
    print(f"  Speedup needed: {speedup_1_2:.2f}x")
else:
    print(f"  Status: ✓ WITHIN budget ({abs(over_1_2):.3f} ms margin)")

# ============================================================================
# TEST 8.2.2.5: Stage 3+4 Performance (DBSCAN + Depth Map)
# ============================================================================
print("\n[TEST 8.2.2.5] Stage 3+4: Positive Hazards + Depth Map")
print("-" * 80)

pcd_8_2_2_5 = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.5_performance_complex.pcd"))
print(f"Test data: {len(pcd_8_2_2_5.points)} points (6 rocks + crater with occlusion)")

# Run Stage 1+2 first (not timed for this test)
ground_PC_2, positive_PC_2, negative_PC_2, plane_eq_2, _ = segment_and_filter(pcd_8_2_2_5, config, False)

print(f"After Stage 1+2: {len(ground_PC_2.points)} ground, {len(positive_PC_2.points)} positive, {len(negative_PC_2.points)} negative")

# Time Stage 3+4 combined
def run_stages_3_4():
    cluster_list, noise_PC = detect_positive_hazards(positive_PC_2, config, False)
    depth_map_array, grid_meta = detect_negative_hazards(ground_PC_2, negative_PC_2, plane_eq_2, config, False)
    return cluster_list, depth_map_array, grid_meta

stats_3_4, (cluster_list, depth_map, grid_meta) = run_multiple_iterations(
    run_stages_3_4, NUM_ITERATIONS
)

print(f"\nTiming Results (Stage 3+4 combined):")
print(f"  Mean:   {stats_3_4['mean']:7.3f} ms (±{stats_3_4['std']:.3f})")
print(f"  Range:  [{stats_3_4['min']:7.3f}, {stats_3_4['max']:7.3f}] ms")
print(f"  Budget: {BUDGET_MS['stage_3_4']:7.3f} ms")
print(f"  Results: {len(cluster_list)} clusters detected")

over_3_4 = stats_3_4['mean'] - BUDGET_MS['stage_3_4']
speedup_3_4 = stats_3_4['mean'] / BUDGET_MS['stage_3_4']

if over_3_4 > 0:
    print(f"  Status: ❌ OVER budget by {over_3_4:+.3f} ms")
    print(f"  Speedup needed: {speedup_3_4:.2f}x")
else:
    print(f"  Status: ✓ WITHIN budget ({abs(over_3_4):.3f} ms margin)")

# ============================================================================
# TEST 8.2.3.5: Stage 5+6 Performance (Classification + Output)
# ============================================================================
print("\n[TEST 8.2.3.5] Stage 5+6: Classification + Render Dict")
print("-" * 80)

pcd_8_2_3_5 = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.3.5_performance_slope.pcd"))
print(f"Test data: {len(pcd_8_2_3_5.points)} points (6 rocks + 2 craters + 30° slope)")

# Run Stages 1-4 first (not timed)
ground_PC_3, positive_PC_3, negative_PC_3, plane_eq_3, _ = segment_and_filter(pcd_8_2_3_5, config, False)

cluster_list_3, noise_PC_3 = detect_positive_hazards(positive_PC_3, config, False)
depth_map_3, grid_meta_3 = detect_negative_hazards(ground_PC_3, negative_PC_3, plane_eq_3, config, False)

print(f"After Stage 1-4: {len(cluster_list_3)} clusters, depth map ready")

# Time Stage 5+6
def run_stages_5_6():
    bbox_list, hazard_summary = classify_hazards(cluster_list_3, depth_map_3, plane_eq_3, grid_meta_3, config, False)
    render_dict = generate_render_dict(ground_PC_3, noise_PC_3, bbox_list, hazard_summary, plane_eq_3, False, False)
    return bbox_list, hazard_summary, render_dict

stats_5_6, (bbox_list, hazard_summary, render_dict) = run_multiple_iterations(
    run_stages_5_6, NUM_ITERATIONS
)

print(f"\nTiming Results (Stage 5+6 combined):")
print(f"  Mean:   {stats_5_6['mean']:7.3f} ms (±{stats_5_6['std']:.3f})")
print(f"  Range:  [{stats_5_6['min']:7.3f}, {stats_5_6['max']:7.3f}] ms")
print(f"  Budget: {BUDGET_MS['stage_5_6']:7.3f} ms")
print(f"  Results: {len(bbox_list)} hazards, slope: {hazard_summary['slope_angle_deg']:.1f}°")

over_5_6 = stats_5_6['mean'] - BUDGET_MS['stage_5_6']
speedup_5_6 = stats_5_6['mean'] / BUDGET_MS['stage_5_6']

if over_5_6 > 0:
    print(f"  Status: ❌ OVER budget by {over_5_6:+.3f} ms")
    print(f"  Speedup needed: {speedup_5_6:.2f}x")
else:
    print(f"  Status: ✓ WITHIN budget ({abs(over_5_6):.3f} ms margin)")

# ============================================================================
# OVERALL SUMMARY
# ============================================================================
print("\n" + "="*80)
print("OVERALL PIPELINE PERFORMANCE SUMMARY")
print("="*80)

total_mean = stats_1_2['mean'] + stats_3_4['mean'] + stats_5_6['mean']
total_budget = BUDGET_MS['total']

print(f"\nEstimated Total Pipeline Time:")
print(f"  Stage 1+2: {stats_1_2['mean']:7.3f} ms")
print(f"  Stage 3+4: {stats_3_4['mean']:7.3f} ms")
print(f"  Stage 5+6: {stats_5_6['mean']:7.3f} ms")
print(f"  {'='*30}")
print(f"  Total:     {total_mean:7.3f} ms")
print(f"  Budget:    {total_budget:7.3f} ms")

overall_diff = total_mean - total_budget
overall_speedup = total_mean / total_budget

if overall_diff > 0:
    print(f"\n❌ OVER BUDGET by {overall_diff:.3f} ms ({100*overall_diff/total_budget:.1f}%)")
    print(f"Overall speedup needed: {overall_speedup:.2f}x")
    
    print(f"\nCritical Optimization Targets:")
    stages = [
        ("Stage 1+2", stats_1_2['mean'], BUDGET_MS['stage_1_2'], speedup_1_2),
        ("Stage 3+4", stats_3_4['mean'], BUDGET_MS['stage_3_4'], speedup_3_4),
        ("Stage 5+6", stats_5_6['mean'], BUDGET_MS['stage_5_6'], speedup_5_6),
    ]
    # Sort by speedup needed (descending)
    stages.sort(key=lambda x: x[3], reverse=True)
    
    for name, actual, budget, speedup in stages:
        if actual > budget:
            print(f"  {name}: {actual:.2f}ms / {budget:.2f}ms = {speedup:.2f}x speedup needed")
else:
    print(f"\n✓ WITHIN BUDGET by {abs(overall_diff):.3f} ms ({100*abs(overall_diff)/total_budget:.1f}% margin)")

print("\n" + "="*80)
