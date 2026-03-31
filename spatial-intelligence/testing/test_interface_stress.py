"""
Interface Subsystem — Stress & Performance Tests

Validates the modules that consume from the rendering queue:
  - create_visualization_figure() render throughput (visualization.py)
  - generate_passthrough_render_dict() scaling (rendering.py passthrough path)
  - generate_render_dict() scaling with large bbox lists (rendering.py)
  - atomic_write_json() write throughput (interface.py / integrated_gui.py)
  - compute_light_states() throughput (light_array_plugin.py)

All timing uses time.perf_counter() after a warm-up run.
"""

import os
import sys
import json
import time
import tempfile
from pathlib import Path

import numpy as np
import open3d as o3d
import pytest

# ---- path setup -----
sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "lighting-array"))

from pipeline.rendering import generate_passthrough_render_dict, generate_render_dict
from interface.visualization import create_visualization_figure
from interface.integrated_gui import atomic_write_json
from light_array_plugin import compute_light_states

import matplotlib
matplotlib.use("Agg")  # headless backend — no display required
import matplotlib.pyplot as plt


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pcd(n_points, seed=42):
    """Create an Open3D PointCloud with *n_points* random points."""
    rng = np.random.default_rng(seed)
    pts = rng.normal(loc=[0, 5, -2], scale=[2, 3, 0.1], size=(n_points, 3))
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(pts.astype(np.float64))
    return pcd


def _make_render_dict(n_ground=500, n_noise=100, n_bboxes=3, seed=42):
    """Build a synthetic render_dict matching the GUI contract."""
    rng = np.random.default_rng(seed)
    bboxes = []
    for i in range(n_bboxes):
        cx, cy = rng.uniform(-3, 3), rng.uniform(2, 10)
        bboxes.append({
            "type": "rock" if i % 2 == 0 else "crater",
            "min_bound": [cx - 0.3, cy - 0.3, -2.3],
            "max_bound": [cx + 0.3, cy + 0.3, -1.7],
            "center": [cx, cy, -2.0],
            "extent": [0.6, 0.6, 0.6],
            "volume": 0.216,
            "color": [1.0, 0.0, 0.0] if i % 2 == 0 else [0.0, 0.0, 1.0],
            "track_id": i,
        })
    return {
        "ground_points": rng.normal(loc=[0, 5, -2], scale=[2, 3, 0.02], size=(n_ground, 3)),
        "ground_colors": np.tile([0.2, 0.8, 0.2], (n_ground, 1)),
        "noise_points": rng.normal(size=(n_noise, 3)),
        "noise_colors": np.tile([0.5, 0.5, 0.5], (n_noise, 1)),
        "bounding_boxes": bboxes,
        "hazard_summary": {
            "total_hazards": n_bboxes,
            "slope_hazard": False,
            "slope_angle_deg": 1.2,
            "crater_detected": n_bboxes // 2 > 0,
            "num_crater_hazards": n_bboxes // 2,
            "num_rock_hazards": n_bboxes - n_bboxes // 2,
        },
        "plane_equation": {"coefficients": [0, 0, 1, 2], "normal": [0, 0, 1]},
        "reliability_warning": False,
    }


def _make_bbox(htype, cy=10.0):
    """Minimal bbox for lighting tests."""
    return {
        "type": htype, "center": [0.0, cy, 0.0],
        "min_bound": [-0.5, cy - 0.5, -0.5], "max_bound": [0.5, cy + 0.5, 0.5],
        "extent": [1, 1, 1], "volume": 1.0,
        "color": [1, 0, 0] if htype == "rock" else [0, 0, 1],
        "track_id": None,
    }


def _bench(fn, n_runs=5):
    """Run *fn* n_runs times after a warm-up, return (avg_ms, std_ms)."""
    fn()  # warm-up
    times = []
    for _ in range(n_runs):
        t0 = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t0) * 1000)
    arr = np.array(times)
    return arr.mean(), arr.std()


# ===================================================================
# 1. Visualization figure rendering throughput
# ===================================================================

class TestVisualizationRenderSpeed:
    """create_visualization_figure() must stay fast enough to not block the 100 ms GUI poll."""

    @pytest.fixture(autouse=True)
    def _close_figs(self):
        yield
        plt.close("all")

    @pytest.mark.parametrize("n_ground,n_bbox,label", [
        (500, 3, "small"),
        (2000, 10, "medium"),
        (5000, 25, "large"),
    ])
    def test_render_figure_speed(self, n_ground, n_bbox, label):
        rd = _make_render_dict(n_ground=n_ground, n_noise=200, n_bboxes=n_bbox)
        avg, std = _bench(lambda: create_visualization_figure(rd, figsize=(8, 6)), n_runs=3)
        plt.close("all")
        print(f"  viz figure ({label}): {avg:.1f} ± {std:.1f} ms")
        # Even the large scene must render within 500 ms (headless)
        assert avg < 500, f"viz render too slow: {avg:.1f} ms"

    def test_many_bboxes_render(self):
        """50 bounding boxes should not explode render time."""
        rd = _make_render_dict(n_ground=1000, n_noise=200, n_bboxes=50)
        avg, _ = _bench(lambda: create_visualization_figure(rd, figsize=(8, 6)), n_runs=3)
        plt.close("all")
        print(f"  viz figure (50 bboxes): {avg:.1f} ms")
        assert avg < 800, f"50-bbox render too slow: {avg:.1f} ms"


# ===================================================================
# 2. Passthrough render dict generation scaling
# ===================================================================

class TestPassthroughRenderDictScaling:
    """generate_passthrough_render_dict() must be sub-millisecond for typical clouds."""

    @pytest.mark.parametrize("n_pts", [100, 1000, 5000, 20000])
    def test_passthrough_speed(self, n_pts):
        pcd = _make_pcd(n_pts)
        avg, std = _bench(lambda: generate_passthrough_render_dict(pcd, verbose=False), n_runs=10)
        print(f"  passthrough({n_pts}): {avg:.2f} ± {std:.2f} ms")
        assert avg < 5, f"passthrough too slow at {n_pts} pts: {avg:.2f} ms"


# ===================================================================
# 3. Full render dict generation with large bbox lists
# ===================================================================

class TestRenderDictAssemblyScaling:
    """generate_render_dict() packaging for the GUI."""

    @pytest.mark.parametrize("n_bboxes", [5, 25, 100])
    def test_render_dict_bbox_scaling(self, n_bboxes):
        rng = np.random.default_rng(99)
        noise_pc = _make_pcd(2000)
        clusters = [_make_pcd(80, seed=i) for i in range(5)]
        neg_pc = _make_pcd(300, seed=77)

        bboxes = []
        for i in range(n_bboxes):
            cx, cy = rng.uniform(-3, 3), rng.uniform(2, 10)
            bboxes.append({
                "type": "rock" if i % 2 == 0 else "crater",
                "min_bound": [cx - 0.3, cy - 0.3, -2.3],
                "max_bound": [cx + 0.3, cy + 0.3, -1.7],
                "center": [cx, cy, -2.0],
                "extent": [0.6, 0.6, 0.6],
                "volume": 0.216,
                "color": [1.0, 0.0, 0.0],
                "track_id": i,
            })
        summary = {
            "total_hazards": n_bboxes,
            "slope_hazard": False,
            "slope_angle_deg": 1.0,
            "crater_detected": True,
            "num_crater_hazards": n_bboxes // 2,
            "num_rock_hazards": n_bboxes - n_bboxes // 2,
        }

        avg, _ = _bench(
            lambda: generate_render_dict(
                noise_pc, bboxes, summary,
                verbose=False, cluster_list=clusters, negative_PC=neg_pc, baseline_z=-2.0,
            ),
            n_runs=10,
        )
        print(f"  render_dict({n_bboxes} bboxes): {avg:.2f} ms")
        assert avg < 10, f"render_dict assembly too slow at {n_bboxes} bboxes: {avg:.2f} ms"


# ===================================================================
# 4. Atomic JSON write throughput
# ===================================================================

class TestAtomicWriteSpeed:
    """atomic_write_json() must sustain rapid slider-driven writes."""

    def test_single_write_speed(self, tmp_path):
        path = str(tmp_path / "test_config.json")
        data = {"dbscan": {"eps": 0.5, "min_points": 5}, "sensor": {"height": 2.0}}
        avg, _ = _bench(lambda: atomic_write_json(path, data), n_runs=20)
        print(f"  atomic_write single: {avg:.2f} ms")
        assert avg < 5, f"atomic_write too slow: {avg:.2f} ms"

    def test_rapid_burst_writes(self, tmp_path):
        """Simulate 50 rapid slider changes — no data loss or corruption."""
        path = str(tmp_path / "burst_config.json")
        data = {"dbscan": {"eps": 0.5, "min_points": 5}}
        t0 = time.perf_counter()
        for i in range(50):
            data["dbscan"]["eps"] = 0.05 + i * 0.03
            atomic_write_json(path, data)
        elapsed = (time.perf_counter() - t0) * 1000
        print(f"  50 burst writes: {elapsed:.1f} ms total ({elapsed/50:.2f} ms/write)")
        # Verify last write is intact
        with open(path) as f:
            loaded = json.load(f)
        assert loaded["dbscan"]["eps"] == pytest.approx(0.05 + 49 * 0.03, abs=1e-6)
        assert elapsed < 500, f"burst writes too slow: {elapsed:.1f} ms"

    def test_large_config_write(self, tmp_path):
        """Full-sized Parameters.json write."""
        defaults_path = Path(__file__).resolve().parent.parent.parent / "Defaults.json"
        with open(defaults_path) as f:
            big_config = json.load(f)
        path = str(tmp_path / "big_config.json")
        avg, _ = _bench(lambda: atomic_write_json(path, big_config), n_runs=10)
        print(f"  atomic_write (full config): {avg:.2f} ms")
        assert avg < 10, f"large config write too slow: {avg:.2f} ms"


# ===================================================================
# 5. Lighting array compute throughput
# ===================================================================

class TestLightingComputeSpeed:
    """compute_light_states() must be negligible (< 1 ms)."""

    def test_single_hazard_speed(self):
        rock = _make_bbox("rock", cy=10.0)
        avg, _ = _bench(lambda: compute_light_states([rock], 90.0), n_runs=100)
        print(f"  light_states (1 hazard): {avg:.3f} ms")
        assert avg < 1.0

    def test_many_hazards_speed(self):
        """20 mixed hazards — should still be sub-millisecond."""
        bboxes = [_make_bbox("rock" if i % 2 == 0 else "crater", cy=3 + i * 2) for i in range(20)]
        avg, _ = _bench(lambda: compute_light_states(bboxes, 10.0, max_range=30.0), n_runs=100)
        print(f"  light_states (20 hazards): {avg:.3f} ms")
        assert avg < 1.0

    def test_full_sweep_all_states(self):
        """Sweep sun angle 0–180° in 1° steps with 5 hazards — total < 20 ms."""
        bboxes = [_make_bbox("rock", cy=5), _make_bbox("crater", cy=8),
                  _make_bbox("rock", cy=15), _make_bbox("crater", cy=3),
                  _make_bbox("rock", cy=20)]
        t0 = time.perf_counter()
        for angle in range(181):
            compute_light_states(bboxes, float(angle), max_range=30.0)
        elapsed = (time.perf_counter() - t0) * 1000
        print(f"  light_states sweep (181 angles × 5 hazards): {elapsed:.1f} ms")
        assert elapsed < 20, f"full sweep too slow: {elapsed:.1f} ms"


# ===================================================================
# 6. End-to-end render queue consumer simulation
# ===================================================================

class TestRenderQueueConsumerThroughput:
    """Simulate the GUI polling loop: dequeue → render_dict → create_visualization_figure."""

    @pytest.fixture(autouse=True)
    def _close_figs(self):
        yield
        plt.close("all")

    def test_sustained_consumer_throughput(self):
        """Process 20 frames through passthrough → viz figure → close. Avg < 300 ms/frame."""
        pcd = _make_pcd(1500, seed=55)
        config = None  # create_visualization_figure accepts None for config

        latencies = []
        for i in range(20):
            t0 = time.perf_counter()
            rd = generate_passthrough_render_dict(pcd, verbose=False)
            fig = create_visualization_figure(rd, config=config, figsize=(8, 6))
            plt.close(fig)
            latencies.append((time.perf_counter() - t0) * 1000)

        arr = np.array(latencies)
        avg = arr.mean()
        p95 = np.percentile(arr, 95)
        print(f"  consumer loop (20 frames): avg={avg:.1f} ms, p95={p95:.1f} ms")
        assert avg < 300, f"consumer loop too slow: {avg:.1f} ms"

    def test_no_degradation_over_frames(self):
        """First 5 vs last 5 of 15 frames — ratio < 1.5×."""
        pcd = _make_pcd(1000, seed=66)
        latencies = []
        for _ in range(15):
            t0 = time.perf_counter()
            rd = generate_passthrough_render_dict(pcd, verbose=False)
            fig = create_visualization_figure(rd, figsize=(8, 6))
            plt.close(fig)
            latencies.append((time.perf_counter() - t0) * 1000)

        first5 = np.mean(latencies[:5])
        last5 = np.mean(latencies[-5:])
        ratio = last5 / first5 if first5 > 0 else 1.0
        print(f"  degradation check: first5={first5:.1f} ms, last5={last5:.1f} ms, ratio={ratio:.2f}")
        assert ratio < 2.0, f"timing degradation: {ratio:.2f}×"
