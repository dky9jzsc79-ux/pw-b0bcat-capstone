import numpy as np
import open3d as o3d

"""
Creates realistic test data for the spatial intelligence pipeline.
Uses centimeter-scale spacing to match production parameters per PLAN.md:
- 4cm voxel resolution
- DBSCAN eps: Min 4cm
- DBSCAN min_points: Min 3 pts
- RANSAC distance_threshold: Min 4cm, Max 10cm
- Target: 500 total points (484 ground + 15 rock + 1 noise)
"""

# Ground plane with 4cm spacing (production voxel size)
# 22x22 grid = 484 points, + 15 rock + 1 noise = 500 total
voxel_size = 0.04  # 4cm
num_points_per_side = 22  # 22x22 = 484 ground points
grid_size = (num_points_per_side - 1) * voxel_size  # 0.84m x 0.84m

xx, yy = np.meshgrid(
    np.linspace(0, grid_size, num_points_per_side),
    np.linspace(0, grid_size, num_points_per_side)
)

# Flat ground at z=0 (most points)
zz = np.zeros_like(xx)

# Add a small crater (8cm deep, ~20cm wide centered at middle of grid)
# Only half of the crater is captured (simulating radar shadow)
crater_center = np.array([grid_size/2, grid_size/2])
crater_radius = 0.10  # 10cm radius
crater_depth = 0.08   # 8cm deep

# Track which points to keep (remove left half of crater to simulate radar shadow)
points_to_keep = []

for i in range(xx.shape[0]):
    for j in range(xx.shape[1]):
        point = np.array([xx[i, j], yy[i, j]])
        dist_to_crater = np.linalg.norm(point - crater_center)
        
        # Check if point is in crater
        if dist_to_crater < crater_radius:
            # Only keep points on right side of crater (x >= center_x)
            if xx[i, j] >= crater_center[0]:
                # Smooth crater profile (parabolic)
                depth_factor = 1 - (dist_to_crater / crater_radius) ** 2
                zz[i, j] = -crater_depth * depth_factor
                points_to_keep.append([xx[i, j], yy[i, j], zz[i, j]])
            # else: left side of crater - skip this point (creates hole)
        else:
            # Not in crater - keep the point
            points_to_keep.append([xx[i, j], yy[i, j], zz[i, j]])

plane_points = np.array(points_to_keep)

# Rock cluster (15 points minimum, 10-15cm tall, clustered within 4cm eps radius)
# Positioned at 75% along x-axis, 25% along y-axis
rock_base_x = grid_size * 0.75
rock_base_y = grid_size * 0.25
rock_height_base = 0.10  # 10cm tall

# Generate 15 rock points clustered tightly (within 3-4cm of each other)
np.random.seed(42)  # Reproducible
num_rock_points = 15
rock_points = []

for i in range(num_rock_points):
    # Random offset within 3.5cm radius (within DBSCAN eps min=4cm)
    angle = np.random.uniform(0, 2 * np.pi)
    radius = np.random.uniform(0, 0.035)  # Up to 3.5cm from center
    
    x = rock_base_x + radius * np.cos(angle)
    y = rock_base_y + radius * np.sin(angle)
    z = rock_height_base + np.random.uniform(0, 0.05)  # 10-15cm height variation
    
    rock_points.append([x, y, z])

rock_points = np.array(rock_points)

# Single isolated noise point (will be filtered as noise by DBSCAN)
noise_points = np.array([
    [0.1, 0.1, 0.02],  # Small pebble (isolated)
])

# Combine all points
all_points = np.vstack((plane_points, rock_points, noise_points))

# Create and save the PointCloud
pcd = o3d.geometry.PointCloud()
pcd.points = o3d.utility.Vector3dVector(all_points)

o3d.io.write_point_cloud("golden_test_data.pcd", pcd)

print("Created golden_test_data.pcd with production-scale features:")
print(f"  Ground plane: {len(plane_points)} points ({grid_size:.2f}m x {grid_size:.2f}m at 4cm resolution)")
print(f"  Rock cluster: {len(rock_points)} points (10-15cm tall, clustered < 4cm)")
print(f"  Noise points: {len(noise_points)} points (isolated)")
print(f"  Crater: 8cm deep, 20cm diameter at center (HALF CAPTURED - simulates radar shadow)")
print(f"  Total points: {len(all_points)}")
print(f"\nExpected with production parameters (eps≥0.04m, min_points≥3):")
print(f"  - 1 cluster detected (rock)")
print(f"  - ~1 noise point (isolated pebble)")
print(f"  - Depth map shows full crater (measured half + inferred half)")
print(f"  - ~8 crater points captured, ~8 unmeasured (NaN holes)")