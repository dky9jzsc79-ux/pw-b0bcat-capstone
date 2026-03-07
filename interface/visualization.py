"""
3D visualization window for pipeline output.

Creates matplotlib 3D scatter plots to visualize:
- Ground plane points (green)
- Noise points (grey)
- Hazard bounding boxes (red for rocks, orange for craters)
- Hazard summary information

Coordinate System (world frame, post-transform per ADR-018):
- X: Lateral (left-right)
- Y: Forward (range direction)
- Z: Up (height axis)
- All coordinates in meters (1.0 = 1 meter)
- Sensor origin at (0, 0, 0), ground at Z ≈ -2.0m
- FoV: ±55° azimuth, ±40° elevation
"""

import sys
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

sys.path.insert(0, str(Path(__file__).parent.parent / "spatial-intelligence"))
from pipeline.coordinate_transform import get_sensor_axes_world


def create_visualization_figure(render_dict, config=None, figsize=(12, 10)):
    """
    Create a 3D matplotlib Figure from the render dictionary without showing it.
    This can be embedded in Tkinter or shown standalone.
    
    Args:
        render_dict: dict with keys:
            - 'ground_points': Nx3 NumPy array of ground plane points
            - 'ground_colors': Nx3 NumPy array of RGB colors for ground
            - 'noise_points': Nx3 NumPy array of noise points
            - 'noise_colors': Nx3 NumPy array of RGB colors for noise
            - 'bounding_boxes': list of dicts with hazard bounding box info
            - 'hazard_summary': dict with hazard analysis results
            - 'plane_equation': dict with ground plane coefficients
        config: Configuration dict (includes visualization settings)
        figsize: tuple (width, height) for figure size in inches
    
    Returns:
        matplotlib.figure.Figure: The created figure (not displayed)
    """
    
    # Load visualization config with defaults
    viz_config = config.get('visualization', {}) if config else {}
    point_sizes = viz_config.get('point_sizes', {'ground': 3, 'noise': 4})
    line_widths = viz_config.get('line_widths', {'bbox_edges': 3.0, 'grid_lines': 0.5})
    text_sizes = viz_config.get('text_sizes', {'title': 14, 'axis_labels': 12, 'legend': 10})
    alpha_values = viz_config.get('alpha_values', {'ground': 0.3, 'noise': 0.6, 'grid': 0.3})
    view_angles = viz_config.get('view_angles', {'elevation': 20, 'azimuth': 45})
    
    # Create figure and 3D axes
    fig = plt.figure(figsize=figsize)
    ax = fig.add_subplot(111, projection='3d')
    
    # Extract data from render dictionary
    ground_points = render_dict['ground_points']
    ground_colors = render_dict['ground_colors']
    noise_points = render_dict['noise_points']
    noise_colors = render_dict['noise_colors']
    bounding_boxes = render_dict['bounding_boxes']
    hazard_summary = render_dict['hazard_summary']
    
    # Plot ground plane points (green)
    if len(ground_points) > 0:
        ax.scatter(
            ground_points[:, 0],
            ground_points[:, 1],
            ground_points[:, 2],
            c=ground_colors,
            s=point_sizes['ground'],
            alpha=alpha_values['ground'],
            label='Ground Plane'
        )
    
    # Plot noise points (grey)
    if len(noise_points) > 0:
        ax.scatter(
            noise_points[:, 0],
            noise_points[:, 1],
            noise_points[:, 2],
            c=noise_colors,
            s=point_sizes['noise'],
            alpha=alpha_values['noise'],
            label='Noise/Unclassified'
        )
    
    # Draw bounding boxes for hazards
    for bbox in bounding_boxes:
        min_bound = np.array(bbox['min_bound'])
        max_bound = np.array(bbox['max_bound'])
        color = bbox['color']
        bbox_type = bbox['type']
        track_id = bbox.get('track_id')
        label = f"{bbox_type} #{track_id}" if track_id is not None else bbox_type
        
        # Create wireframe bounding box
        draw_bounding_box(ax, min_bound, max_bound, color, label, 
                         linewidth=line_widths['bbox_edges'],
                         fontsize=text_sizes.get('bbox_labels', 10))
    
    # Draw sensor axes triad at the origin
    if config:
        _draw_sensor_triad(ax, config)

    # Set labels and title
    ax.set_xlabel('X Lateral (m)', fontsize=text_sizes['axis_labels'])
    ax.set_ylabel('Y Range (m)', fontsize=text_sizes['axis_labels'])
    ax.set_zlabel('Z Height (m)', fontsize=text_sizes['axis_labels'])
    
    # Create title with hazard summary
    slope_status = 'HAZARDOUS' if hazard_summary['slope_hazard'] else 'SAFE'
    slope_angle = hazard_summary['slope_angle_deg']
    num_craters = hazard_summary.get('num_crater_hazards', int(hazard_summary['crater_detected']))
    num_rocks = hazard_summary['num_rock_hazards']
    total_hazards = hazard_summary['total_hazards']
    
    title = f"Hazard Detection Results\n"
    title += f"Slope: {slope_status} ({slope_angle:.1f}°) | "
    title += f"Craters: {num_craters} | Rocks: {num_rocks} | "
    title += f"Total Hazards: {total_hazards}"
    
    ax.set_title(title, fontsize=text_sizes['title'], fontweight='bold')
    
    # Add warning overlay if ground plane is unreliable
    if render_dict.get('reliability_warning', False):
        warning_text = "⚠ WARNING: Ground Plane Unreliable"
        ax.text2D(0.5, 0.95, warning_text, transform=ax.transAxes,
                 fontsize=text_sizes['title'], fontweight='bold',
                 color='red', ha='center', va='top',
                 bbox=dict(boxstyle='round', facecolor='yellow', alpha=0.8, edgecolor='red', linewidth=2))
    
    # Add legend
    ax.legend(loc='upper right', fontsize=text_sizes['legend'])
    
    # Set axes limits (auto-scale or fixed)
    axes_limits = viz_config.get('axes_limits', {'auto_scale': True})
    if axes_limits.get('auto_scale', True):
        # Auto-scale to fit data
        set_axes_equal(ax)
    else:
        # Use fixed operational scale
        ax.set_xlim([axes_limits.get('x_min', -15.0), axes_limits.get('x_max', 15.0)])
        ax.set_ylim([axes_limits.get('y_min', -15.0), axes_limits.get('y_max', 15.0)])
        ax.set_zlim([axes_limits.get('z_min', -5.0), axes_limits.get('z_max', 5.0)])
        
        # Draw ground plane surface only in fixed-scale mode
        plane_config = viz_config.get('ground_plane_surface', {'enabled': True})
        if plane_config.get('enabled', True) and 'plane_equation' in render_dict:
            draw_ground_plane_surface(ax, render_dict['plane_equation'], viz_config)
    
    # Set viewing angle
    ax.view_init(elev=view_angles['elevation'], azim=view_angles['azimuth'])
    
    # Add grid
    ax.grid(True, alpha=alpha_values['grid'])
    
    # Tight layout
    plt.tight_layout()
    
    return fig


_TRIAD_COLORS = ['red', 'green', 'blue']  # X, Y, Z
_TRIAD_LABELS = ['Sensor X', 'Sensor Y (boresight)', 'Sensor Z']


def _draw_sensor_triad(ax, config, length=1.0):
    """Draw three arrows at the origin showing sensor axes in world frame."""
    axes_w = get_sensor_axes_world(config)  # 3×3, rows = sensor axes
    origin = np.zeros(3)
    for i in range(3):
        d = axes_w[i] * length
        ax.quiver(
            origin[0], origin[1], origin[2],
            d[0], d[1], d[2],
            color=_TRIAD_COLORS[i],
            arrow_length_ratio=0.15,
            linewidth=2.0,
            label=_TRIAD_LABELS[i],
        )


def draw_ground_plane_surface(ax, plane_equation, viz_config):
    """
    Draw semi-transparent ground plane surface at operational scale.
    
    Args:
        ax: matplotlib 3D axes
        plane_equation: dict with 'coefficients' [a, b, c, d]
        viz_config: visualization configuration dict
    """
    # Extract plane equation coefficients: ax + by + cz + d = 0
    coeffs = plane_equation.get('coefficients', [0, 0, 1, 0])
    a, b, c, d = coeffs
    
    x_lo = axes_limits.get('x_min', -15.0)
    x_hi = axes_limits.get('x_max', 15.0)
    y_lo = axes_limits.get('y_min', -15.0)
    y_hi = axes_limits.get('y_max', 15.0)
    
    # Create mesh grid
    plane_config = viz_config.get('ground_plane_surface', {})
    resolution = plane_config.get('mesh_resolution', 20)
    x = np.linspace(x_lo, x_hi, resolution)
    y = np.linspace(y_lo, y_hi, resolution)
    X, Y = np.meshgrid(x, y)
    
    # Calculate Z from plane equation: z = -(ax + by + d) / c
    if abs(c) > 1e-6:  # Avoid division by zero
        Z = -(a * X + b * Y + d) / c
        
        # Get visualization settings
        colors = viz_config.get('colors', {})
        alpha_values = viz_config.get('alpha_values', {})
        plane_color = colors.get('plane_surface', [0.0, 1.0, 0.0])
        plane_alpha = alpha_values.get('plane_surface', 0.15)
        
        # Plot surface
        ax.plot_surface(X, Y, Z, 
                       alpha=plane_alpha,
                       color=plane_color,
                       linewidth=0,
                       antialiased=True)


def draw_bounding_box(ax, min_bound, max_bound, color, label, linewidth=2, fontsize=8):
    """
    Draw a wireframe bounding box on the 3D axes.
    
    Args:
        ax: matplotlib 3D axes
        min_bound: [x_min, y_min, z_min]
        max_bound: [x_max, y_max, z_max]
        color: [r, g, b] color values
        label: string label for the box type
        linewidth: line width for bbox edges
        fontsize: font size for bbox label
    """
    
    # Define the 8 corners of the bounding box
    x_min, y_min, z_min = min_bound
    x_max, y_max, z_max = max_bound
    
    corners = np.array([
        [x_min, y_min, z_min],
        [x_max, y_min, z_min],
        [x_max, y_max, z_min],
        [x_min, y_max, z_min],
        [x_min, y_min, z_max],
        [x_max, y_min, z_max],
        [x_max, y_max, z_max],
        [x_min, y_max, z_max]
    ])
    
    # Define the 12 edges of the bounding box (pairs of corner indices)
    edges = [
        [0, 1], [1, 2], [2, 3], [3, 0],  # Bottom face
        [4, 5], [5, 6], [6, 7], [7, 4],  # Top face
        [0, 4], [1, 5], [2, 6], [3, 7]   # Vertical edges
    ]
    
    # Draw each edge
    for edge in edges:
        points = corners[edge]
        ax.plot3D(
            points[:, 0],
            points[:, 1],
            points[:, 2],
            color=color,
            linewidth=linewidth,
            alpha=0.8
        )
    
    # Add a label at the center of the bounding box
    center = (min_bound + max_bound) / 2
    ax.text(
        center[0], center[1], center[2],
        label.upper(),
        color=color,
        fontsize=fontsize,
        fontweight='bold',
        ha='center'
    )


def set_axes_equal(ax):
    """
    Set equal aspect ratio for 3D plot.
    Makes the plot look more natural by ensuring equal scaling on all axes.
    
    Args:
        ax: matplotlib 3D axes
    """
    
    # Get current axis limits
    x_limits = ax.get_xlim3d()
    y_limits = ax.get_ylim3d()
    z_limits = ax.get_zlim3d()
    
    # Calculate ranges
    x_range = abs(x_limits[1] - x_limits[0])
    y_range = abs(y_limits[1] - y_limits[0])
    z_range = abs(z_limits[1] - z_limits[0])
    
    # Find the maximum range
    max_range = max([x_range, y_range, z_range])
    
    # Calculate centers
    x_middle = np.mean(x_limits)
    y_middle = np.mean(y_limits)
    z_middle = np.mean(z_limits)
    
    # Set new limits centered on the data with equal range
    ax.set_xlim3d([x_middle - max_range/2, x_middle + max_range/2])
    ax.set_ylim3d([y_middle - max_range/2, y_middle + max_range/2])
    ax.set_zlim3d([z_middle - max_range/2, z_middle + max_range/2])


def create_visualization_window(render_dict, config=None):
    """
    Legacy function name for backward compatibility.
    Calls create_visualization_figure with default figsize.
    
    Args:
        render_dict: render dictionary from pipeline
        config: Configuration dict (optional)
    
    Returns:
        matplotlib.figure.Figure: The created figure
    """
    return create_visualization_figure(render_dict, config, figsize=(12, 10))


def launch_visualization(render_dict, config=None):
    """
    Convenience function to create and display the visualization window.
    
    Args:
        render_dict: render dictionary from pipeline
        config: Configuration dict (optional)
    """
    
    fig = create_visualization_figure(render_dict, config)
    plt.show()


if __name__ == "__main__":
    # Test with sample data
    print("This module is meant to be imported, not run directly.")
    print("Use: from interface.visualization import create_visualization_window")
