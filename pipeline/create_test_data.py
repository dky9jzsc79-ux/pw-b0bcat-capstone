import numpy as np
import open3d as o3d

# A simple, predictable ground plane
xx, yy = np.meshgrid(np.arange(0, 10), np.arange(0, 10))
zz = np.zeros_like(xx)
plane_points = np.stack([xx.ravel(), yy.ravel(), zz.ravel()], axis=-1)

# A simple, predictable "rock" cluster
rock_points = np.array([
    [5, 5, 1],
    [5, 6, 1],
    [6, 5, 1],
    [5, 5, 2]
])

# Combine them
all_points = np.vstack((plane_points, rock_points))

# Create and save the PointCloud
pcd = o3d.geometry.PointCloud()
pcd.points = o3d.utility.Vector3dVector(all_points)

o3d.io.write_point_cloud("golden_test_data.pcd", pcd)
print("Created golden_test_data.pcd")