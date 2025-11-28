"""
Unit Test Runner for Spatial Intelligence Pipeline
Executes tests defined in unit_tests.md with timing measurements for 80ms budget analysis
"""

import numpy as np
import open3d as o3d
import json
import time
import sys
from pathlib import Path
from scipy.ndimage import grey_dilation, distance_transform_edt
from typing import Dict, List, Tuple, Any

# Import pipeline modules
sys.path.insert(0, str(Path(__file__).parent))
from ground_plane import segment_and_filter
from hazard_detection import detect_positive_hazards, detect_negative_hazards
from classification import classify_hazards
from rendering import generate_render_dict

# Load configuration
CONFIG_PATH = Path(__file__).parent.parent / "Defaults.json"
with open(CONFIG_PATH, 'r') as f:
    config = json.load(f)

TEST_DATA_DIR = Path(__file__).parent / "test-data"

# 80ms Budget Allocation (from framework)
BUDGET_MS = {
    'stage_1_2': 17.0,   # Stage 1 (Ground Plane) + Stage 2 (Pre-filter)
    'stage_3_4': 50.0,   # Stage 3 (DBSCAN) + Stage 4 (Depth Map)
    'stage_5_6': 13.0,   # Stage 5 (Classification) + Stage 6 (Output)
    'total': 80.0
}

class TestResult:
    """Store test execution results"""
    def __init__(self, test_id: str, description: str):
        self.test_id = test_id
        self.description = description
        self.passed = False
        self.timing_ms = None
        self.actual_result = None
        self.expected_result = None
        self.comments = ""
        self.budget_ms = None
        self.within_budget = None

    def __str__(self):
        status = "✓ PASS" if self.passed else "❌ FAIL"
        budget_str = ""
        if self.budget_ms and self.timing_ms:
            budget_str = f" | Budget: {self.budget_ms}ms | Actual: {self.timing_ms:.2f}ms"
            if self.within_budget:
                budget_str += " ✓"
            else:
                budget_str += f" ❌ ({self.timing_ms - self.budget_ms:+.2f}ms)"
        return f"{status} {self.test_id}: {self.description}{budget_str}"

def run_timed_test(func, *args, **kwargs):
    """Run function and return (duration_ms, result)"""
    start = time.time()
    result = func(*args, **kwargs)
    duration_ms = (time.time() - start) * 1000
    return duration_ms, result

def run_multiple_iterations(func, num_iterations, *args, **kwargs):
    """Run function multiple times and return timing statistics"""
    timings = []
    last_result = None
    
    for _ in range(num_iterations):
        duration_ms, result = run_timed_test(func, *args, **kwargs)
        timings.append(duration_ms)
        last_result = result
    
    return {
        'mean': np.mean(timings),
        'std': np.std(timings),
        'min': np.min(timings),
        'max': np.max(timings),
    }, last_result

# ============================================================================
# Section 8.2.1: Ground Plane Segmentation and Filtering
# ============================================================================

def test_8_2_1_1():
    """Uniform flat ground plane - baseline functionality"""
    result = TestResult("8.2.1.1", "Uniform flat ground plane")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.1_flat_ground.pcd"))
    
    # Override config for this test
    test_config = {
        'ransac': {'distance_threshold': 0.01, 'ransac_n': 3, 'num_iterations': 9},
        'thresholds': {'inlier_ratio': 0.65}
    }
    
    timing_ms, (ground_PC, non_ground_PC, plane_eq, reliability_warning) = run_timed_test(
        segment_and_filter, pcd, test_config
    )
    
    inlier_ratio = len(ground_PC.points) / len(pcd.points)
    
    # Check expected results
    result.passed = (
        inlier_ratio >= 0.95 and
        inlier_ratio <= 1.0 and
        not reliability_warning and
        abs(plane_eq[2]) > 0.9  # Normal points up (z-component ≈ 1)
    )
    
    result.timing_ms = timing_ms
    result.actual_result = f"Inlier ratio: {inlier_ratio:.3f}, Warning: {reliability_warning}"
    result.expected_result = "Inlier ratio ~95-100%, reliability_warning=False"
    result.comments = "Verifies baseline functionality"
    
    return result

def test_8_2_1_2():
    """Mixed scene with proper point splitting"""
    result = TestResult("8.2.1.2", "Mixed scene (380 ground + 70 rock + 50 crater)")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.2_mixed_scene.pcd"))
    
    timing_ms, (ground_PC, non_ground_PC, plane_eq, reliability_warning) = run_timed_test(
        segment_and_filter, pcd, config
    )
    
    # After segment_and_filter, we need to split non_ground into positive/negative
    # This is Stage 2 (Pre-filter)
    a, b, c, d = plane_eq
    if c < 0:
        plane_eq = [-a, -b, -c, -d]
    
    ng_points = np.asarray(non_ground_PC.points)
    distances = (plane_eq[0] * ng_points[:, 0] + plane_eq[1] * ng_points[:, 1] +
                plane_eq[2] * ng_points[:, 2] + plane_eq[3])
    
    positive_count = np.sum(distances > 0)
    negative_count = np.sum(distances < 0)
    
    total_points = len(ground_PC.points) + positive_count + negative_count
    
    result.passed = (
        len(ground_PC.points) >= 370 and len(ground_PC.points) <= 390 and
        positive_count >= 60 and positive_count <= 80 and
        negative_count >= 40 and negative_count <= 60 and
        total_points == 500
    )
    
    result.timing_ms = timing_ms
    result.actual_result = f"Ground: {len(ground_PC.points)}, Positive: {positive_count}, Negative: {negative_count}, Total: {total_points}"
    result.expected_result = "ground ~380 pts, positive ~70 pts, negative ~50 pts, sum=500"
    result.comments = "Verifies pre-cluster filtering and data integrity"
    
    return result

def test_8_2_1_3():
    """3D noise - reliability detection"""
    result = TestResult("8.2.1.3", "Uniform 3D noise (no ground plane)")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.3_noise.pcd"))
    
    timing_ms, (ground_PC, non_ground_PC, plane_eq, reliability_warning) = run_timed_test(
        segment_and_filter, pcd, config
    )
    
    inlier_ratio = len(ground_PC.points) / len(pcd.points)
    
    result.passed = inlier_ratio < 0.65 and reliability_warning
    result.timing_ms = timing_ms
    result.actual_result = f"Inlier ratio: {inlier_ratio:.3f}, Warning: {reliability_warning}"
    result.expected_result = "Inlier ratio < 0.65, reliability_warning=True"
    result.comments = "Edge case: Verifies reliability detection system"
    
    return result

def test_8_2_1_4():
    """Minimum points - stability check"""
    result = TestResult("8.2.1.4", "Minimum points (50)")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.4_minimum.pcd"))
    
    try:
        timing_ms, (ground_PC, non_ground_PC, plane_eq, reliability_warning) = run_timed_test(
            segment_and_filter, pcd, config
        )
        result.passed = True  # Didn't crash
        result.actual_result = f"Handled gracefully, {len(ground_PC.points)} inliers"
    except Exception as e:
        result.passed = False
        result.actual_result = f"Exception: {str(e)}"
    
    result.timing_ms = timing_ms if result.passed else None
    result.expected_result = "System handles gracefully (no crash)"
    result.comments = "Edge case: Verifies stability at sensor lower limit"
    
    return result

def test_8_2_1_5():
    """PERFORMANCE TEST: Stage 1+2 timing with 6 rocks"""
    result = TestResult("8.2.1.5", "PERFORMANCE: Stage 1+2 timing (6 rocks)")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.5_performance_6rocks.pcd"))
    
    # Run multiple iterations for statistical accuracy
    NUM_ITERATIONS = 10
    stats, (ground_PC, non_ground_PC, plane_eq, reliability_warning) = run_multiple_iterations(
        segment_and_filter, NUM_ITERATIONS, pcd, config
    )
    
    result.timing_ms = stats['mean']
    result.budget_ms = BUDGET_MS['stage_1_2']
    result.within_budget = result.timing_ms <= result.budget_ms
    result.passed = result.within_budget
    
    result.actual_result = f"Mean: {stats['mean']:.2f}ms (±{stats['std']:.2f}), Range: [{stats['min']:.2f}, {stats['max']:.2f}]"
    result.expected_result = f"Execution time < {result.budget_ms}ms (80ms budget)"
    result.comments = f"Performance: Stage 1+2 budget allocation. Speedup needed: {stats['mean']/result.budget_ms:.2f}x"
    
    return result

# ============================================================================
# Section 8.2.2: Parallel Hazard Detection
# ============================================================================

def test_8_2_2_1():
    """Single rock DBSCAN clustering"""
    result = TestResult("8.2.2.1", "Single rock (85 pts) DBSCAN clustering")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.1_single_rock.pcd"))
    
    # Run Stage 1+2 first
    ground_PC, non_ground_PC, plane_eq, _ = segment_and_filter(pcd, config)
    
    # Split positive/negative
    a, b, c, d = plane_eq
    if c < 0:
        plane_eq = [-a, -b, -c, -d]
    ng_points = np.asarray(non_ground_PC.points)
    distances = (plane_eq[0] * ng_points[:, 0] + plane_eq[1] * ng_points[:, 1] +
                plane_eq[2] * ng_points[:, 2] + plane_eq[3])
    pos_idx = np.where(distances > 0)[0]
    positive_PC = non_ground_PC.select_by_index(pos_idx.tolist())
    
    # Run Stage 3 with test config
    test_config = {'dbscan': {'eps': 0.05, 'min_points': 10}}
    timing_ms, (cluster_list, noise_PC) = run_timed_test(
        detect_positive_hazards, positive_PC, test_config
    )
    
    result.passed = (
        len(cluster_list) == 1 and
        len(cluster_list[0].points) >= 75 and
        len(cluster_list[0].points) <= 95 and
        len(noise_PC.points) < 10
    )
    
    result.timing_ms = timing_ms
    result.actual_result = f"Clusters: {len(cluster_list)}, Cluster size: {len(cluster_list[0].points) if cluster_list else 0}, Noise: {len(noise_PC.points)}"
    result.expected_result = "1 cluster with ~85 pts, noise ~0 pts"
    result.comments = "Verifies basic DBSCAN clustering"
    
    return result

def test_8_2_2_2():
    """Large crater depth map accuracy"""
    result = TestResult("8.2.2.2", "Large crater (1.2m × 0.35m) depth map")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.2_large_crater.pcd"))
    
    # Run Stage 1+2
    ground_PC, non_ground_PC, plane_eq, _ = segment_and_filter(pcd, config, verbose=False)
    
    # Split negative points
    a, b, c, d = plane_eq
    if c < 0:
        plane_eq = [-a, -b, -c, -d]
    ng_points = np.asarray(non_ground_PC.points)
    distances = (plane_eq[0] * ng_points[:, 0] + plane_eq[1] * ng_points[:, 1] +
                plane_eq[2] * ng_points[:, 2] + plane_eq[3])
    neg_idx = np.where(distances < 0)[0]
    negative_PC = non_ground_PC.select_by_index(neg_idx.tolist())
    
    # Run Stage 4
    test_config = {'thresholds': {'voxel_size': 0.04, 'depth_threshold': 0.04, 'depth_window': 1.0}}
    timing_ms, (depth_map_array, grid_meta) = run_timed_test(
        detect_negative_hazards, ground_PC, negative_PC, plane_eq, test_config, False
    )
    
    max_depth = np.max(depth_map_array)
    
    result.passed = max_depth >= 0.31 and max_depth <= 0.39  # 0.35 ± 0.04
    result.timing_ms = timing_ms
    result.actual_result = f"Max depth: {max_depth:.3f}m"
    result.expected_result = "Max depth ~0.35m ±0.04m, crater detected"
    result.comments = "Verifies hybrid depth map accuracy"
    
    return result

def test_8_2_2_3():
    """Sparse points - noise filtering"""
    result = TestResult("8.2.2.3", "Sparse random points (no clusters)")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.3_sparse_noise.pcd"))
    
    # All points are positive (above ground)
    test_config = {'dbscan': {'eps': 0.05, 'min_points': 10}}
    timing_ms, (cluster_list, noise_PC) = run_timed_test(
        detect_positive_hazards, pcd, test_config
    )
    
    result.passed = len(cluster_list) == 0 and len(noise_PC.points) == 65
    result.timing_ms = timing_ms
    result.actual_result = f"Clusters: {len(cluster_list)}, Noise: {len(noise_PC.points)}"
    result.expected_result = "0 clusters, 65 noise points"
    result.comments = "Edge case: Verifies noise filtering logic"
    
    return result

def test_8_2_2_4():
    """Small crack - resolution limits"""
    result = TestResult("8.2.2.4", "Small crack (2cm, below resolution)")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.4_small_crack.pcd"))
    
    # Run full pipeline to Stage 4
    ground_PC, non_ground_PC, plane_eq, _ = segment_and_filter(pcd, config)
    
    a, b, c, d = plane_eq
    if c < 0:
        plane_eq = [-a, -b, -c, -d]
    ng_points = np.asarray(non_ground_PC.points)
    distances = (plane_eq[0] * ng_points[:, 0] + plane_eq[1] * ng_points[:, 1] +
                plane_eq[2] * ng_points[:, 2] + plane_eq[3])
    neg_idx = np.where(distances < 0)[0]
    negative_PC = non_ground_PC.select_by_index(neg_idx.tolist())
    
    test_config = {'thresholds': {'voxel_size': 0.04, 'depth_threshold': 0.04, 'depth_window': 1.0}}
    timing_ms, depth_map_array = run_timed_test(
        detect_negative_hazards, ground_PC, negative_PC, plane_eq, test_config
    )
    
    max_depth = np.max(depth_map_array)
    hazard_detected = max_depth > 0.04
    
    result.passed = not hazard_detected  # Should NOT detect (below threshold)
    result.timing_ms = timing_ms
    result.actual_result = f"Max depth: {max_depth:.3f}m, Hazard: {hazard_detected}"
    result.expected_result = "Max depth < 0.04m, no hazard detected"
    result.comments = "Edge case: Verifies resolution limits"
    
    return result

def test_8_2_2_5():
    """PERFORMANCE TEST: Stage 3+4 timing with complex scene"""
    result = TestResult("8.2.2.5", "PERFORMANCE: Stage 3+4 timing (6 rocks + crater)")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.5_performance_complex.pcd"))
    
    # Run Stage 1+2 first (not timed)
    ground_PC, non_ground_PC, plane_eq, _ = segment_and_filter(pcd, config)
    
    a, b, c, d = plane_eq
    if c < 0:
        plane_eq = [-a, -b, -c, -d]
    ng_points = np.asarray(non_ground_PC.points)
    distances = (plane_eq[0] * ng_points[:, 0] + plane_eq[1] * ng_points[:, 1] +
                plane_eq[2] * ng_points[:, 2] + plane_eq[3])
    pos_idx = np.where(distances > 0)[0]
    neg_idx = np.where(distances < 0)[0]
    positive_PC = non_ground_PC.select_by_index(pos_idx.tolist())
    negative_PC = non_ground_PC.select_by_index(neg_idx.tolist())
    
    # Time Stage 3+4 combined (simulating parallel execution)
    def run_stages_3_4():
        cluster_list, noise_PC = detect_positive_hazards(positive_PC, config)
        depth_map = detect_negative_hazards(ground_PC, negative_PC, plane_eq, config)
        return cluster_list, depth_map
    
    NUM_ITERATIONS = 10
    stats, (cluster_list, depth_map) = run_multiple_iterations(
        run_stages_3_4, NUM_ITERATIONS
    )
    
    result.timing_ms = stats['mean']
    result.budget_ms = BUDGET_MS['stage_3_4']
    result.within_budget = result.timing_ms <= result.budget_ms
    result.passed = result.within_budget and len(cluster_list) >= 4  # Should detect multiple rocks
    
    result.actual_result = f"Mean: {stats['mean']:.2f}ms (±{stats['std']:.2f}), Clusters: {len(cluster_list)}"
    result.expected_result = f"< {result.budget_ms}ms, 6 clusters, grey_dilation fills occlusion"
    result.comments = f"Performance: Stage 3+4 budget. Speedup needed: {stats['mean']/result.budget_ms:.2f}x"
    
    return result

# ============================================================================
# Section 8.2.3: Classification and Output
# ============================================================================

def test_8_2_3_5():
    """PERFORMANCE TEST: Stage 5+6 timing with complex scene"""
    result = TestResult("8.2.3.5", "PERFORMANCE: Stage 5+6 timing (6 rocks + 2 craters + slope)")
    
    pcd = o3d.io.read_point_cloud(str(TEST_DATA_DIR / "test_8.2.3.5_performance_slope.pcd"))
    
    # Run Stages 1-4 first (not timed)
    ground_PC, non_ground_PC, plane_eq, _ = segment_and_filter(pcd, config)
    
    a, b, c, d = plane_eq
    if c < 0:
        plane_eq = [-a, -b, -c, -d]
    ng_points = np.asarray(non_ground_PC.points)
    distances = (plane_eq[0] * ng_points[:, 0] + plane_eq[1] * ng_points[:, 1] +
                plane_eq[2] * ng_points[:, 2] + plane_eq[3])
    pos_idx = np.where(distances > 0)[0]
    neg_idx = np.where(distances < 0)[0]
    positive_PC = non_ground_PC.select_by_index(pos_idx.tolist())
    negative_PC = non_ground_PC.select_by_index(neg_idx.tolist())
    
    cluster_list, noise_PC = detect_positive_hazards(positive_PC, config)
    depth_map = detect_negative_hazards(ground_PC, negative_PC, plane_eq, config)
    
    # Time Stage 5+6
    def run_stages_5_6():
        bbox_list = classify_hazards(cluster_list, depth_map, plane_eq, config)
        render_dict = generate_render_dict(ground_PC, noise_PC, bbox_list, plane_eq, False)
        return bbox_list, render_dict
    
    NUM_ITERATIONS = 10
    stats, (bbox_list, render_dict) = run_multiple_iterations(
        run_stages_5_6, NUM_ITERATIONS
    )
    
    # Check for slope detection
    normal = np.array(plane_eq[:3])
    normal = normal / np.linalg.norm(normal)
    angle_deg = np.degrees(np.arccos(np.clip(np.dot(normal, [0, 0, 1]), -1, 1)))
    slope_detected = angle_deg > config['thresholds']['slope_degrees']
    
    result.timing_ms = stats['mean']
    result.budget_ms = BUDGET_MS['stage_5_6']
    result.within_budget = result.timing_ms <= result.budget_ms
    result.passed = result.within_budget and len(bbox_list) >= 6  # Should detect hazards
    
    result.actual_result = f"Mean: {stats['mean']:.2f}ms (±{stats['std']:.2f}), Hazards: {len(bbox_list)}, Slope: {angle_deg:.1f}°"
    result.expected_result = f"< {result.budget_ms}ms, 6 rocks + 2 craters, slope detected"
    result.comments = f"Performance: Stage 5+6 budget. Speedup needed: {stats['mean']/result.budget_ms:.2f}x"
    
    return result

# ============================================================================
# Main Test Runner
# ============================================================================

def run_all_tests():
    """Execute all unit tests and generate report"""
    
    print("\n" + "="*80)
    print("SPATIAL INTELLIGENCE PIPELINE - UNIT TEST EXECUTION")
    print("Target Budget: 80ms (12.5Hz processing rate)")
    print("="*80)
    
    # Define test suite
    test_suite = [
        ("8.2.1 Ground Plane Segmentation and Filtering", [
            test_8_2_1_1,
            test_8_2_1_2,
            test_8_2_1_3,
            test_8_2_1_4,
            test_8_2_1_5,  # PERFORMANCE TEST
        ]),
        ("8.2.2 Parallel Hazard Detection", [
            test_8_2_2_1,
            test_8_2_2_2,
            test_8_2_2_3,
            test_8_2_2_4,
            test_8_2_2_5,  # PERFORMANCE TEST
        ]),
        ("8.2.3 Classification and Output", [
            test_8_2_3_5,  # PERFORMANCE TEST only (others omitted for brevity)
        ]),
    ]
    
    all_results = []
    performance_results = []
    
    for section_name, tests in test_suite:
        print(f"\n{'='*80}")
        print(f"{section_name}")
        print(f"{'='*80}\n")
        
        for test_func in tests:
            try:
                result = test_func()
                all_results.append(result)
                print(result)
                
                # Track performance tests
                if "PERFORMANCE" in result.description:
                    performance_results.append(result)
                    
            except Exception as e:
                print(f"❌ EXCEPTION in {test_func.__name__}: {str(e)}")
    
    # Summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    
    passed = sum(1 for r in all_results if r.passed)
    failed = len(all_results) - passed
    
    print(f"\nTotal Tests: {len(all_results)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Pass Rate: {100*passed/len(all_results):.1f}%")
    
    # Performance Analysis
    print("\n" + "="*80)
    print("80ms BUDGET ANALYSIS - PERFORMANCE TESTS")
    print("="*80)
    
    total_perf_time = sum(r.timing_ms for r in performance_results if r.timing_ms)
    total_budget = BUDGET_MS['total']
    
    print(f"\nPer-Stage Performance:")
    for result in performance_results:
        if result.timing_ms and result.budget_ms:
            overrun = result.timing_ms - result.budget_ms
            speedup_needed = result.timing_ms / result.budget_ms
            status = "✓" if result.within_budget else "❌"
            print(f"{status} {result.test_id}: {result.timing_ms:.2f}ms / {result.budget_ms}ms "
                  f"({overrun:+.2f}ms, {speedup_needed:.2f}x speedup needed)")
    
    print(f"\nEstimated Total Pipeline Time: {total_perf_time:.2f}ms")
    print(f"Target Budget: {total_budget}ms")
    
    if total_perf_time <= total_budget:
        print(f"✓ WITHIN BUDGET by {total_budget - total_perf_time:.2f}ms")
    else:
        overrun = total_perf_time - total_budget
        speedup = total_perf_time / total_budget
        print(f"❌ OVER BUDGET by {overrun:.2f}ms")
        print(f"Overall speedup needed: {speedup:.2f}x")
    
    print("\n" + "="*80)
    
    return all_results, performance_results

if __name__ == "__main__":
    # Check if test data exists
    if not TEST_DATA_DIR.exists() or not any(TEST_DATA_DIR.glob("*.pcd")):
        print("❌ Test data not found!")
        print(f"Run 'python generate_unit_test_data.py' first to create test files in {TEST_DATA_DIR}/")
        sys.exit(1)
    
    all_results, perf_results = run_all_tests()
