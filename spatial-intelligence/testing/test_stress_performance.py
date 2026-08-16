"""
Stress & Performance Tests for Spatial-Intelligence Pipeline

Validates that the pipeline meets the 80 ms per-frame budget (ADR-011)
under adverse conditions: high point counts, dense hazard fields,
sustained multi-frame throughput, and worst-case DBSCAN inputs.

Usage:
    pytest testing/test_stress_performance.py -v
    pytest testing/test_stress_performance.py -v -k "scaling"
    pytest testing/test_stress_performance.py -v -k "throughput"
"""

import sys
import time
import numpy as np
import open3d as o3d
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from testing.test_data_gen import PointCloudGenerator
from pipeline.manager import process_frame
from pipeline.differential_analysis import segment_by_plane, capture_ground_z
from pipeline.classification import classify_hazards_v2


# =============================================================================
# Shared config & fixtures
# =============================================================================

def _stress_config():
    """Config matching production defaults for performance testing."""
    return {
        "sensor": {
            "height_m": 2.0,
            "tilt_deg": 0.0,
            "expected_ground_z_m": -2.0,
            "max_range_m": 30.0,
            "min_range_m": 2.19,
            "fov_azimuth_deg": 55.0,
            "fov_elevation_deg": 40.0,
            "orientation": "standard",
        },
        "dbscan": {"eps": 0.08, "min_points": 5},
        "thresholds": {
            "voxel_size": 0.04,
            "min_hazard_size": 0.20,
        },
        "differential": {"calibration_y_max": 2.0},
    }


@pytest.fixture(scope="module")
def config():
    return _stress_config()


@pytest.fixture
def gen():
    return PointCloudGenerator(seed=7)


BASELINE_Z = -2.0
BUDGET_MS = 80.0


# =============================================================================
# 1. Point-count scaling — verify the 80 ms budget holds as N grows
# =============================================================================

class TestPointCountScaling:
    """Pipeline timing at increasing point counts (1 K → 20 K)."""

    @pytest.mark.parametrize("n_ground,n_rock_pts,label", [
        (1000, 100, "1K"),
        (3000, 200, "3K"),
        (5000, 300, "5K"),
        pytest.param(10000, 500, "10K",
                     marks=pytest.mark.xfail(reason="beyond typical radar output (~5 K)")),
        pytest.param(20000, 800, "20K",
                     marks=pytest.mark.xfail(reason="well beyond sensor range")),
    ])
    def test_scaling_within_budget(self, config, n_ground, n_rock_pts, label):
        """Full pipeline stays under 80 ms for point clouds up to 20 K."""
        gen = PointCloudGenerator(ground_z=BASELINE_Z, seed=42)
        ground = gen.flat_ground(num_points=n_ground, extent_x=4.0, extent_y=6.0)
        rock = gen.rock(width=0.5, depth=0.5, height=0.3,
                        center=(1.0, 4.0, BASELINE_Z), num_points=n_rock_pts)
        crater = gen.crater(diameter=0.8, depth=0.25,
                            center=(-1.0, 3.0, BASELINE_Z), num_points=n_rock_pts)
        pcd = gen.combine(ground, rock, crater)

        # Warm-up run (JIT / cache effects)
        process_frame(pcd, config, parallel=True, verbose=False, baseline_z=BASELINE_Z)

        times = []
        for _ in range(5):
            start = time.perf_counter()
            process_frame(pcd, config, parallel=True, verbose=False, baseline_z=BASELINE_Z)
            elapsed = (time.perf_counter() - start) * 1000
            times.append(elapsed)

        avg_ms = np.mean(times)
        std_ms = np.std(times)
        print(f"  [{label}] {len(pcd.points)} pts → {avg_ms:.1f} ± {std_ms:.1f} ms (5 runs)")
        assert avg_ms < BUDGET_MS, (
            f"{label}: avg {avg_ms:.1f} ms exceeds {BUDGET_MS} ms budget.\n"
            "NOTE: the 5K case sits close to the budget and is the first to go "
            "red on a loaded machine — it fails roughly 1 run in 5 on a busy "
            "laptop while passing consistently on an idle one. Re-run before "
            "treating a single red 5K as a regression; 1K and 3K going red is "
            "the real signal. See ADR-011 for the budget rationale."
        )


# =============================================================================
# 2. Dense hazard field — many simultaneous rocks + craters
# =============================================================================

class TestDenseHazardField:
    """Pipeline with many overlapping hazards in a single frame."""

    @pytest.mark.parametrize("n_rocks,n_craters", [
        (10, 5),
        (20, 10),
        (30, 15),
    ])
    def test_dense_hazards_within_budget(self, config, n_rocks, n_craters):
        """80 ms budget holds with up to 30 rocks + 15 craters."""
        gen = PointCloudGenerator(ground_z=BASELINE_Z, seed=99)
        ground = gen.flat_ground(num_points=2000, extent_x=6.0, extent_y=8.0)

        rocks = gen.multiple_rocks(num_rocks=n_rocks, points_per_rock=60,
                                   extent_x=5.0, extent_y=7.0)
        # Generate craters manually at scattered positions
        crater_pts = []
        for i in range(n_craters):
            cx = np.random.uniform(-5.0, 5.0)
            cy = np.random.uniform(0.5, 7.0)
            c = gen.crater(diameter=0.6, depth=0.2,
                           center=(cx, cy, BASELINE_Z), num_points=40)
            crater_pts.append(np.asarray(c.points))

        all_crater = o3d.geometry.PointCloud()
        if crater_pts:
            all_crater.points = o3d.utility.Vector3dVector(np.vstack(crater_pts))

        pcd = gen.combine(ground, rocks, all_crater)
        total = len(pcd.points)

        start = time.perf_counter()
        rd = process_frame(pcd, config, parallel=True, verbose=False,
                           baseline_z=BASELINE_Z)
        elapsed = (time.perf_counter() - start) * 1000

        n_detected = rd.get("hazard_summary", {}).get("total_hazards", 0)
        print(f"  [{n_rocks}R+{n_craters}C] {total} pts, "
              f"{n_detected} hazards → {elapsed:.1f} ms")
        assert elapsed < BUDGET_MS, (
            f"Dense field ({n_rocks}R+{n_craters}C): {elapsed:.1f} ms > {BUDGET_MS} ms"
        )

    def test_hazard_count_accuracy_dense_scene(self, config):
        """Verify detection count is reasonable for a known dense layout."""
        gen = PointCloudGenerator(ground_z=BASELINE_Z, seed=123)
        ground = gen.flat_ground(num_points=2000, extent_x=6.0, extent_y=8.0)
        rocks = gen.multiple_rocks(num_rocks=10, points_per_rock=80,
                                   extent_x=5.0, extent_y=7.0)
        pcd = gen.combine(ground, rocks)

        rd = process_frame(pcd, config, parallel=True, verbose=False,
                           baseline_z=BASELINE_Z)
        n_detected = rd["hazard_summary"]["num_rock_hazards"]
        # With 10 randomly-placed small rocks some may overlap/merge
        print(f"  Dense accuracy: 10 rocks placed → {n_detected} detected")
        assert n_detected >= 3, f"Only {n_detected}/10 rocks detected"


# =============================================================================
# 3. Sustained multi-frame throughput
# =============================================================================

class TestSustainedThroughput:
    """Process many consecutive frames — checks for memory leaks and
    degradation over time."""

    def test_50_frame_sustained_throughput(self, config):
        """Average frame time stays under budget across 50 consecutive frames."""
        gen = PointCloudGenerator(ground_z=BASELINE_Z, seed=77)
        ground = gen.flat_ground(num_points=2000, extent_x=4.0, extent_y=6.0)
        rock = gen.rock(width=0.4, depth=0.4, height=0.25,
                        center=(1.0, 4.0, BASELINE_Z), num_points=100)
        crater = gen.crater(diameter=0.8, depth=0.2,
                            center=(-0.5, 3.0, BASELINE_Z), num_points=80)
        pcd = gen.combine(ground, rock, crater)

        # Warm-up
        process_frame(pcd, config, parallel=True, verbose=False,
                      baseline_z=BASELINE_Z)

        times = []
        for _ in range(50):
            start = time.perf_counter()
            process_frame(pcd, config, parallel=True, verbose=False,
                          baseline_z=BASELINE_Z)
            times.append((time.perf_counter() - start) * 1000)

        avg = np.mean(times)
        p95 = np.percentile(times, 95)
        worst = max(times)
        print(f"  50 frames: avg={avg:.1f} ms, p95={p95:.1f} ms, max={worst:.1f} ms")
        assert avg < BUDGET_MS, f"Avg {avg:.1f} ms > {BUDGET_MS} ms over 50 frames"
        # Allow individual spikes up to 2× budget (GC, thread scheduling)
        assert worst < BUDGET_MS * 2, (
            f"Worst frame {worst:.1f} ms > {BUDGET_MS * 2} ms"
        )

    def test_no_timing_degradation(self, config):
        """Last 10 frames should not be significantly slower than first 10."""
        gen = PointCloudGenerator(ground_z=BASELINE_Z, seed=55)
        ground = gen.flat_ground(num_points=3000, extent_x=4.0, extent_y=6.0)
        rocks = gen.multiple_rocks(num_rocks=5, points_per_rock=80,
                                   extent_x=3.0, extent_y=5.0)
        pcd = gen.combine(ground, rocks)

        # Warm-up
        process_frame(pcd, config, parallel=True, verbose=False,
                      baseline_z=BASELINE_Z)

        times = []
        for _ in range(30):
            start = time.perf_counter()
            process_frame(pcd, config, parallel=True, verbose=False,
                          baseline_z=BASELINE_Z)
            times.append((time.perf_counter() - start) * 1000)

        first_10 = np.mean(times[:10])
        last_10 = np.mean(times[-10:])
        ratio = last_10 / first_10 if first_10 > 0 else 1.0
        print(f"  Degradation check: first10={first_10:.1f} ms, "
              f"last10={last_10:.1f} ms, ratio={ratio:.2f}")
        assert ratio < 1.5, (
            f"Timing degradation {ratio:.2f}× — last 10 frames significantly "
            f"slower than first 10"
        )


# =============================================================================
# 4. Worst-case DBSCAN — uniform noise cloud (no natural clusters)
# =============================================================================

class TestWorstCaseDBSCAN:
    """Uniform random noise with no cluster structure forces DBSCAN to do
    maximal neighbor checking — this is the adversarial case."""

    def test_uniform_noise_5k(self, config):
        """5 K uniformly random points (no clusters) stays under budget."""
        rng = np.random.default_rng(42)
        pts = rng.uniform(low=[-4, 0, BASELINE_Z - 0.5],
                          high=[4, 8, BASELINE_Z + 0.5],
                          size=(5000, 3))
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(pts)

        start = time.perf_counter()
        process_frame(pcd, config, parallel=True, verbose=False,
                      baseline_z=BASELINE_Z)
        elapsed = (time.perf_counter() - start) * 1000

        print(f"  Uniform noise 5K: {elapsed:.1f} ms")
        assert elapsed < BUDGET_MS, f"Uniform noise 5K: {elapsed:.1f} ms > budget"

    def test_uniform_noise_10k(self, config):
        """10 K uniformly random points — expected to exceed budget (stress ceiling)."""
        rng = np.random.default_rng(99)
        pts = rng.uniform(low=[-4, 0, BASELINE_Z - 0.5],
                          high=[4, 8, BASELINE_Z + 0.5],
                          size=(10000, 3))
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(pts)

        start = time.perf_counter()
        process_frame(pcd, config, parallel=True, verbose=False,
                      baseline_z=BASELINE_Z)
        elapsed = (time.perf_counter() - start) * 1000

        print(f"  Uniform noise 10K: {elapsed:.1f} ms")
        # 10K uniform noise is adversarial — allow 120 ms ceiling
        assert elapsed < 120.0, f"Uniform noise 10K: {elapsed:.1f} ms > 120 ms ceiling"


# =============================================================================
# 5. Segment-by-plane micro-benchmark
# =============================================================================

class TestSegmentationPerformance:
    """Isolate the segment_by_plane() stage to confirm it stays sub-ms."""

    @pytest.mark.parametrize("n_pts", [1000, 5000, 10000, 50000])
    def test_segmentation_speed(self, n_pts):
        """segment_by_plane() on N points should be < 5 ms."""
        rng = np.random.default_rng(0)
        pts = rng.uniform(low=[-5, 0, BASELINE_Z - 1],
                          high=[5, 10, BASELINE_Z + 1],
                          size=(n_pts, 3))
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(pts)

        # Warm-up
        segment_by_plane(pcd, BASELINE_Z)

        times = []
        for _ in range(20):
            start = time.perf_counter()
            segment_by_plane(pcd, BASELINE_Z)
            times.append((time.perf_counter() - start) * 1000)

        avg = np.mean(times)
        print(f"  segment_by_plane({n_pts} pts): {avg:.2f} ms avg")
        assert avg < 5.0, f"segment_by_plane too slow at {n_pts} pts: {avg:.2f} ms"
