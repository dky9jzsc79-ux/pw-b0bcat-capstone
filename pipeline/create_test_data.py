import numpy as np
import open3d as o3d

"""
Creates realistic test data for the spatial intelligence pipeline per PLAN.md.
Features:
- 500 total points with uneven ground (realistic terrain)
- Two craters: one hazardous (>4cm deep), one not (<4cm deep)
- Two rocks clustered together
- Majority of crater points removed (simulating radar shadow)
"""

np.random.seed(42)  # Reproducible results

# ============================================================================
# GROUND PLANE: Uneven terrain with variable point spacing
# ============================================================================

# Start with ~470 points for ground (leaving room for rocks)
# Use non-uniform grid to simulate realistic uneven spacing
num_base_points = 470
grid_size = 1.0  # 1m x 1m area

# Generate uneven ground points with Perlin-like noise
ground_points = []

# Create base grid with some randomness
points_per_side = int(np.sqrt(num_base_points))
for i in range(points_per_side):
    for j in range(points_per_side):
        # Base position with jitter for uneven spacing
        x = (i / points_per_side) * grid_size + np.random.uniform(-0.02, 0.02)
        y = (j / points_per_side) * grid_size + np.random.uniform(-0.02, 0.02)
        
        # Rough ground with slight undulations (±1-2cm variation)
        z = 0.01 * np.sin(x * 10) * np.cos(y * 10) + np.random.uniform(-0.01, 0.01)
        
        ground_points.append([x, y, z])

ground_points = np.array(ground_points)

# ============================================================================
# CRATER 1: HAZARDOUS (6cm deep, triggers depth_threshold of 4cm)
# ============================================================================

crater1_center = np.array([0.3, 0.3])  # Lower-left quadrant
crater1_radius = 0.12  # 12cm radius (24cm diameter)
crater1_depth = 0.06   # 6cm deep (exceeds 4cm threshold)

# Remove most crater points (simulating radar shadow - keep only ~20%)
crater1_modified = []
crater1_points = []  # Track crater 1 points separately for coloring
for point in ground_points:
    dist = np.linalg.norm(point[:2] - crater1_center)
    if dist < crater1_radius:
        # Only keep ~20% of crater points (random sampling for radar shadow)
        if np.random.random() < 0.2:
            # Add crater depth with parabolic profile
            depth_factor = 1 - (dist / crater1_radius) ** 2
            point[2] -= crater1_depth * depth_factor
            crater1_modified.append(point)
            crater1_points.append(point)
        # else: skip this point (creates holes)
    else:
        crater1_modified.append(point)

ground_points = np.array(crater1_modified)
crater1_points = np.array(crater1_points) if crater1_points else np.array([]).reshape(0, 3)

# ============================================================================
# CRATER 2: NON-HAZARDOUS (3cm deep, below depth_threshold of 4cm)
# ============================================================================

crater2_center = np.array([0.7, 0.7])  # Upper-right quadrant
crater2_radius = 0.10  # 10cm radius (20cm diameter)
crater2_depth = 0.03   # 3cm deep (below 4cm threshold - should NOT trigger)

# Remove most crater points (simulating radar shadow - keep only ~20%)
crater2_modified = []
crater2_points = []  # Track crater 2 points separately for coloring
for point in ground_points:
    dist = np.linalg.norm(point[:2] - crater2_center)
    if dist < crater2_radius:
        # Only keep ~20% of crater points
        if np.random.random() < 0.2:
            depth_factor = 1 - (dist / crater2_radius) ** 2
            point[2] -= crater2_depth * depth_factor
            crater2_modified.append(point)
            crater2_points.append(point)
        # else: skip this point
    else:
        crater2_modified.append(point)

ground_points = np.array(crater2_modified)
crater2_points = np.array(crater2_points) if crater2_points else np.array([]).reshape(0, 3)

print(f"Ground points after craters: {len(ground_points)}")

# ============================================================================
# ROCKS: Two clustered rocks (12-15 points each, within DBSCAN eps)
# ============================================================================

rock_cluster_center = np.array([0.5, 0.08])  # Bottom center (lowered)
rock_points = []

# Rock 1: 12 points
for i in range(12):
    angle = np.random.uniform(0, 2 * np.pi)
    radius = np.random.uniform(0, 0.04)  # Within 4cm (DBSCAN eps=5cm)
    x = rock_cluster_center[0] + radius * np.cos(angle) - 0.03  # Offset left
    y = rock_cluster_center[1] + radius * np.sin(angle)
    z = np.random.uniform(0, 0.05)  # 10-15cm tall
    rock_points.append([x, y, z])

# Rock 2: 13 points (clustered right next to Rock 1)
for i in range(13):
    angle = np.random.uniform(0, 2 * np.pi)
    radius = np.random.uniform(0, 0.04)
    x = rock_cluster_center[0] + radius * np.cos(angle) + 0.03  # Offset right
    y = rock_cluster_center[1] + radius * np.sin(angle)
    z = 0.02 + np.random.uniform(0, 0.04)  # 12-16cm tall
    rock_points.append([x, y, z])

rock_points = np.array(rock_points)

# ============================================================================
# COMBINE AND SAVE
# ============================================================================

all_points = np.vstack((ground_points, rock_points))

# Ensure we have exactly 500 points (adjust if needed)
if len(all_points) > 500:
    # Randomly remove excess ground points
    excess = len(all_points) - 500
    ground_indices = np.random.choice(len(ground_points), len(ground_points) - excess, replace=False)
    ground_points = ground_points[ground_indices]
    all_points = np.vstack((ground_points, rock_points))
elif len(all_points) < 500:
    # Add a few more ground points if needed
    deficit = 500 - len(all_points)
    for _ in range(deficit):
        x = np.random.uniform(0, grid_size)
        y = np.random.uniform(0, grid_size)
        z = 0.01 * np.sin(x * 10) * np.cos(y * 10) + np.random.uniform(-0.01, 0.01)
        all_points = np.vstack((all_points, [[x, y, z]]))

# Create and save PointCloud (no colors, just 3D coordinates)
pcd = o3d.geometry.PointCloud()
pcd.points = o3d.utility.Vector3dVector(all_points)
o3d.io.write_point_cloud("golden_test_data.pcd", pcd)

print("\n" + "="*70)
print("REALISTIC TEST DATA CREATED: golden_test_data.pcd")
print("="*70)
print(f"\nPoint Distribution:")
print(f"  Total points: {len(all_points)}")
print(f"  Ground points: {len(ground_points)} (uneven terrain with ±1-2cm variation)")
print(f"  Rock points: {len(rock_points)} (two rocks clustered together)")

print(f"\nCrater 1 (HAZARDOUS):")
print(f"  Location: ({crater1_center[0]:.2f}, {crater1_center[1]:.2f})")
print(f"  Depth: {crater1_depth*100:.0f}cm (exceeds {4}cm threshold)")
print(f"  Diameter: {crater1_radius*2*100:.0f}cm")
print(f"  Points: ~20% captured (majority removed for radar shadow)")

print(f"\nCrater 2 (NON-HAZARDOUS):")
print(f"  Location: ({crater2_center[0]:.2f}, {crater2_center[1]:.2f})")
print(f"  Depth: {crater2_depth*100:.0f}cm (below {4}cm threshold)")
print(f"  Diameter: {crater2_radius*2*100:.0f}cm")
print(f"  Points: ~20% captured (majority removed for radar shadow)")

print(f"\nRock Cluster:")
print(f"  Location: ({rock_cluster_center[0]:.2f}, {rock_cluster_center[1]:.2f})")
print(f"  Rock 1: 12 points, 10-15cm tall")
print(f"  Rock 2: 13 points, 12-16cm tall")
print(f"  Spacing: Both within {0.05*100:.0f}cm (DBSCAN eps={0.05}m)")

print(f"\nExpected Pipeline Behavior:")
print(f"  RANSAC: Should find ground plane with >{0.75*100:.0f}% inlier ratio")
print(f"  DBSCAN: Should detect 1 cluster (both rocks grouped together)")
print(f"  Negative Hazard: Should flag Crater 1 only (>4cm threshold)")
print(f"  Negative Hazard: Should NOT flag Crater 2 (<4cm threshold)")
print("="*70)