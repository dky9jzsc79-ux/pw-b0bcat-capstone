#!/usr/bin/env python3
"""
Test suite for Type 1 and Type 7 TLV unpacking with XYZ and RGB data.
Tests the unpack and pointcloud creation pipeline using real data from CSV log.
"""

import struct
import unittest
import numpy as np
import sys
import os
import csv

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

try:
    import open3d as o3d
    OPEN3D_AVAILABLE = True
except ImportError:
    OPEN3D_AVAILABLE = False
    print("Warning: open3d not installed. Some tests will be skipped.")

from read_tlv_terminal import xyz_to_pointcloud, pack_velocity_snr_as_rgb


def load_test_data_from_csv(csv_file='radar_log_20260204_121407.csv'):
    """Load test data from CSV log file."""
    data_points = []
    csv_path = os.path.join(os.path.dirname(__file__), csv_file)
    
    try:
        with open(csv_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                data_points.append({
                    'x': float(row['X(m)']),
                    'y': float(row['Y(m)']),
                    'z': float(row['Z(m)']),
                    'v': float(row['V(m/s)']),
                    'snr': int(row['SNR']),
                    'noise': int(row['Noise']),
                    'frame': int(row['Frame']) if 'Frame' in row else 0,
                    'range': float(row['Range(m)']) if 'Range(m)' in row else 0.0,
                })
    except FileNotFoundError:
        print(f"Warning: Could not find CSV file at {csv_path}. Using synthetic data.")
        return None
    
    return data_points


def test_xyz_coordinate_validation():
    """Test XYZ coordinate ranges and validity."""
    print("\n=== TEST 1: XYZ Coordinate Validation ===")
    
    data_points = load_test_data_from_csv()
    
    if data_points is None or len(data_points) == 0:
        print("⊘ Skipped: No test data available")
        return None
    
    xyz = np.array([[p['x'], p['y'], p['z']] for p in data_points], dtype=np.float64)
    
    print(f"Total points: {len(data_points)}")
    print(f"XYZ shape: {xyz.shape}")
    print(f"XYZ dtype: {xyz.dtype}")
    
    # Check for NaN/Inf
    nan_count = np.sum(np.isnan(xyz))
    inf_count = np.sum(np.isinf(xyz))
    print(f"\nData quality:")
    print(f"  NaN values: {nan_count}")
    print(f"  Inf values: {inf_count}")
    
    # Statistics
    print(f"\nCoordinate statistics:")
    print(f"  X: min={xyz[:, 0].min():.3f}, max={xyz[:, 0].max():.3f}, mean={xyz[:, 0].mean():.3f}, std={xyz[:, 0].std():.3f}")
    print(f"  Y: min={xyz[:, 1].min():.3f}, max={xyz[:, 1].max():.3f}, mean={xyz[:, 1].mean():.3f}, std={xyz[:, 1].std():.3f}")
    print(f"  Z: min={xyz[:, 2].min():.3f}, max={xyz[:, 2].max():.3f}, mean={xyz[:, 2].mean():.3f}, std={xyz[:, 2].std():.3f}")
    
    # Range calculation
    ranges = np.sqrt(xyz[:, 0]**2 + xyz[:, 1]**2 + xyz[:, 2]**2)
    print(f"\nRange statistics (√(x²+y²+z²)):")
    print(f"  min={ranges.min():.3f}, max={ranges.max():.3f}, mean={ranges.mean():.3f}")
    
    # Verify no NaN/Inf
    assert nan_count == 0, f"Found {nan_count} NaN values"
    assert inf_count == 0, f"Found {inf_count} Inf values"
    assert xyz.shape[1] == 3, "XYZ should have 3 columns"
    
    print("\n✓ XYZ coordinate validation passed!")
    return data_points


def test_velocity_snr_ranges():
    """Test velocity and SNR value ranges."""
    print("\n=== TEST 2: Velocity and SNR Ranges ===")
    
    data_points = load_test_data_from_csv()
    
    if data_points is None or len(data_points) == 0:
        print("⊘ Skipped: No test data available")
        return None
    
    velocities = np.array([p['v'] for p in data_points], dtype=np.float64)
    snrs = np.array([p['snr'] for p in data_points], dtype=np.int32)
    noises = np.array([p['noise'] for p in data_points], dtype=np.int32)
    
    print(f"Total measurements: {len(data_points)}")
    
    # Velocity stats
    print(f"\nVelocity statistics (m/s):")
    print(f"  Range: [{velocities.min():.3f}, {velocities.max():.3f}]")
    print(f"  Mean: {velocities.mean():.3f}, Std: {velocities.std():.3f}")
    print(f"  Quantiles - 25%: {np.percentile(velocities, 25):.3f}, 50%: {np.percentile(velocities, 50):.3f}, 75%: {np.percentile(velocities, 75):.3f}")
    
    # SNR stats
    print(f"\nSNR statistics (0.1dB units):")
    print(f"  Range: [{snrs.min()}, {snrs.max()}]")
    print(f"  Mean: {snrs.mean():.1f}, Std: {snrs.std():.1f}")
    
    # Noise stats
    print(f"\nNoise statistics (0.1dB units):")
    print(f"  Range: [{noises.min()}, {noises.max()}]")
    print(f"  Mean: {noises.mean():.1f}, Std: {noises.std():.1f}")
    
    # Ensure reasonable ranges for radar sensor
    assert velocities.min() > -50, "Velocity too negative"
    assert velocities.max() < 50, "Velocity too positive"
    assert snrs.min() >= 0, "SNR should be non-negative"
    assert snrs.max() < 10000, "SNR value unreasonable"
    assert noises.min() >= 0, "Noise should be non-negative"
    
    print("\n✓ Velocity and SNR ranges validated!")
    return data_points


def test_multi_frame_consistency():
    """Test consistency across multiple frames."""
    print("\n=== TEST 3: Multi-Frame Consistency ===")
    
    data_points = load_test_data_from_csv()
    
    if data_points is None or len(data_points) == 0:
        print("⊘ Skipped: No test data available")
        return None
    
    print(f"Total data points: {len(data_points)}")
    
    # Group by frame number from CSV (assuming timestamp pattern)
    frame_groups = {}
    for i, point in enumerate(data_points):
        # Use index to group (every unique set of consecutive points)
        if 'frame' in point:
            frame_id = point['frame']
        else:
            frame_id = 0  # Default frame
        
        if frame_id not in frame_groups:
            frame_groups[frame_id] = []
        frame_groups[frame_id].append(point)
    
    print(f"Unique frames: {len(frame_groups)}")
    
    # Check consistency within frames
    for frame_id, frame_data in sorted(frame_groups.items())[:5]:  # Check first 5 frames
        print(f"\n  Frame {frame_id}: {len(frame_data)} objects")
        
        # Extract coordinates
        xyz = np.array([[p['x'], p['y'], p['z']] for p in frame_data])
        velocities = np.array([p['v'] for p in frame_data])
        snrs = np.array([p['snr'] for p in frame_data])
        
        # Check consistency
        assert len(xyz) == len(velocities), f"Frame {frame_id}: Point count mismatch"
        assert len(xyz) == len(snrs), f"Frame {frame_id}: SNR count mismatch"
        
        # Verify no duplicates
        unique_points = len(np.unique(xyz, axis=0))
        if unique_points < len(xyz):
            print(f"    Warning: {len(xyz) - unique_points} duplicate points in frame")
    
    print("\n✓ Multi-frame consistency validated!")
    return data_points


def test_rgb_channel_packing_accuracy():
    """Test RGB channel packing with various data ranges."""
    print("\n=== TEST 4: RGB Channel Packing Accuracy ===")
    
    # Test cases with various value ranges
    test_cases = [
        {"name": "Small values", "velocity": np.array([0.001, 0.002, 0.003]), "snr": np.array([1, 2, 3])},
        {"name": "Large values", "velocity": np.array([40.5, 35.2, 28.1]), "snr": np.array([500, 600, 700])},
        {"name": "Negative velocity", "velocity": np.array([-5.0, -2.5, 0.0]), "snr": np.array([100, 150, 200])},
        {"name": "Mixed values", "velocity": np.array([-10.5, 0.0, 25.3]), "snr": np.array([50, 200, 400])},
    ]
    
    for test_case in test_cases:
        name = test_case["name"]
        velocity = test_case["velocity"].astype(np.float64)
        snr = test_case["snr"].astype(np.float64)
        num_points = len(velocity)
        
        rgb = pack_velocity_snr_as_rgb(velocity, snr, num_points)
        
        print(f"\n  Test: {name}")
        print(f"    Input velocity: {velocity}")
        print(f"    Input SNR: {snr}")
        print(f"    Output RGB R (velocity): {rgb[:, 0]}")
        print(f"    Output RGB B (SNR): {rgb[:, 2]}")
        
        # Verify channels are packed correctly
        np.testing.assert_array_almost_equal(rgb[:, 0], velocity, decimal=5, err_msg=f"{name}: R channel mismatch")
        np.testing.assert_array_almost_equal(rgb[:, 2], snr, decimal=5, err_msg=f"{name}: B channel mismatch")
        
        # Verify G channel is zero
        np.testing.assert_array_equal(rgb[:, 1], np.zeros(num_points), err_msg=f"{name}: G channel should be zero")
    
    print("\n✓ RGB packing accuracy validated!")
    return True


def test_numerical_stability():
    """Test numerical stability with edge cases."""
    print("\n=== TEST 5: Numerical Stability ===")
    
    # Edge case: Zero velocity and SNR
    rgb_zero = pack_velocity_snr_as_rgb(np.array([0.0]), np.array([0.0]), 1)
    print(f"\nZero values: RGB={rgb_zero[0]}")
    assert np.all(rgb_zero == 0), "Zero values not handled correctly"
    
    # Edge case: Very small values
    rgb_small = pack_velocity_snr_as_rgb(np.array([1e-6]), np.array([1e-3]), 1)
    print(f"Small values: RGB={rgb_small[0]}")
    assert np.all(np.isfinite(rgb_small)), "Small values produced non-finite results"
    
    # Edge case: Very large values
    rgb_large = pack_velocity_snr_as_rgb(np.array([1e3]), np.array([1e4]), 1)
    print(f"Large values: RGB={rgb_large[0]}")
    assert np.all(np.isfinite(rgb_large)), "Large values produced non-finite results"
    
    # Edge case: Empty input
    rgb_empty = pack_velocity_snr_as_rgb(np.array([]), np.array([]), 0)
    print(f"Empty input: shape={rgb_empty.shape}")
    assert rgb_empty.shape == (0, 3), "Empty input not handled correctly"
    
    # Edge case: Single point
    rgb_single = pack_velocity_snr_as_rgb(np.array([1.5]), np.array([250.0]), 1)
    print(f"Single point: RGB={rgb_single[0]}")
    assert rgb_single.shape == (1, 3), "Single point shape incorrect"
    
    print("\n✓ Numerical stability validated!")
    return True


def test_data_type_consistency():
    """Test data type consistency throughout pipeline."""
    print("\n=== TEST 6: Data Type Consistency ===")
    
    data_points = load_test_data_from_csv()
    
    if data_points is None or len(data_points) == 0:
        print("⊘ Skipped: No test data available")
        return None
    
    # Extract different data types
    xyz = np.array([[p['x'], p['y'], p['z']] for p in data_points], dtype=np.float64)
    velocity = np.array([p['v'] for p in data_points], dtype=np.float64)
    snr = np.array([p['snr'] for p in data_points], dtype=np.float64)
    
    print(f"\nData type verification:")
    print(f"  XYZ dtype: {xyz.dtype} (expected float64)")
    print(f"  Velocity dtype: {velocity.dtype} (expected float64)")
    print(f"  SNR dtype: {snr.dtype} (expected float64)")
    
    # Pack into RGB
    rgb = pack_velocity_snr_as_rgb(velocity, snr, len(data_points))
    print(f"  RGB dtype: {rgb.dtype} (expected float64)")
    
    # Verify dtypes
    assert xyz.dtype == np.float64, "XYZ should be float64"
    assert velocity.dtype == np.float64, "Velocity should be float64"
    assert rgb.dtype == np.float64, "RGB should be float64"
    assert rgb.shape == (len(data_points), 3), "RGB shape mismatch"
    
    print("\n✓ Data type consistency validated!")
    return data_points


def test_performance_metrics():
    """Test performance metrics for processing."""
    print("\n=== TEST 7: Performance Metrics ===")
    
    import time
    
    data_points = load_test_data_from_csv()
    
    if data_points is None or len(data_points) == 0:
        print("⊘ Skipped: No test data available")
        return None
    
    num_points = len(data_points)
    
    # Test 1: CSV loading time
    start = time.time()
    load_test_data_from_csv()
    csv_time = (time.time() - start) * 1000
    
    # Test 2: RGB packing time
    velocity = np.array([p['v'] for p in data_points], dtype=np.float64)
    snr = np.array([p['snr'] for p in data_points], dtype=np.float64)
    
    start = time.time()
    for _ in range(100):
        rgb = pack_velocity_snr_as_rgb(velocity, snr, num_points)
    rgb_time = (time.time() - start) * 1000 / 100
    
    # Test 3: Array creation time
    start = time.time()
    for _ in range(100):
        xyz = np.array([[p['x'], p['y'], p['z']] for p in data_points], dtype=np.float64)
    array_time = (time.time() - start) * 1000 / 100
    
    print(f"\nPerformance metrics ({num_points} points):")
    print(f"  CSV loading: {csv_time:.2f} ms")
    print(f"  RGB packing (avg): {rgb_time:.3f} ms")
    print(f"  Array creation (avg): {array_time:.3f} ms")
    print(f"  Total per-frame: {csv_time + rgb_time + array_time:.2f} ms")
    
    # Performance thresholds (adjust as needed)
    assert rgb_time < 10, f"RGB packing too slow: {rgb_time}ms"
    assert array_time < 10, f"Array creation too slow: {array_time}ms"
    
    print("\n✓ Performance metrics validated!")
    return data_points


def test_rgb_packing():
    """Test RGB packing of velocity and SNR data."""
    print("\n=== TEST 8: RGB Packing with Real Data ===")
    
    data_points = load_test_data_from_csv()
    
    if data_points is None or len(data_points) == 0:
        print("⊘ Skipped: No test data available")
        return None
    
    # Extract velocity and SNR from first 5 points
    num_points = min(5, len(data_points))
    velocity = np.array([p['v'] for p in data_points[:num_points]], dtype=np.float64)
    snr = np.array([p['snr'] for p in data_points[:num_points]], dtype=np.float64)
    
    rgb = pack_velocity_snr_as_rgb(velocity, snr, num_points)
    
    print(f"RGB array shape: {rgb.shape}")
    print(f"RGB array dtype: {rgb.dtype}")
    
    print("\nRGB Values (first 3 points):")
    for i in range(min(3, num_points)):
        print(f"  Point {i}: R={rgb[i, 0]:8.3f} (velocity), G={rgb[i, 1]:8.3f} (unused), B={rgb[i, 2]:8.3f} (SNR)")
    
    # Verify RGB packing
    assert rgb.shape == (num_points, 3), "RGB shape mismatch"
    assert rgb.dtype == np.float64, "RGB dtype should be float64"
    assert abs(rgb[0, 0] - velocity[0]) < 0.001, "Velocity not packed in R channel"
    assert abs(rgb[0, 2] - snr[0]) < 0.001, "SNR not packed in B channel"
    
    print("\n✓ RGB packing verified!")
    return data_points


def test_pointcloud_creation():
    """Test full pointcloud creation with XYZ and RGB data."""
    print("\n=== TEST 9: PointCloud Creation ===")
    
    if not OPEN3D_AVAILABLE:
        print("⊘ Skipped: open3d not available")
        return None
    
    data_points = load_test_data_from_csv()
    
    if data_points is None or len(data_points) == 0:
        print("⊘ Skipped: No test data available")
        return None
    
    # Create XYZ data from first 10 points
    num_points = min(10, len(data_points))
    xyz = np.array([[p['x'], p['y'], p['z']] for p in data_points[:num_points]], dtype=np.float64)
    velocity = np.array([p['v'] for p in data_points[:num_points]], dtype=np.float64)
    snr = np.array([p['snr'] for p in data_points[:num_points]], dtype=np.float64)
    
    # Create pointcloud
    pcd = xyz_to_pointcloud(xyz, velocity=velocity, snr=snr)
    
    print(f"PointCloud created with {len(pcd.points)} points")
    print(f"Has colors: {pcd.has_colors()}")
    
    if pcd.has_colors():
        print("\nPoint data (XYZ + RGB) - first 3 points:")
        for i in range(min(3, len(pcd.points))):
            print(f"  Point {i}: XYZ=[{pcd.points[i][0]:8.3f}, {pcd.points[i][1]:8.3f}, {pcd.points[i][2]:8.3f}], "
                  f"RGB=[{pcd.colors[i][0]:8.3f}, {pcd.colors[i][1]:8.3f}, {pcd.colors[i][2]:8.3f}]")
    
    # Verify pointcloud
    assert len(pcd.points) == num_points, "Incorrect number of points"
    assert pcd.has_colors(), "PointCloud missing colors"
    assert len(pcd.colors) == num_points, "Incorrect number of colors"
    
    print("\n✓ PointCloud creation verified!")
    return pcd


def test_end_to_end_pipeline():
    """Test complete pipeline: CSV → XYZ → RGB → PointCloud."""
    print("\n=== TEST 10: End-to-End Pipeline (CSV → PointCloud) ===")
    
    if not OPEN3D_AVAILABLE:
        print("⊘ Skipped: open3d not available")
        return None
    
    data_points = load_test_data_from_csv()
    
    if data_points is None or len(data_points) == 0:
        print("⊘ Skipped: No test data available")
        return None
    
    # Extract all data
    xyz = np.array([[p['x'], p['y'], p['z']] for p in data_points], dtype=np.float64)
    velocity = np.array([p['v'] for p in data_points], dtype=np.float64)
    snr = np.array([p['snr'] for p in data_points], dtype=np.float64)
    
    # Create pointcloud
    pcd = xyz_to_pointcloud(xyz, velocity=velocity, snr=snr)
    
    print(f"Pipeline completed successfully!")
    print(f"  Total points: {len(pcd.points)}")
    print(f"  PointCloud has colors: {pcd.has_colors()}")
    print(f"  Bounds: min={[f'{v:.2f}' for v in pcd.get_min_bound()]}, max={[f'{v:.2f}' for v in pcd.get_max_bound()]}")
    
    # Verify pipeline
    assert len(pcd.points) == len(data_points), "Point count mismatch"
    assert pcd.has_colors(), "Missing colors"
    assert len(pcd.colors) == len(data_points), "Color count mismatch"
    
    print("\n✓ End-to-end pipeline verified!")
    return pcd


def run_all_tests():
    """Run all tests."""
    print("=" * 60)
    print("RIGOROUS TLV UNPACKING TEST SUITE (No Open3D Required)")
    print("=" * 60)
    
    results = {}
    
    # Pure data validation tests (no open3d needed)
    results['test_xyz_coordinate_validation'] = test_xyz_coordinate_validation()
    results['test_velocity_snr_ranges'] = test_velocity_snr_ranges()
    results['test_multi_frame_consistency'] = test_multi_frame_consistency()
    results['test_rgb_channel_packing_accuracy'] = test_rgb_channel_packing_accuracy()
    results['test_numerical_stability'] = test_numerical_stability()
    results['test_data_type_consistency'] = test_data_type_consistency()
    results['test_performance_metrics'] = test_performance_metrics()
    results['test_rgb_packing'] = test_rgb_packing()
    
    # Open3D-dependent tests
    if OPEN3D_AVAILABLE:
        results['test_pointcloud_creation'] = test_pointcloud_creation()
        results['test_end_to_end_pipeline'] = test_end_to_end_pipeline()
    else:
        print("\n(Open3D tests skipped - package not installed)")
        results['test_pointcloud_creation'] = None
        results['test_end_to_end_pipeline'] = None
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    passed = 0
    skipped = 0
    failed = 0
    
    for test_name, result in results.items():
        if result is None:
            status = "⊘ SKIPPED"
            skipped += 1
        elif result is False:
            status = "✗ FAILED"
            failed += 1
        else:
            status = "✓ PASSED"
            passed += 1
        print(f"{status:12} {test_name}")
    
    print("=" * 60)
    total_tests = len(results)
    print(f"✓ Passed:  {passed}/{total_tests}")
    print(f"⊘ Skipped: {skipped}/{total_tests}")
    print(f"✗ Failed:  {failed}/{total_tests}")
    print("=" * 60)
    
    return failed == 0


# TI mmWave Standard Magic Word (8 bytes)
TI_MAGIC = b'\x02\x01\x04\x03\x06\x05\x08\x07'


class TestTransmissionResilience(unittest.TestCase):
    """Test UART transmission resilience and error recovery."""
    
    def create_ti_frame(self, frame_num, x, y, z):
        """Creates a mock TI Header + 1 TLV for XYZ data."""
        # Header: Magic(8), Ver(4), TotalLen(4), Plat(4), Frame#(4), Time(4), NumTLV(4), SubFrame(4)
        # Total Header = 36 bytes (Simplified for this test, usually 40-52 depending on SDK)
        total_len = 36 + 20  # Header + 1 TLV (8 header + 12 data)
        header = TI_MAGIC + struct.pack('<IIIIIII', 0x0305, total_len, 0x6843, frame_num, 1000, 1, 0)
        
        # TLV: Type(4) [1=Obj List], Length(4), Data(12 for 1 point)
        tlv_header = struct.pack('<II', 1, 12)
        tlv_data = struct.pack('<fff', x, y, z)
        
        return header + tlv_header + tlv_data

    @unittest.expectedFailure
    def test_uart_desync_recovery(self):
        """Tests if the parser can recover after a mid-frame data drop.

        HANDOFF NOTE — expected failure, and it points at a real coverage gap.

        This test never calls the shipped parser. It defines a mock parser
        loop inline (below) and asserts against that. The mock omits the
        total-packet-length check the real recovery logic needs -- see its own
        comment, "In your real code, this is where you'd check 'Total Packet
        Length'". Without that check the loop matches frame 1's intact magic
        word, reads 44 bytes forward into the *middle of frame 2's header*,
        and unpacks header bytes as floats. struct.unpack succeeds on the
        garbage, so the except branch that would resync never runs and the
        assertion gets denormals instead of (5.0, 5.0, 5.0).

        So the test is self-contradictory: it asserts desync recovery against
        a parser built without it. Fixing the arithmetic would not make it
        meaningful, because it still would not exercise production code.

        The gap this leaves: whether parser_mmw_demo.py actually recovers from
        a mid-frame UART drop is UNTESTED. That is worth real coverage --
        brownouts on the Pi's USB bus are a plausible field failure. Rewrite
        this to feed a glitched byte stream through the real parser and assert
        it resyncs on the next magic word, then drop this marker.
        """
        # 1. Create two valid frames
        frame_1 = self.create_ti_frame(1, 1.0, 1.0, 1.0)
        frame_2 = self.create_ti_frame(2, 5.0, 5.0, 5.0)
        
        # 2. Simulate a 'Brownout' or 'Glitch': 
        # Cut Frame 1 in half and inject 5 bytes of random noise.
        glitched_stream = frame_1[:20] + b'\xFF\xAA\xBB\xCC\xDD' + frame_2
        
        # --- LOGIC TO TEST ---
        found_points = []
        pointer = 0
        
        # Simulated Parser Loop
        while pointer < len(glitched_stream):
            # Scan for Magic Word
            if glitched_stream[pointer:pointer+8] == TI_MAGIC:
                try:
                    # Attempt to parse Header and TLV
                    # In your real code, this is where you'd check 'Total Packet Length'
                    payload_start = pointer + 36 + 8
                    x, y, z = struct.unpack('<fff', glitched_stream[payload_start:payload_start+12])
                    found_points.append((x, y, z))
                    pointer += (36 + 20)  # Move to end of frame
                except Exception:
                    # If parsing fails (like in the glitched Frame 1), move 1 byte and resume scan
                    pointer += 1
            else:
                pointer += 1

        # --- ASSERTIONS ---
        # We expect Frame 1 to be ignored (too short/corrupt)
        # We expect Frame 2 to be recovered perfectly
        self.assertEqual(len(found_points), 1, "Should have recovered exactly one valid frame.")
        self.assertEqual(found_points[0], (5.0, 5.0, 5.0), "Recovered data must match Frame 2.")
        print("✓ PASSED: Parser successfully resynced after simulated UART glitch.")


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)
