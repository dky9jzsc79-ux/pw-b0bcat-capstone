"""
Data-Link Characterization Tests

Goes beyond pass/fail to report *where* and *how* the data-link conversion
path degrades.  Each test prints a diagnostic table and optionally saves
a PNG plot (set SAVE_PLOTS=True or pass --save-plots).

Test areas
----------
1. Float32 precision vs. coordinate magnitude  (precision cliff)
2. Adversarial / pathological inputs           (NaN, Inf, subnormals)
3. Throughput profiling at scale               (allocation knee)
4. Frame-to-frame noise amplification          (jitter analysis)
5. Metadata fidelity under extreme values      (velocity / SNR limits)

Usage:
    cd data-link/DL-tests-booster-pack && python -m pytest test_datalink_characterization.py -v -s
    cd data-link/DL-tests-booster-pack && python -m pytest test_datalink_characterization.py -v -s --save-plots
"""

import sys
import os
import time
import textwrap
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'spatial-intelligence'))

import open3d as o3d
from testing.test_data_gen import PointCloudGenerator
from read_tlv_terminal import to_xyz_array, xyz_to_pointcloud, pack_velocity_snr_as_rgb

GROUND_Z = -2.0
SAVE_PLOTS = False  # overridden by --save-plots fixture
PLOT_DIR = os.path.join(os.path.dirname(__file__), "characterization_plots")


@pytest.fixture(autouse=True, scope="session")
def _save_plots_flag(request):
    global SAVE_PLOTS
    SAVE_PLOTS = request.config.getoption("--save-plots", default=False)
    if SAVE_PLOTS:
        os.makedirs(PLOT_DIR, exist_ok=True)


def _roundtrip(pts_f64):
    """float64 → list → to_xyz_array(float32) → xyz_to_pointcloud(float64)."""
    x, y, z = pts_f64[:, 0].tolist(), pts_f64[:, 1].tolist(), pts_f64[:, 2].tolist()
    xyz_f32 = to_xyz_array(x, y, z)
    pcd = xyz_to_pointcloud(xyz_f32)
    return np.asarray(pcd.points), xyz_f32


def _table(headers, rows, col_widths=None):
    """Print a simple ASCII table."""
    if col_widths is None:
        col_widths = [max(len(str(h)), max(len(str(r[i])) for r in rows))
                      for i, h in enumerate(headers)]
    fmt = "  ".join(f"{{:<{w}}}" for w in col_widths)
    print()
    print(fmt.format(*headers))
    print(fmt.format(*["-" * w for w in col_widths]))
    for row in rows:
        print(fmt.format(*row))
    print()


# ============================================================================
# 1. Float32 precision vs. coordinate magnitude
# ============================================================================

class TestPrecisionProfile:
    """Sweep coordinate magnitudes and report actual truncation error."""

    MAGNITUDES = [0.01, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 16.0, 20.0, 30.0, 50.0, 100.0]

    def test_precision_vs_magnitude(self):
        """Report max/mean error at each coordinate magnitude."""
        rng = np.random.default_rng(42)
        rows = []
        magnitudes, max_errs, mean_errs = [], [], []

        for mag in self.MAGNITUDES:
            # 50 points uniformly in [-mag, +mag] (max radar output per frame)
            pts_f64 = rng.uniform(-mag, mag, size=(50, 3))
            pts_out, _ = _roundtrip(pts_f64)
            err = np.abs(pts_out - pts_f64)
            max_e = err.max()
            mean_e = err.mean()
            within_1mm = (err < 1e-3).all()
            rows.append([
                f"{mag:>8.2f} m",
                f"{max_e:.2e}",
                f"{mean_e:.2e}",
                "YES" if within_1mm else "NO",
            ])
            magnitudes.append(mag)
            max_errs.append(max_e)
            mean_errs.append(mean_e)

        _table(["Magnitude", "Max Error", "Mean Error", "< 1 mm?"],
               rows, col_widths=[12, 12, 12, 8])

        if SAVE_PLOTS:
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(8, 4))
            ax.semilogy(magnitudes, max_errs, "o-", label="Max error")
            ax.semilogy(magnitudes, mean_errs, "s--", label="Mean error")
            ax.axhline(1e-3, ls=":", color="red", label="1 mm threshold")
            ax.set_xlabel("Coordinate Magnitude (m)")
            ax.set_ylabel("Absolute Error (m)")
            ax.set_title("float32 Truncation Error vs. Coordinate Magnitude")
            ax.legend()
            ax.grid(True, alpha=0.3)
            plt.tight_layout()
            plt.savefig(os.path.join(PLOT_DIR, "precision_vs_magnitude.png"), dpi=150)
            plt.close()
            print(f"  Plot saved → {PLOT_DIR}/precision_vs_magnitude.png")

        # Hard assertion: within radar's actual operating range (≤30 m),
        # max error must stay under 2 mm
        for mag, max_e in zip(magnitudes, max_errs):
            if mag <= 30.0:
                assert max_e < 2e-3, (
                    f"At magnitude {mag} m, max error {max_e:.2e} exceeds 2 mm")

    def test_per_axis_error_distribution(self):
        """Check whether one axis accumulates more error than others."""
        rng = np.random.default_rng(77)
        pts_f64 = rng.uniform(-30, 30, size=(50, 3))
        pts_out, _ = _roundtrip(pts_f64)
        err = np.abs(pts_out - pts_f64)

        rows = []
        for i, axis in enumerate(["X (lateral)", "Y (forward)", "Z (up)"]):
            ax_err = err[:, i]
            rows.append([axis, f"{ax_err.max():.2e}", f"{ax_err.mean():.2e}",
                         f"{np.median(ax_err):.2e}"])

        _table(["Axis", "Max Error", "Mean Error", "Median Error"],
               rows, col_widths=[14, 12, 12, 12])


# ============================================================================
# 2. Adversarial / pathological inputs
# ============================================================================

class TestAdversarialInputs:
    """What happens with NaN, Inf, subnormals, negative zero?"""

    def test_nan_propagation(self):
        """NaN in → NaN out (should not crash or silently become 0)."""
        pts = np.array([[1.0, np.nan, -2.0], [np.nan, 5.0, -2.0]], dtype=np.float64)
        pts_out, xyz_f32 = _roundtrip(pts)

        nan_in = np.isnan(pts)
        nan_out = np.isnan(pts_out)
        propagated = (nan_in == nan_out).all()
        print(f"\n  NaN propagation: {'PRESERVED' if propagated else 'CHANGED'}")
        print(f"  Input NaN positions:  {list(zip(*np.where(nan_in)))}")
        print(f"  Output NaN positions: {list(zip(*np.where(nan_out)))}")
        # NaN should propagate, not silently become zero
        assert propagated, "NaN was silently altered during conversion"

    def test_inf_propagation(self):
        """±Inf should propagate or be detectable."""
        pts = np.array([[np.inf, 0, -2], [-np.inf, 5, -2], [1, 1, -2]], dtype=np.float64)
        pts_out, xyz_f32 = _roundtrip(pts)

        inf_in = np.isinf(pts)
        inf_out = np.isinf(pts_out)
        print(f"\n  Inf propagation: input {inf_in.sum()} infs → output {inf_out.sum()} infs")
        assert inf_out.sum() >= inf_in.sum(), "Inf was silently dropped"

    def test_negative_zero(self):
        """-0.0 should not cause issues."""
        pts = np.array([[-0.0, -0.0, -2.0]], dtype=np.float64)
        pts_out, _ = _roundtrip(pts)
        # -0.0 == 0.0 in IEEE 754, so the value should be correct
        np.testing.assert_allclose(pts_out, [[0.0, 0.0, -2.0]], atol=1e-7)
        print("\n  Negative zero: handled correctly")

    def test_subnormal_floats(self):
        """Subnormal (denormalized) floats near zero."""
        tiny = np.finfo(np.float32).tiny  # smallest normal float32
        subnormal = tiny / 100.0          # denormalized territory
        pts = np.array([[subnormal, subnormal, -2.0]], dtype=np.float64)
        pts_out, xyz_f32 = _roundtrip(pts)

        x_out = pts_out[0, 0]
        print(f"\n  Subnormal input:  {subnormal:.6e}")
        print(f"  Round-trip output: {x_out:.6e}")
        print(f"  Flushed to zero:  {x_out == 0.0}")
        # Subnormals may flush to zero in float32 — document but don't fail
        # as it's sub-micrometer and irrelevant for radar data

    def test_adversarial_metadata_nan(self):
        """NaN in velocity/SNR arrays."""
        n = 5
        velocity = np.array([1.0, np.nan, 3.0, np.inf, -np.inf])
        snr = np.array([np.nan, 10.0, np.inf, -np.inf, 0.0])
        rgb = pack_velocity_snr_as_rgb(velocity, snr, n)

        rows = []
        for i in range(n):
            rows.append([f"Point {i}",
                         f"vel={velocity[i]:>10}", f"R={rgb[i,0]:>10}",
                         f"snr={snr[i]:>10}", f"B={rgb[i,2]:>10}"])
        _table(["Point", "Vel In", "R Out", "SNR In", "B Out"],
               rows, col_widths=[8, 14, 14, 14, 14])
        # Just verify it doesn't crash — document behavior
        assert rgb.shape == (n, 3)


# ============================================================================
# 3. Throughput profiling
# ============================================================================

class TestThroughputProfile:
    """Measure conversion time at increasing point counts to find the knee."""

    POINT_COUNTS = [5, 10, 20, 30, 50, 75, 100, 150, 200]

    def test_conversion_throughput(self):
        """Profile to_xyz_array + xyz_to_pointcloud at each scale."""
        rng = np.random.default_rng(42)
        rows = []
        counts, times_arr, times_pcd = [], [], []

        for n in self.POINT_COUNTS:
            pts = rng.normal(loc=[0, 5, -2], scale=[2, 3, 0.1], size=(n, 3))
            x, y, z = pts[:, 0].tolist(), pts[:, 1].tolist(), pts[:, 2].tolist()

            # Warm-up
            xyz = to_xyz_array(x, y, z)
            xyz_to_pointcloud(xyz)

            # Benchmark to_xyz_array
            t0 = time.perf_counter()
            for _ in range(10):
                xyz = to_xyz_array(x, y, z)
            t_arr = (time.perf_counter() - t0) / 10 * 1000

            # Benchmark xyz_to_pointcloud
            vel = rng.uniform(-5, 5, n)
            snr = rng.uniform(0, 30, n)
            t0 = time.perf_counter()
            for _ in range(10):
                xyz_to_pointcloud(xyz, velocity=vel, snr=snr)
            t_pcd = (time.perf_counter() - t0) / 10 * 1000

            total = t_arr + t_pcd
            throughput = n / (total / 1000) if total > 0 else float('inf')
            rows.append([f"{n:>7,}", f"{t_arr:>8.2f}", f"{t_pcd:>8.2f}",
                         f"{total:>8.2f}", f"{throughput:>12,.0f}"])
            counts.append(n)
            times_arr.append(t_arr)
            times_pcd.append(t_pcd)

        _table(["Points", "Array ms", "PCD ms", "Total ms", "Points/sec"],
               rows, col_widths=[9, 10, 10, 10, 14])

        if SAVE_PLOTS:
            import matplotlib.pyplot as plt
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))
            ax1.plot(counts, times_arr, "o-", label="to_xyz_array")
            ax1.plot(counts, times_pcd, "s-", label="xyz_to_pointcloud")
            ax1.plot(counts, [a + p for a, p in zip(times_arr, times_pcd)],
                     "D--", color="black", label="Total")
            ax1.set_xlabel("Point Count")
            ax1.set_ylabel("Time (ms)")
            ax1.set_title("Conversion Latency vs. Point Count")
            ax1.legend()
            ax1.grid(True, alpha=0.3)

            throughputs = [n / ((a + p) / 1000) for n, a, p in
                          zip(counts, times_arr, times_pcd)]
            ax2.semilogx(counts, [t / 1e6 for t in throughputs], "o-", color="#C44E52")
            ax2.set_xlabel("Point Count")
            ax2.set_ylabel("Throughput (M points/sec)")
            ax2.set_title("Conversion Throughput")
            ax2.grid(True, alpha=0.3)

            plt.tight_layout()
            plt.savefig(os.path.join(PLOT_DIR, "throughput_profile.png"), dpi=150)
            plt.close()
            print(f"  Plot saved → {PLOT_DIR}/throughput_profile.png")

        # Assert: at 50 pts (max radar output per frame), total < 1 ms
        idx_50 = self.POINT_COUNTS.index(50)
        total_50 = times_arr[idx_50] + times_pcd[idx_50]
        assert total_50 < 1, f"50-point conversion took {total_50:.3f} ms (> 1 ms)"


# ============================================================================
# 4. Frame-to-frame noise amplification
# ============================================================================

class TestNoiseAmplification:
    """Does the conversion path amplify or dampen small per-frame variations?"""

    N_FRAMES = 30
    NOISE_SIGMA = 0.005  # 5 mm radar noise (typical)

    def test_noise_amplification_ratio(self):
        """Compare input noise sigma to output noise sigma across frames."""
        rng = np.random.default_rng(42)
        gen = PointCloudGenerator(ground_z=GROUND_Z, seed=42)

        # Base scene — same every frame
        base_pcd = gen.flat_ground(num_points=50, extent_x=4.0, extent_y=6.0)
        base_pts = np.asarray(base_pcd.points)

        input_stds = []
        output_stds = []

        for f in range(self.N_FRAMES):
            # Add small per-frame noise (simulating radar jitter)
            noise = rng.normal(0, self.NOISE_SIGMA, size=base_pts.shape)
            noisy_pts = base_pts + noise
            pts_out, _ = _roundtrip(noisy_pts)

            # Measure deviation from base
            input_stds.append(np.std(noisy_pts - base_pts))
            output_stds.append(np.std(pts_out - base_pts))

        in_mean = np.mean(input_stds)
        out_mean = np.mean(output_stds)
        ratio = out_mean / in_mean if in_mean > 0 else 1.0

        rows = [
            ["Input noise σ", f"{in_mean:.6f} m"],
            ["Output noise σ", f"{out_mean:.6f} m"],
            ["Amplification ratio", f"{ratio:.4f}×"],
            ["Verdict", "NEUTRAL" if 0.99 < ratio < 1.01
                        else "AMPLIFIED" if ratio > 1.01 else "DAMPENED"],
        ]
        _table(["Metric", "Value"], rows, col_widths=[22, 16])

        if SAVE_PLOTS:
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(7, 4))
            frames = np.arange(1, self.N_FRAMES + 1)
            ax.plot(frames, input_stds, "o-", markersize=3, label="Input σ")
            ax.plot(frames, output_stds, "s-", markersize=3, label="Output σ")
            ax.set_xlabel("Frame #")
            ax.set_ylabel("Std Dev from Base (m)")
            ax.set_title(f"Noise Amplification — ratio = {ratio:.4f}×")
            ax.legend()
            ax.grid(True, alpha=0.3)
            plt.tight_layout()
            plt.savefig(os.path.join(PLOT_DIR, "noise_amplification.png"), dpi=150)
            plt.close()
            print(f"  Plot saved → {PLOT_DIR}/noise_amplification.png")

        # float32 quantization adds noise, but shouldn't amplify by > 2%
        assert ratio < 1.02, f"Conversion amplifies noise by {ratio:.4f}×"

    def test_point_drift_histogram(self):
        """Distribution of per-point drift across round-trip."""
        rng = np.random.default_rng(99)
        pts_f64 = rng.normal(loc=[0, 5, -2], scale=[2, 3, 0.1], size=(50, 3))
        pts_out, _ = _roundtrip(pts_f64)
        drift = np.linalg.norm(pts_out - pts_f64, axis=1)

        rows = [
            ["Min drift", f"{drift.min():.2e} m"],
            ["Mean drift", f"{drift.mean():.2e} m"],
            ["Median drift", f"{np.median(drift):.2e} m"],
            ["P95 drift", f"{np.percentile(drift, 95):.2e} m"],
            ["P99 drift", f"{np.percentile(drift, 99):.2e} m"],
            ["Max drift", f"{drift.max():.2e} m"],
            ["Points > 1mm", f"{(drift > 1e-3).sum()} / {len(drift)}"],
        ]
        _table(["Statistic", "Value"], rows, col_widths=[16, 20])

        if SAVE_PLOTS:
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(7, 4))
            ax.hist(drift * 1e6, bins=50, color="#4C72B0", edgecolor="black", linewidth=0.5)
            ax.axvline(np.median(drift) * 1e6, ls="--", color="red",
                       label=f"median = {np.median(drift)*1e6:.1f} μm")
            ax.set_xlabel("Per-point Drift (μm)")
            ax.set_ylabel("Count")
            ax.set_title("Round-Trip Drift Distribution (50 points)")
            ax.legend()
            plt.tight_layout()
            plt.savefig(os.path.join(PLOT_DIR, "drift_histogram.png"), dpi=150)
            plt.close()
            print(f"  Plot saved → {PLOT_DIR}/drift_histogram.png")


# ============================================================================
# 5. Metadata fidelity under extreme values
# ============================================================================

class TestMetadataFidelity:
    """Velocity and SNR at edge-of-range and beyond."""

    VELOCITY_VALUES = [-1000, -100, -10, -1, -0.001, 0, 0.001, 1, 10, 100, 1000]
    SNR_VALUES = [-50, -1, 0, 0.001, 1, 10, 30, 100, 1000, 1e6]

    def test_velocity_fidelity_sweep(self):
        """Check each velocity value survives the packing round-trip."""
        n = len(self.VELOCITY_VALUES)
        velocity = np.array(self.VELOCITY_VALUES, dtype=np.float64)
        rgb = pack_velocity_snr_as_rgb(velocity, None, n)
        rows = []
        all_match = True
        for i, v in enumerate(self.VELOCITY_VALUES):
            r_out = rgb[i, 0]
            match = np.isclose(r_out, v, rtol=1e-12)
            if not match:
                all_match = False
            rows.append([f"{v:>12}", f"{r_out:>12}", "OK" if match else "MISMATCH"])
        _table(["Velocity In", "R Channel Out", "Status"],
               rows, col_widths=[14, 14, 10])
        assert all_match, "Some velocity values were altered"

    def test_snr_fidelity_sweep(self):
        """Check each SNR value survives the packing round-trip."""
        n = len(self.SNR_VALUES)
        snr = np.array(self.SNR_VALUES, dtype=np.float64)
        rgb = pack_velocity_snr_as_rgb(None, snr, n)
        rows = []
        all_match = True
        for i, s in enumerate(self.SNR_VALUES):
            b_out = rgb[i, 2]
            match = np.isclose(b_out, s, rtol=1e-12)
            if not match:
                all_match = False
            rows.append([f"{s:>12}", f"{b_out:>12}", "OK" if match else "MISMATCH"])
        _table(["SNR In", "B Channel Out", "Status"],
               rows, col_widths=[14, 14, 10])
        assert all_match, "Some SNR values were altered"

    def test_metadata_through_pointcloud(self):
        """Extreme velocity/SNR through the full xyz_to_pointcloud path."""
        xyz = to_xyz_array([0, 1, 2], [5, 5, 5], [-2, -2, -2])
        velocity = np.array([1e6, -1e6, 0.0])
        snr = np.array([0.0, 1e6, -1e6])
        pcd = xyz_to_pointcloud(xyz, velocity=velocity, snr=snr)
        colors = np.asarray(pcd.colors)

        rows = []
        for i in range(3):
            v_ok = np.isclose(colors[i, 0], velocity[i])
            s_ok = np.isclose(colors[i, 2], snr[i])
            rows.append([f"Point {i}",
                         f"vel={velocity[i]:.0e} → R={colors[i,0]:.0e}",
                         "OK" if v_ok else "MISMATCH",
                         f"snr={snr[i]:.0e} → B={colors[i,2]:.0e}",
                         "OK" if s_ok else "MISMATCH"])
        _table(["Point", "Velocity", "Vel?", "SNR", "SNR?"],
               rows, col_widths=[8, 24, 10, 24, 10])

        np.testing.assert_allclose(colors[:, 0], velocity, rtol=1e-12)
        np.testing.assert_allclose(colors[:, 2], snr, rtol=1e-12)
