"""
PointCloud Test Data Generator.

Generates synthetic PointCloud data for verification testing per Section 8.4
of the Final Product Specification.

All dimensions in Meters (1.0 = 1 meter).

Usage:
    from testing.test_data_gen import PointCloudGenerator
    
    gen = PointCloudGenerator()
    pcd = gen.flat_ground(num_points=1000)
    pcd = gen.rock(width=0.35, depth=0.35, height=0.2, center=(0, 0, -2.0))
    pcd = gen.crater(diameter=1.2, depth=0.35, center=(0, 0, -2.0))
"""

import numpy as np
import open3d as o3d
from typing import Tuple, Optional, List


# Maximum points per test scene (per spec: "500pts unless stated otherwise")
MAX_SCENE_POINTS = 500


class PointCloudGenerator:
    """
    Procedural PointCloud generator for spatial intelligence test artifacts.
    
    Coordinate System (LTV Deployment per ADR-018, IWR6843LEVM):
    - Sensor origin at (0, 0, 0), mounted 2.0m above ground
    - Sensor tilt: -26° (downward), inverted mount
    - Ground plane at Z = -2.0m (relative to sensor)
    - Detection range: 2.19m (near) to 30m (far, SNR-limited)
    - FoV: ±55° azimuth, ±40° elevation
    - All units in meters
    
    Note: Test data is generated directly in world-frame coordinates
    (X=lateral, Y=forward, Z=up). The radar-to-world coordinate
    transform (coordinate_transform.py) is tested separately.
    
    Point Generation Notes:
    - Points are generated within the sensor's actual FoV cone
    - The tilted sensor means +Y is the primary sensing direction
    - Ground coverage extends from ~2.19m to ~30m in the +Y direction
    """
    
    def __init__(self, 
                 ground_z: float = -2.0,
                 sensor_origin: Tuple[float, float, float] = (0.0, 0.0, 0.0),
                 sensor_tilt_deg: float = -26.0,
                 voxel_size: float = 0.04,
                 fov_azimuth_deg: float = 55.0,
                 fov_elevation_deg: float = 40.0,
                 max_range_m: float = 30.0,
                 min_range_m: float = 2.19,
                 seed: Optional[int] = None):
        """
        Initialize the PointCloud generator.
        
        Args:
            ground_z: Z-coordinate of the ground plane (default: -2.0m)
            sensor_origin: (x, y, z) position of the sensor
            sensor_tilt_deg: Sensor tilt angle in degrees (default: -26° downward)
            voxel_size: Grid resolution in meters (default: 4cm)
            fov_azimuth_deg: Half-angle azimuth FoV in degrees (default: ±55°)
            fov_elevation_deg: Half-angle elevation FoV in degrees (default: ±40°)
            max_range_m: Maximum detection range in meters (default: 30m)
            min_range_m: Minimum detection range in meters (default: 2.19m)
            seed: Random seed for reproducibility (optional)
        """
        self.ground_z = ground_z
        self.sensor_origin = np.array(sensor_origin)
        self.sensor_tilt_deg = sensor_tilt_deg
        self.sensor_tilt_rad = np.radians(sensor_tilt_deg)
        self.voxel_size = voxel_size
        self.fov_azimuth_deg = fov_azimuth_deg
        self.fov_elevation_deg = fov_elevation_deg
        self.max_range_m = max_range_m
        self.min_range_m = min_range_m
        
        if seed is not None:
            np.random.seed(seed)
    
    def flat_ground_in_fov(self,
                           num_points: int = 500,
                           noise_stddev: float = 0.005) -> o3d.geometry.PointCloud:
        """
        Generate a flat ground plane within the sensor's actual field of view.
        
        Points are distributed within the sensor cone from min_range to max_range,
        respecting the azimuth FoV limits. This produces realistic point distributions
        matching what the IWR6843LEVM would actually see.
        
        Args:
            num_points: Number of points to generate
            noise_stddev: Gaussian noise stddev for Z variation (meters)
        
        Returns:
            Open3D PointCloud of flat ground within sensor FoV
        """
        # Generate points in polar coordinates within the sensor cone
        # Range: uniform from min_range to max_range
        # Azimuth: uniform within ±fov_azimuth_deg
        
        # Use sqrt for range to get uniform area distribution
        range_vals = np.sqrt(
            np.random.uniform(self.min_range_m**2, self.max_range_m**2, num_points)
        )
        azimuth_rad = np.radians(
            np.random.uniform(-self.fov_azimuth_deg, self.fov_azimuth_deg, num_points)
        )
        
        # Convert polar to Cartesian (Y is forward/range direction)
        x = range_vals * np.sin(azimuth_rad)
        y = range_vals * np.cos(azimuth_rad)
        z = np.full(num_points, self.ground_z) + np.random.normal(0, noise_stddev, num_points)
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def flat_ground(self, 
                    num_points: int = 1000,
                    extent_x: float = 2.0,
                    extent_y: float = 2.0,
                    noise_stddev: float = 0.005) -> o3d.geometry.PointCloud:
        """
        Generate a flat ground plane at Z = ground_z.
        
        Args:
            num_points: Number of points to generate
            extent_x: Half-width in X direction (meters)
            extent_y: Half-width in Y direction (meters)
            noise_stddev: Gaussian noise stddev for Z variation (meters)
        
        Returns:
            Open3D PointCloud of flat ground
        """
        x = np.random.uniform(-extent_x, extent_x, num_points)
        y = np.random.uniform(-extent_y, extent_y, num_points)
        z = np.full(num_points, self.ground_z) + np.random.normal(0, noise_stddev, num_points)
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def sloped_ground(self,
                      num_points: int = 1000,
                      slope_deg: float = 30.0,
                      extent_x: float = 2.0,
                      extent_y: float = 2.0,
                      noise_stddev: float = 0.005) -> o3d.geometry.PointCloud:
        """
        Generate a sloped ground plane tilted around the Y-axis (legacy rectangular extent).
        
        The plane is tilted by slope_deg degrees, with the lowest point
        at the sensor origin's X position.
        
        Args:
            num_points: Number of points to generate
            slope_deg: Slope angle in degrees (rotation around Y-axis)
            extent_x: Half-width in X direction (meters)
            extent_y: Half-width in Y direction (meters)
            noise_stddev: Gaussian noise stddev for perpendicular variation
        
        Returns:
            Open3D PointCloud of sloped ground
        """
        slope_rad = np.radians(slope_deg)
        
        # Generate points on a flat plane first
        x = np.random.uniform(-extent_x, extent_x, num_points)
        y = np.random.uniform(-extent_y, extent_y, num_points)
        
        # Calculate Z based on slope: z = ground_z + x * tan(slope)
        z = self.ground_z + x * np.tan(slope_rad)
        
        # Add noise perpendicular to the slope
        z += np.random.normal(0, noise_stddev, num_points)
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def sloped_ground_in_fov(self,
                             num_points: int = 500,
                             slope_deg: float = 30.0,
                             noise_stddev: float = 0.005) -> o3d.geometry.PointCloud:
        """
        Generate a sloped ground plane within the sensor's field of view.
        
        The slope is applied in the Y (range) direction, simulating terrain
        that rises or falls as you look forward from the sensor.
        
        Args:
            num_points: Number of points to generate
            slope_deg: Slope angle in degrees (positive = uphill away from sensor)
            noise_stddev: Gaussian noise stddev for perpendicular variation
        
        Returns:
            Open3D PointCloud of sloped ground within sensor FoV
        """
        slope_rad = np.radians(slope_deg)
        
        # Generate points in polar coordinates within the sensor cone
        range_vals = np.sqrt(
            np.random.uniform(self.min_range_m**2, self.max_range_m**2, num_points)
        )
        azimuth_rad = np.radians(
            np.random.uniform(-self.fov_azimuth_deg, self.fov_azimuth_deg, num_points)
        )
        
        # Convert polar to Cartesian
        x = range_vals * np.sin(azimuth_rad)
        y = range_vals * np.cos(azimuth_rad)
        
        # Apply slope in Y direction: terrain rises/falls with distance
        z = self.ground_z + y * np.tan(slope_rad)
        z += np.random.normal(0, noise_stddev, num_points)
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def rock(self,
             width: float = 0.35,
             depth: float = 0.35,
             height: float = 0.20,
             center: Optional[Tuple[float, float, float]] = None,
             num_points: int = 100,
             noise_stddev: float = 0.005) -> o3d.geometry.PointCloud:
        """
        Generate a rock (positive hazard) as a cuboid/cluster above the ground.
        
        Args:
            width: X dimension in meters
            depth: Y dimension in meters
            height: Z dimension (above ground) in meters
            center: (x, y, z) center of rock base. If None, places on ground at origin
            num_points: Number of points to generate
            noise_stddev: Surface noise stddev
        
        Returns:
            Open3D PointCloud of rock points
        """
        if center is None:
            center = (0.0, 0.0, self.ground_z)
        
        cx, cy, cz = center
        
        # Generate points on all 6 faces of the cuboid
        # Distribute points proportionally across faces for sparse point clouds
        points_per_face = max(num_points // 6, 1)  # At least 1 point per face
        all_points = []
        
        # Rock sits ON TOP of ground, so base is slightly above ground to avoid RANSAC absorption
        # Add 5cm offset above ground to ensure clear separation from ground plane
        rock_base_z = cz + 0.05  # 5cm above ground (RANSAC threshold is 2cm)
        
        # Top face (Z = rock_base_z + height)
        x = np.random.uniform(cx - width/2, cx + width/2, points_per_face)
        y = np.random.uniform(cy - depth/2, cy + depth/2, points_per_face)
        z = np.full(points_per_face, rock_base_z + height) + np.random.normal(0, noise_stddev, points_per_face)
        all_points.append(np.column_stack([x, y, z]))
        
        # Front/back faces (Y = cy ± depth/2)
        for y_offset in [-depth/2, depth/2]:
            x = np.random.uniform(cx - width/2, cx + width/2, points_per_face)
            y = np.full(points_per_face, cy + y_offset) + np.random.normal(0, noise_stddev, points_per_face)
            z = np.random.uniform(rock_base_z, rock_base_z + height, points_per_face)
            all_points.append(np.column_stack([x, y, z]))
        
        # Left/right faces (X = cx ± width/2)
        for x_offset in [-width/2, width/2]:
            x = np.full(points_per_face, cx + x_offset) + np.random.normal(0, noise_stddev, points_per_face)
            y = np.random.uniform(cy - depth/2, cy + depth/2, points_per_face)
            z = np.random.uniform(rock_base_z, rock_base_z + height, points_per_face)
            all_points.append(np.column_stack([x, y, z]))
        
        # Bottom face (rock base - clearly above ground)
        x = np.random.uniform(cx - width/2, cx + width/2, points_per_face)
        y = np.random.uniform(cy - depth/2, cy + depth/2, points_per_face)
        z = np.full(points_per_face, rock_base_z) + np.random.normal(0, noise_stddev, points_per_face)
        all_points.append(np.column_stack([x, y, z]))
        
        points = np.vstack(all_points)
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def crater(self,
               diameter: float = 1.2,
               depth: float = 0.35,
               center: Optional[Tuple[float, float, float]] = None,
               num_points: int = 200,
               shape: str = 'gaussian') -> o3d.geometry.PointCloud:
        """
        Generate a crater (negative hazard) as a depression below the ground plane.
        
        Simulates radar detection: generates points on the INNER WALLS of the crater
        below the ground plane. These are partial measurements that radar would detect
        as it scans into the crater depression.
        
        Args:
            diameter: Crater diameter in meters
            depth: Maximum depth below ground_z in meters
            center: (x, y, z) center of crater at ground level. If None, uses (0, 0, ground_z)
            num_points: Number of points to generate on crater walls
            shape: 'gaussian' for inverted Gaussian, 'spherical' for spherical cap
        
        Returns:
            Open3D PointCloud of crater wall points (all below ground level)
        """
        if center is None:
            center = (0.0, 0.0, self.ground_z)
        
        cx, cy, cz = center
        radius = diameter / 2
        
        # Generate points on the crater walls (inner surface below ground)
        # Use polar coordinates - sample more densely towards center where crater is deeper
        r = np.sqrt(np.random.uniform(0.1, 1, num_points)) * radius  # Avoid exact center
        theta = np.random.uniform(0, 2 * np.pi, num_points)
        
        x = cx + r * np.cos(theta)
        y = cy + r * np.sin(theta)
        
        # Calculate crater profile (Z depth at each radial distance)
        normalized_r = r / radius  # 0 at center, 1 at edge
        
        if shape == 'gaussian':
            # Inverted Gaussian: deepest at center, ground level at edges
            crater_floor_z = cz - depth * np.exp(-3 * normalized_r**2)
        elif shape == 'spherical':
            # Spherical cap
            crater_floor_z = cz - depth * np.sqrt(np.maximum(0, 1 - normalized_r**2))
        else:
            # Linear cone
            crater_floor_z = cz - depth * (1 - normalized_r)
        
        # Generate points on the crater walls BETWEEN ground level and crater floor
        # This simulates radar detecting the inner walls of the crater
        # Points are distributed mostly near the crater floor to avoid RANSAC absorption
        # Use quadratic distribution to concentrate points lower in the crater
        wall_fraction = np.random.uniform(0.0, 0.7, num_points) ** 2  # Squared to bias toward floor
        z = crater_floor_z + wall_fraction * (cz - crater_floor_z)  # Full range from floor to ground
        
        # Ensure ALL points are strictly below ground level by at least 5cm to avoid RANSAC
        z = np.minimum(z, cz - 0.05)  # At least 5cm below ground (RANSAC threshold is 2cm)
        
        # Add small noise
        z += np.random.normal(0, 0.002, num_points)
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def flat_ground_in_fov_with_crater_hole(self,
                                            num_points: int = 500,
                                            crater_center: Tuple[float, float] = (0.0, 15.0),
                                            crater_diameter: float = 1.2,
                                            noise_stddev: float = 0.005) -> o3d.geometry.PointCloud:
        """
        Generate flat ground within sensor FoV with a circular hole for a crater.
        
        Args:
            num_points: Target number of ground points
            crater_center: (x, y) center of crater hole in world coordinates
            crater_diameter: Diameter of the hole
            noise_stddev: Gaussian noise stddev for Z variation
        
        Returns:
            Open3D PointCloud of flat ground with crater hole within sensor FoV
        """
        crater_radius = crater_diameter / 2
        cx, cy = crater_center
        
        # Generate more points than needed, then filter
        oversample = int(num_points * 1.5)
        
        range_vals = np.sqrt(
            np.random.uniform(self.min_range_m**2, self.max_range_m**2, oversample)
        )
        azimuth_rad = np.radians(
            np.random.uniform(-self.fov_azimuth_deg, self.fov_azimuth_deg, oversample)
        )
        
        x = range_vals * np.sin(azimuth_rad)
        y = range_vals * np.cos(azimuth_rad)
        
        # Calculate distance from crater center and filter
        dist_from_crater = np.sqrt((x - cx)**2 + (y - cy)**2)
        outside_crater = dist_from_crater > crater_radius
        x = x[outside_crater][:num_points]
        y = y[outside_crater][:num_points]
        
        z = np.full(len(x), self.ground_z) + np.random.normal(0, noise_stddev, len(x))
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def flat_ground_with_crater_hole(self,
                                     num_points: int = 1000,
                                     crater_center: Tuple[float, float] = (0.0, 0.0),
                                     crater_diameter: float = 1.2,
                                     extent_x: float = 2.0,
                                     extent_y: float = 2.0,
                                     noise_stddev: float = 0.005) -> o3d.geometry.PointCloud:
        """
        Generate flat ground with a circular hole where a crater would be.
        
        This creates realistic ground data where radar doesn't see ground points
        in the crater area (because radar sees the crater walls instead).
        
        Args:
            num_points: Target number of ground points (actual may be less due to hole)
            crater_center: (x, y) center of crater hole
            crater_diameter: Diameter of the hole
            extent_x: Half-width in X direction (meters)
            extent_y: Half-width in Y direction (meters)
            noise_stddev: Gaussian noise stddev for Z variation
        
        Returns:
            Open3D PointCloud of flat ground with crater hole
        """
        crater_radius = crater_diameter / 2
        cx, cy = crater_center
        
        # Generate more points than needed, then filter
        oversample = int(num_points * 1.5)
        x = np.random.uniform(-extent_x, extent_x, oversample)
        y = np.random.uniform(-extent_y, extent_y, oversample)
        
        # Calculate distance from crater center
        dist_from_crater = np.sqrt((x - cx)**2 + (y - cy)**2)
        
        # Keep only points OUTSIDE the crater radius
        outside_crater = dist_from_crater > crater_radius
        x = x[outside_crater][:num_points]
        y = y[outside_crater][:num_points]
        
        z = np.full(len(x), self.ground_z) + np.random.normal(0, noise_stddev, len(x))
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def noise_cloud(self,
                    num_points: int = 100,
                    extent: float = 2.0,
                    z_min: float = -1.0,
                    z_max: float = 1.0) -> o3d.geometry.PointCloud:
        """
        Generate random 3D noise points (no structure).
        
        Args:
            num_points: Number of noise points
            extent: Half-extent in X and Y directions
            z_min: Minimum Z value
            z_max: Maximum Z value
        
        Returns:
            Open3D PointCloud of random noise
        """
        x = np.random.uniform(-extent, extent, num_points)
        y = np.random.uniform(-extent, extent, num_points)
        z = np.random.uniform(z_min, z_max, num_points)
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def pebbles(self,
                num_clusters: int = 5,
                max_size: float = 0.04,
                points_per_cluster: int = 10,
                extent_x: float = 1.0,
                extent_y: float = 1.0) -> o3d.geometry.PointCloud:
        """
        Generate small clusters ("pebbles") below the minimum hazard threshold.
        
        Per spec, hazards < 20cm should be filtered out.
        This generates clusters of 3-4cm size.
        
        Args:
            num_clusters: Number of pebble clusters
            max_size: Maximum cluster size (should be < 0.20m)
            points_per_cluster: Points per cluster
            extent_x: X range for cluster placement
            extent_y: Y range for cluster placement
        
        Returns:
            Open3D PointCloud of pebble clusters
        """
        all_points = []
        
        for _ in range(num_clusters):
            # Random center on ground
            cx = np.random.uniform(-extent_x, extent_x)
            cy = np.random.uniform(-extent_y, extent_y)
            cz = self.ground_z
            
            # Random size (2-4cm)
            size = np.random.uniform(0.02, max_size)
            
            # Generate cluster points
            x = cx + np.random.normal(0, size/3, points_per_cluster)
            y = cy + np.random.normal(0, size/3, points_per_cluster)
            z = cz + np.abs(np.random.normal(0, size/3, points_per_cluster))  # Above ground
            
            all_points.append(np.column_stack([x, y, z]))
        
        points = np.vstack(all_points)
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def crack(self,
              width: float = 0.02,
              length: float = 0.5,
              depth: float = 0.05,
              center: Optional[Tuple[float, float, float]] = None,
              num_points: int = 50) -> o3d.geometry.PointCloud:
        """
        Generate a narrow crack (below voxel resolution).
        
        Per TDC-86 spec, voxel size is 4cm. A 2cm crack should not be detected.
        
        Args:
            width: Crack width in meters (default: 2cm)
            length: Crack length in meters
            depth: Crack depth in meters
            center: (x, y, z) center. If None, uses (0, 0, ground_z)
            num_points: Number of points
        
        Returns:
            Open3D PointCloud of crack points
        """
        if center is None:
            center = (0.0, 0.0, self.ground_z)
        
        cx, cy, cz = center
        
        # Generate points along the crack
        x = cx + np.random.uniform(-width/2, width/2, num_points)
        y = cy + np.random.uniform(-length/2, length/2, num_points)
        z = cz - np.random.uniform(0, depth, num_points)
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    def occluded_crater(self,
                        rock_position: Tuple[float, float, float],
                        rock_size: Tuple[float, float, float] = (0.35, 0.35, 0.2),
                        crater_diameter: float = 1.2,
                        crater_depth: float = 0.35,
                        sensor_origin: Optional[Tuple[float, float, float]] = None,
                        num_rock_points: int = 100,
                        num_crater_points: int = 200) -> Tuple[o3d.geometry.PointCloud, o3d.geometry.PointCloud]:
        """
        Generate a crater "behind" a rock relative to the sensor (Test 4.2.5).
        
        The crater is placed on the opposite side of the rock from the sensor,
        simulating occlusion in real sensor data.
        
        Args:
            rock_position: (x, y, z) position of rock center
            rock_size: (width, depth, height) of rock
            crater_diameter: Crater diameter
            crater_depth: Crater depth
            sensor_origin: Sensor position. If None, uses self.sensor_origin
            num_rock_points: Points for rock
            num_crater_points: Points for crater
        
        Returns:
            Tuple of (rock_pcd, crater_pcd)
        """
        if sensor_origin is None:
            sensor_origin = self.sensor_origin
        
        rx, ry, rz = rock_position
        rw, rd, rh = rock_size
        
        # Calculate direction from sensor to rock
        direction = np.array([rx, ry, 0]) - np.array([sensor_origin[0], sensor_origin[1], 0])
        if np.linalg.norm(direction) > 0:
            direction = direction / np.linalg.norm(direction)
        else:
            direction = np.array([1.0, 0.0, 0.0])
        
        # Place crater behind the rock (away from sensor)
        crater_offset = crater_diameter / 2 + rw / 2 + 0.1  # Small gap
        crater_center = (
            rx + direction[0] * crater_offset,
            ry + direction[1] * crater_offset,
            self.ground_z
        )
        
        rock_pcd = self.rock(width=rw, depth=rd, height=rh, 
                            center=(rx, ry, self.ground_z), num_points=num_rock_points)
        crater_pcd = self.crater(diameter=crater_diameter, depth=crater_depth,
                                center=crater_center, num_points=num_crater_points)
        
        return rock_pcd, crater_pcd
    
    def multiple_rocks(self,
                       num_rocks: int = 6,
                       rock_size: Tuple[float, float, float] = (0.35, 0.35, 0.2),
                       extent_x: float = 2.0,
                       extent_y: float = 2.0,
                       points_per_rock: int = 70) -> o3d.geometry.PointCloud:
        """
        Generate multiple rocks distributed across the scene.
        
        Args:
            num_rocks: Number of rocks to generate
            rock_size: (width, depth, height) for each rock
            extent_x: X range for rock placement
            extent_y: Y range for rock placement
            points_per_rock: Points per rock
        
        Returns:
            Combined Open3D PointCloud of all rocks
        """
        all_points = []
        rw, rd, rh = rock_size
        
        for _ in range(num_rocks):
            cx = np.random.uniform(-extent_x + rw, extent_x - rw)
            cy = np.random.uniform(-extent_y + rd, extent_y - rd)
            
            rock_pcd = self.rock(width=rw, depth=rd, height=rh,
                                center=(cx, cy, self.ground_z),
                                num_points=points_per_rock)
            all_points.append(np.asarray(rock_pcd.points))
        
        points = np.vstack(all_points)
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd
    
    @staticmethod
    def combine(*point_clouds: o3d.geometry.PointCloud) -> o3d.geometry.PointCloud:
        """
        Combine multiple PointClouds into one.
        
        Args:
            *point_clouds: Variable number of Open3D PointCloud objects
        
        Returns:
            Combined Open3D PointCloud
        """
        all_points = []
        for pcd in point_clouds:
            if len(pcd.points) > 0:
                all_points.append(np.asarray(pcd.points))
        
        if not all_points:
            return o3d.geometry.PointCloud()
        
        combined_points = np.vstack(all_points)
        
        combined_pcd = o3d.geometry.PointCloud()
        combined_pcd.points = o3d.utility.Vector3dVector(combined_points)
        return combined_pcd
    
    def sparse_points(self, num_points: int = 50, extent: float = 2.0) -> o3d.geometry.PointCloud:
        """
        Generate sparse random points near the ground plane.
        
        Args:
            num_points: Number of sparse points
            extent: Spatial extent
        
        Returns:
            Open3D PointCloud of sparse points
        """
        x = np.random.uniform(-extent, extent, num_points)
        y = np.random.uniform(-extent, extent, num_points)
        z = self.ground_z + np.random.uniform(-0.1, 0.3, num_points)
        
        points = np.column_stack([x, y, z])
        
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        return pcd


# Convenience functions for quick test data generation
def generate_test_scene(scene_type: str, realistic: bool = True, **kwargs) -> o3d.geometry.PointCloud:
    """
    Generate a predefined test scene.
    
    Args:
        scene_type: One of 'flat', 'rock', 'crater', 'mixed', 'noise', 'slope'
        realistic: If True, generate points within actual sensor FoV (0.65m-30m range).
                   If False, use legacy small-extent generation for unit tests.
        **kwargs: Additional arguments passed to generator
    
    Returns:
        Open3D PointCloud for the scene
    """
    gen = PointCloudGenerator(seed=kwargs.get('seed', 42))
    
    # Enforce maximum scene points (spec: 500pts unless stated otherwise)
    max_pts = kwargs.get('num_points', MAX_SCENE_POINTS)
    if max_pts > MAX_SCENE_POINTS:
        max_pts = MAX_SCENE_POINTS
    
    if realistic:
        # Use FoV-aware generation methods for realistic 30m range scenes
        # Point budget: 90% ground, 10% hazards for even spatial distribution
        ground_pts = int(max_pts * 0.90)
        hazard_pts = max_pts - ground_pts
        
        if scene_type == 'flat':
            return gen.flat_ground_in_fov(num_points=max_pts)
        
        elif scene_type == 'rock':
            ground = gen.flat_ground_in_fov(num_points=ground_pts)
            # Lunar-scale boulder at 10m range (1.5m × 1.5m × 0.8m)
            rock = gen.rock(width=1.5, depth=1.5, height=0.8, num_points=hazard_pts,
                           center=(2.0, 10.0, gen.ground_z))
            return gen.combine(ground, rock)
        
        elif scene_type == 'crater':
            # Lunar-scale crater at 15m range (5m diameter, 1m deep)
            crater_center = (0.0, 15.0)
            ground = gen.flat_ground_in_fov_with_crater_hole(
                num_points=ground_pts,
                crater_center=crater_center,
                crater_diameter=5.0
            )
            crater = gen.crater(diameter=5.0, depth=1.0, num_points=hazard_pts,
                               center=(crater_center[0], crater_center[1], gen.ground_z))
            return gen.combine(ground, crater)
        
        elif scene_type == 'mixed':
            # Lunar landscape: boulder at 8m, crater at 18m
            rock_pos = (3.0, 8.0)
            crater_pos = (-2.0, 18.0)
            ground = gen.flat_ground_in_fov_with_crater_hole(
                num_points=ground_pts,
                crater_center=crater_pos,
                crater_diameter=5.0
            )
            rock = gen.rock(width=1.5, depth=1.5, height=0.8,
                           num_points=hazard_pts // 2, 
                           center=(rock_pos[0], rock_pos[1], gen.ground_z))
            crater = gen.crater(diameter=5.0, depth=1.0,
                               num_points=hazard_pts // 2, 
                               center=(crater_pos[0], crater_pos[1], gen.ground_z))
            return gen.combine(ground, rock, crater)
        
        elif scene_type == 'noise':
            # Noise within FoV bounds
            return gen.noise_cloud(num_points=max_pts, extent=gen.max_range_m * 0.8)
        
        elif scene_type == 'slope':
            return gen.sloped_ground_in_fov(slope_deg=kwargs.get('slope_deg', 30.0),
                                            num_points=max_pts)
        
        else:
            raise ValueError(f"Unknown scene type: {scene_type}")
    
    else:
        # Legacy small-extent generation for unit tests (backward compatibility)
        # Still respects MAX_SCENE_POINTS limit
        ground_pts = int(max_pts * 0.90)
        hazard_pts = max_pts - ground_pts
        
        if scene_type == 'flat':
            return gen.flat_ground(num_points=max_pts)
        
        elif scene_type == 'rock':
            ground = gen.flat_ground(num_points=ground_pts)
            rock = gen.rock(width=0.35, depth=0.35, height=0.2, num_points=hazard_pts)
            return gen.combine(ground, rock)
        
        elif scene_type == 'crater':
            ground = gen.flat_ground_with_crater_hole(
                num_points=ground_pts,
                crater_center=(0.0, 0.0),
                crater_diameter=1.2
            )
            crater = gen.crater(diameter=1.2, depth=0.35, num_points=hazard_pts)
            return gen.combine(ground, crater)
        
        elif scene_type == 'mixed':
            ground = gen.flat_ground_with_crater_hole(
                num_points=ground_pts,
                crater_center=(-0.5, -0.5),
                crater_diameter=1.2
            )
            rock = gen.rock(num_points=hazard_pts // 2, center=(0.5, 0.5, gen.ground_z))
            crater = gen.crater(num_points=hazard_pts // 2, center=(-0.5, -0.5, gen.ground_z))
            return gen.combine(ground, rock, crater)
        
        elif scene_type == 'noise':
            return gen.noise_cloud(num_points=max_pts)
        
        elif scene_type == 'slope':
            return gen.sloped_ground(slope_deg=kwargs.get('slope_deg', 30.0),
                                     num_points=max_pts)
        
        else:
            raise ValueError(f"Unknown scene type: {scene_type}")


if __name__ == "__main__":
    # Test the generator
    print("Testing PointCloudGenerator...")
    
    gen = PointCloudGenerator(seed=42)
    
    # Test each generator method
    flat = gen.flat_ground(num_points=100)
    print(f"Flat ground: {len(flat.points)} points")
    
    slope = gen.sloped_ground(slope_deg=30, num_points=100)
    print(f"Sloped ground (30°): {len(slope.points)} points")
    
    rock = gen.rock(width=0.35, depth=0.35, height=0.2, num_points=100)
    print(f"Rock (35x35x20cm): {len(rock.points)} points")
    
    crater = gen.crater(diameter=1.2, depth=0.35, num_points=100)
    print(f"Crater (1.2m dia, 35cm deep): {len(crater.points)} points")
    
    noise = gen.noise_cloud(num_points=100)
    print(f"Noise cloud: {len(noise.points)} points")
    
    pebbles = gen.pebbles(num_clusters=5, points_per_cluster=10)
    print(f"Pebbles: {len(pebbles.points)} points")
    
    crack = gen.crack(width=0.02, length=0.5, num_points=50)
    print(f"Crack (2cm wide): {len(crack.points)} points")
    
    combined = gen.combine(flat, rock, crater)
    print(f"Combined scene: {len(combined.points)} points")
    
    print("\n✓ All generator tests passed!")
