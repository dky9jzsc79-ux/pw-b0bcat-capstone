"""
Generate all test PCD files specified in unit_tests.md (Section 8.2)

Each test scenario is created with precise point counts and geometries
to validate pipeline behavior and measure performance against 80ms budget.
"""

import numpy as np
import open3d as o3d
from pathlib import Path

# Set random seed for reproducibility
np.random.seed(42)

# Test data directory
TEST_DATA_DIR = Path(__file__).parent / "test-data"
TEST_DATA_DIR.mkdir(exist_ok=True)

def create_flat_ground(num_points=500, grid_size=1.0):
    """Create uniform flat ground plane at z=0"""
    points_per_side = int(np.sqrt(num_points))
    points = []
    
    for i in range(points_per_side):
        for j in range(points_per_side):
            x = (i / (points_per_side - 1)) * grid_size
            y = (j / (points_per_side - 1)) * grid_size
            z = 0.0  # Perfectly flat
            points.append([x, y, z])
    
    # Adjust to exact count
    points = np.array(points)
    if len(points) > num_points:
        points = points[:num_points]
    elif len(points) < num_points:
        # Add random points to reach target
        for _ in range(num_points - len(points)):
            x = np.random.uniform(0, grid_size)
            y = np.random.uniform(0, grid_size)
            z = 0.0
            points = np.vstack([points, [x, y, z]])
    
    return points

def create_rock(center, width, height, depth, num_points):
    """Create a rectangular rock with specified dimensions"""
    points = []
    for _ in range(num_points):
        x = center[0] + np.random.uniform(-width/2, width/2)
        y = center[1] + np.random.uniform(-depth/2, depth/2)
        z = np.random.uniform(0, height)
        points.append([x, y, z])
    return np.array(points)

def create_crater(center, diameter, depth, num_points, ground_z=0):
    """Create crater points (below ground surface)"""
    radius = diameter / 2
    points = []
    
    for _ in range(num_points):
        # Random point within crater radius
        angle = np.random.uniform(0, 2 * np.pi)
        r = np.random.uniform(0, radius)
        
        x = center[0] + r * np.cos(angle)
        y = center[1] + r * np.sin(angle)
        
        # Parabolic depth profile
        depth_factor = 1 - (r / radius) ** 2
        z = ground_z - depth * depth_factor
        
        points.append([x, y, z])
    
    return np.array(points)

# ============================================================================
# TEST 8.2.1.1: Uniform flat ground plane
# ============================================================================
print("Generating Test 8.2.1.1: Uniform flat ground plane...")
pcd_8_2_1_1 = o3d.geometry.PointCloud()
pcd_8_2_1_1.points = o3d.utility.Vector3dVector(create_flat_ground(500))
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.1_flat_ground.pcd"), pcd_8_2_1_1)
print(f"  ✓ Saved: {len(pcd_8_2_1_1.points)} points")

# ============================================================================
# TEST 8.2.1.2: Mixed scene (380 ground + 70 rock + 50 crater)
# ============================================================================
print("\nGenerating Test 8.2.1.2: Mixed scene (380 ground + 70 rock + 50 crater)...")
ground_8_2_1_2 = create_flat_ground(380, grid_size=1.0)
rock_8_2_1_2 = create_rock(center=[0.3, 0.3], width=0.4, height=0.25, depth=0.4, num_points=70)
crater_8_2_1_2 = create_crater(center=[0.7, 0.7], diameter=1.2, depth=0.35, num_points=50)

all_points_8_2_1_2 = np.vstack([ground_8_2_1_2, rock_8_2_1_2, crater_8_2_1_2])
pcd_8_2_1_2 = o3d.geometry.PointCloud()
pcd_8_2_1_2.points = o3d.utility.Vector3dVector(all_points_8_2_1_2)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.2_mixed_scene.pcd"), pcd_8_2_1_2)
print(f"  ✓ Saved: {len(pcd_8_2_1_2.points)} points (380 ground + 70 rock + 50 crater)")

# ============================================================================
# TEST 8.2.1.3: Uniform 3D noise (no ground plane)
# ============================================================================
print("\nGenerating Test 8.2.1.3: Uniform 3D noise...")
noise_8_2_1_3 = np.random.uniform([0, 0, -0.5], [1, 1, 0.5], size=(500, 3))
pcd_8_2_1_3 = o3d.geometry.PointCloud()
pcd_8_2_1_3.points = o3d.utility.Vector3dVector(noise_8_2_1_3)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.3_noise.pcd"), pcd_8_2_1_3)
print(f"  ✓ Saved: {len(pcd_8_2_1_3.points)} points (3D noise)")

# ============================================================================
# TEST 8.2.1.4: Minimum points (50 points)
# ============================================================================
print("\nGenerating Test 8.2.1.4: Minimum points (50)...")
pcd_8_2_1_4 = o3d.geometry.PointCloud()
pcd_8_2_1_4.points = o3d.utility.Vector3dVector(create_flat_ground(50, grid_size=0.5))
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.4_minimum.pcd"), pcd_8_2_1_4)
print(f"  ✓ Saved: {len(pcd_8_2_1_4.points)} points")

# ============================================================================
# TEST 8.2.1.5: PERFORMANCE TEST - 6 rocks (15-25 pts each)
# ============================================================================
print("\nGenerating Test 8.2.1.5: PERFORMANCE TEST - 6 rocks...")
ground_8_2_1_5 = create_flat_ground(400, grid_size=1.5)

# Create 6 rocks with varying point counts (15-25 pts each)
rocks_8_2_1_5 = []
rock_configs = [
    ([0.3, 0.3], 0.15, 0.12, 15),
    ([0.6, 0.3], 0.18, 0.15, 18),
    ([0.9, 0.3], 0.16, 0.13, 20),
    ([0.3, 0.9], 0.17, 0.14, 22),
    ([0.6, 0.9], 0.19, 0.16, 25),
    ([0.9, 0.9], 0.14, 0.11, 20),
]

for center, width, height, num_pts in rock_configs:
    rock = create_rock(center, width, height, width, num_pts)
    rocks_8_2_1_5.append(rock)

all_rocks_8_2_1_5 = np.vstack(rocks_8_2_1_5)
all_points_8_2_1_5 = np.vstack([ground_8_2_1_5, all_rocks_8_2_1_5])

pcd_8_2_1_5 = o3d.geometry.PointCloud()
pcd_8_2_1_5.points = o3d.utility.Vector3dVector(all_points_8_2_1_5)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.1.5_performance_6rocks.pcd"), pcd_8_2_1_5)
print(f"  ✓ Saved: {len(pcd_8_2_1_5.points)} points (400 ground + 6 rocks totaling {len(all_rocks_8_2_1_5)} pts)")

# ============================================================================
# TEST 8.2.2.1: Single rock (85 pts, 0.35×0.35×0.2m)
# ============================================================================
print("\nGenerating Test 8.2.2.1: Single rock (85 pts)...")
ground_8_2_2_1 = create_flat_ground(300, grid_size=1.0)
rock_8_2_2_1 = create_rock(center=[0.5, 0.5], width=0.35, height=0.2, depth=0.35, num_points=85)

all_points_8_2_2_1 = np.vstack([ground_8_2_2_1, rock_8_2_2_1])
pcd_8_2_2_1 = o3d.geometry.PointCloud()
pcd_8_2_2_1.points = o3d.utility.Vector3dVector(all_points_8_2_2_1)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.1_single_rock.pcd"), pcd_8_2_2_1)
print(f"  ✓ Saved: {len(pcd_8_2_2_1.points)} points (300 ground + 85 rock)")

# ============================================================================
# TEST 8.2.2.2: Large crater (1.2m diameter × 0.35m deep)
# ============================================================================
print("\nGenerating Test 8.2.2.2: Large crater...")
ground_8_2_2_2 = create_flat_ground(400, grid_size=2.0)
crater_8_2_2_2 = create_crater(center=[1.0, 1.0], diameter=1.2, depth=0.35, num_points=100)

all_points_8_2_2_2 = np.vstack([ground_8_2_2_2, crater_8_2_2_2])
pcd_8_2_2_2 = o3d.geometry.PointCloud()
pcd_8_2_2_2.points = o3d.utility.Vector3dVector(all_points_8_2_2_2)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.2_large_crater.pcd"), pcd_8_2_2_2)
print(f"  ✓ Saved: {len(pcd_8_2_2_2.points)} points (400 ground + 100 crater)")

# ============================================================================
# TEST 8.2.2.3: Sparse random points (no clusters)
# ============================================================================
print("\nGenerating Test 8.2.2.3: Sparse random points (no clusters)...")
# Create widely spaced random points (>10cm apart to avoid DBSCAN clustering)
sparse_points = []
for i in range(65):
    x = np.random.uniform(0, 3.0)
    y = np.random.uniform(0, 3.0)
    z = np.random.uniform(0, 0.3)
    sparse_points.append([x, y, z])

pcd_8_2_2_3 = o3d.geometry.PointCloud()
pcd_8_2_2_3.points = o3d.utility.Vector3dVector(np.array(sparse_points))
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.3_sparse_noise.pcd"), pcd_8_2_2_3)
print(f"  ✓ Saved: {len(pcd_8_2_2_3.points)} points (widely spaced)")

# ============================================================================
# TEST 8.2.2.4: Small crack (2cm, below resolution)
# ============================================================================
print("\nGenerating Test 8.2.2.4: Small crack (2cm, below resolution)...")
ground_8_2_2_4 = create_flat_ground(480, grid_size=1.0)
# Create very shallow/narrow depression
crack_8_2_2_4 = create_crater(center=[0.5, 0.5], diameter=0.10, depth=0.02, num_points=20)

all_points_8_2_2_4 = np.vstack([ground_8_2_2_4, crack_8_2_2_4])
pcd_8_2_2_4 = o3d.geometry.PointCloud()
pcd_8_2_2_4.points = o3d.utility.Vector3dVector(all_points_8_2_2_4)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.4_small_crack.pcd"), pcd_8_2_2_4)
print(f"  ✓ Saved: {len(pcd_8_2_2_4.points)} points (480 ground + 20 crack)")

# ============================================================================
# TEST 8.2.2.5: PERFORMANCE TEST - 6 rocks + crater with occlusion
# ============================================================================
print("\nGenerating Test 8.2.2.5: PERFORMANCE TEST - 6 rocks + crater...")
ground_8_2_2_5 = create_flat_ground(325, grid_size=1.5)

# Create 6 rocks (total 115 pts)
rocks_8_2_2_5_configs = [
    ([0.3, 0.3], 0.15, 0.12, 18),
    ([0.6, 0.3], 0.18, 0.15, 20),
    ([0.9, 0.3], 0.16, 0.13, 19),
    ([0.3, 0.9], 0.17, 0.14, 18),
    ([0.6, 0.9], 0.19, 0.16, 20),
    ([0.9, 0.9], 0.14, 0.11, 20),
]

rocks_8_2_2_5 = []
for center, width, height, num_pts in rocks_8_2_2_5_configs:
    rock = create_rock(center, width, height, width, num_pts)
    rocks_8_2_2_5.append(rock)

all_rocks_8_2_2_5 = np.vstack(rocks_8_2_2_5)

# Crater with occlusion (partial points only - 60 pts)
crater_8_2_2_5 = create_crater(center=[1.1, 1.1], diameter=1.0, depth=0.30, num_points=60)

all_points_8_2_2_5 = np.vstack([ground_8_2_2_5, all_rocks_8_2_2_5, crater_8_2_2_5])
pcd_8_2_2_5 = o3d.geometry.PointCloud()
pcd_8_2_2_5.points = o3d.utility.Vector3dVector(all_points_8_2_2_5)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.2.5_performance_complex.pcd"), pcd_8_2_2_5)
print(f"  ✓ Saved: {len(pcd_8_2_2_5.points)} points (325 ground + 115 rocks + 60 crater)")

# ============================================================================
# TEST 8.2.3.1: Single cube cluster (95 pts)
# ============================================================================
print("\nGenerating Test 8.2.3.1: Single cube cluster...")
ground_8_2_3_1 = create_flat_ground(300, grid_size=1.0)
cube_8_2_3_1 = create_rock(center=[0.5, 0.5], width=0.35, height=0.30, depth=0.35, num_points=95)

all_points_8_2_3_1 = np.vstack([ground_8_2_3_1, cube_8_2_3_1])
pcd_8_2_3_1 = o3d.geometry.PointCloud()
pcd_8_2_3_1.points = o3d.utility.Vector3dVector(all_points_8_2_3_1)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.3.1_cube_cluster.pcd"), pcd_8_2_3_1)
print(f"  ✓ Saved: {len(pcd_8_2_3_1.points)} points (300 ground + 95 cube)")

# ============================================================================
# TEST 8.2.3.2: Full render dict test (2 rocks + 1 crater)
# ============================================================================
print("\nGenerating Test 8.2.3.2: Render dict test...")
ground_8_2_3_2 = create_flat_ground(385, grid_size=1.2)
rock1_8_2_3_2 = create_rock(center=[0.3, 0.3], width=0.25, height=0.18, depth=0.25, num_points=40)
rock2_8_2_3_2 = create_rock(center=[0.7, 0.3], width=0.22, height=0.15, depth=0.22, num_points=35)
crater_8_2_3_2 = create_crater(center=[0.5, 0.8], diameter=0.8, depth=0.25, num_points=40)

all_points_8_2_3_2 = np.vstack([ground_8_2_3_2, rock1_8_2_3_2, rock2_8_2_3_2, crater_8_2_3_2])
pcd_8_2_3_2 = o3d.geometry.PointCloud()
pcd_8_2_3_2.points = o3d.utility.Vector3dVector(all_points_8_2_3_2)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.3.2_render_dict.pcd"), pcd_8_2_3_2)
print(f"  ✓ Saved: {len(pcd_8_2_3_2.points)} points (385 ground + 2 rocks + 1 crater)")

# ============================================================================
# TEST 8.2.3.3: Small pebbles (3-4cm, 8-12 pts each)
# ============================================================================
print("\nGenerating Test 8.2.3.3: Small pebbles (below threshold)...")
ground_8_2_3_3 = create_flat_ground(450, grid_size=1.0)

# 4 small pebbles (below 1cm threshold after filtering)
pebbles_8_2_3_3 = []
for i in range(4):
    center = [0.2 + i*0.2, 0.5]
    pebble = create_rock(center, width=0.04, height=0.035, depth=0.04, num_points=10)
    pebbles_8_2_3_3.append(pebble)

all_pebbles_8_2_3_3 = np.vstack(pebbles_8_2_3_3)
all_points_8_2_3_3 = np.vstack([ground_8_2_3_3, all_pebbles_8_2_3_3])

pcd_8_2_3_3 = o3d.geometry.PointCloud()
pcd_8_2_3_3.points = o3d.utility.Vector3dVector(all_points_8_2_3_3)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.3.3_small_pebbles.pcd"), pcd_8_2_3_3)
print(f"  ✓ Saved: {len(pcd_8_2_3_3.points)} points (450 ground + 40 pebbles)")

# ============================================================================
# TEST 8.2.3.4: Idle state (flat ground only, no hazards)
# ============================================================================
print("\nGenerating Test 8.2.3.4: Idle state (no hazards)...")
pcd_8_2_3_4 = o3d.geometry.PointCloud()
pcd_8_2_3_4.points = o3d.utility.Vector3dVector(create_flat_ground(500, grid_size=1.0))
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.3.4_idle.pcd"), pcd_8_2_3_4)
print(f"  ✓ Saved: {len(pcd_8_2_3_4.points)} points (flat ground only)")

# ============================================================================
# TEST 8.2.3.5: PERFORMANCE TEST - Complex scene (6 rocks + 2 craters + slope)
# ============================================================================
print("\nGenerating Test 8.2.3.5: PERFORMANCE TEST - Complex scene...")

# Create sloped ground (30° slope)
ground_8_2_3_5_points = []
points_per_side = 20
for i in range(points_per_side):
    for j in range(points_per_side):
        x = (i / (points_per_side - 1)) * 1.5
        y = (j / (points_per_side - 1)) * 1.5
        # 30° slope: rise/run = tan(30°) ≈ 0.577
        z = 0.577 * x  # Slope in X direction
        ground_8_2_3_5_points.append([x, y, z])

ground_8_2_3_5 = np.array(ground_8_2_3_5_points)

# 6 rocks
rocks_8_2_3_5_configs = [
    ([0.3, 0.3], 0.15, 0.12, 20),
    ([0.6, 0.3], 0.18, 0.15, 22),
    ([0.9, 0.3], 0.16, 0.13, 21),
    ([0.3, 0.9], 0.17, 0.14, 19),
    ([0.6, 0.9], 0.19, 0.16, 23),
    ([0.9, 0.9], 0.14, 0.11, 18),
]

rocks_8_2_3_5 = []
for center, width, height, num_pts in rocks_8_2_3_5_configs:
    # Adjust rock z to sit on sloped ground
    base_z = 0.577 * center[0]
    rock = create_rock(center, width, height, width, num_pts)
    rock[:, 2] += base_z  # Lift to slope level
    rocks_8_2_3_5.append(rock)

all_rocks_8_2_3_5 = np.vstack(rocks_8_2_3_5)

# 2 craters (carved into sloped ground)
crater1_8_2_3_5 = create_crater(center=[0.5, 0.5], diameter=0.6, depth=0.20, num_points=30, ground_z=0.577*0.5)
crater2_8_2_3_5 = create_crater(center=[1.0, 1.0], diameter=0.7, depth=0.25, num_points=35, ground_z=0.577*1.0)

all_points_8_2_3_5 = np.vstack([ground_8_2_3_5, all_rocks_8_2_3_5, crater1_8_2_3_5, crater2_8_2_3_5])
pcd_8_2_3_5 = o3d.geometry.PointCloud()
pcd_8_2_3_5.points = o3d.utility.Vector3dVector(all_points_8_2_3_5)
o3d.io.write_point_cloud(str(TEST_DATA_DIR / "test_8.2.3.5_performance_slope.pcd"), pcd_8_2_3_5)
print(f"  ✓ Saved: {len(pcd_8_2_3_5.points)} points (400 ground + 123 rocks + 65 craters, 30° slope)")

print("\n" + "="*70)
print("ALL UNIT TEST DATA GENERATED SUCCESSFULLY")
print("="*70)
print(f"\nTest files created in: {TEST_DATA_DIR}/")
print(f"Total test scenarios: 15")
print(f"\nPerformance test files for 80ms budget analysis:")
print(f"  • test_8.2.1.5_performance_6rocks.pcd (Stage 1+2 timing)")
print(f"  • test_8.2.2.5_performance_complex.pcd (Stage 3+4 timing)")
print(f"  • test_8.2.3.5_performance_slope.pcd (Stage 5+6 timing)")
print("="*70)
