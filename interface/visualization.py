"""
3D visualization window for pipeline output.

Creates matplotlib 3D scatter plots to visualize:
- Ground plane points (green)
- Noise points (grey)
- Hazard bounding boxes (red for rocks, orange for craters)
- Hazard summary information
"""

import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


def create_visualization_window(render_dict):
    """
    Create a 3D matplotlib visualization from the render dictionary.
    
    Args:
        render_dict: dict with keys:
            - 'ground_points': Nx3 NumPy array of ground plane points
            - 'ground_colors': Nx3 NumPy array of RGB colors for ground
            - 'noise_points': Nx3 NumPy array of noise points
            - 'noise_colors': Nx3 NumPy array of RGB colors for noise
            - 'bounding_boxes': list of dicts with hazard bounding box info
            - 'hazard_summary': dict with hazard analysis results
            - 'plane_equation': dict with ground plane coefficients
    
    Returns:
        matplotlib.figure.Figure: The created figure (can be shown or embedded)
    """
    
    # Create figure and 3D axes
    fig = plt.figure(figsize=(12, 10))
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
            s=1,
            alpha=0.3,
            label='Ground Plane'
        )
    
    # Plot noise points (grey)
    if len(noise_points) > 0:
        ax.scatter(
            noise_points[:, 0],
            noise_points[:, 1],
            noise_points[:, 2],
            c=noise_colors,
            s=2,
            alpha=0.6,
            label='Noise/Unclassified'
        )
    
    # Draw bounding boxes for hazards
    for bbox in bounding_boxes:
        min_bound = np.array(bbox['min_bound'])
        max_bound = np.array(bbox['max_bound'])
        color = bbox['color']
        bbox_type = bbox['type']
        
        # Create wireframe bounding box
        draw_bounding_box(ax, min_bound, max_bound, color, bbox_type)
    
    # Set labels and title
    ax.set_xlabel('X (m)', fontsize=10)
    ax.set_ylabel('Y (m)', fontsize=10)
    ax.set_zlabel('Z (m)', fontsize=10)
    
    # Create title with hazard summary
    slope_status = 'HAZARDOUS' if hazard_summary['slope_hazard'] else 'SAFE'
    slope_angle = hazard_summary['slope_angle_deg']
    num_craters = int(hazard_summary['crater_detected'])
    num_rocks = hazard_summary['num_rock_hazards']
    total_hazards = hazard_summary['total_hazards']
    
    title = f"Hazard Detection Results\n"
    title += f"Slope: {slope_status} ({slope_angle:.1f}°) | "
    title += f"Craters: {num_craters} | Rocks: {num_rocks} | "
    title += f"Total Hazards: {total_hazards}"
    
    ax.set_title(title, fontsize=12, fontweight='bold')
    
    # Add legend
    ax.legend(loc='upper right', fontsize=9)
    
    # Set equal aspect ratio for better visualization
    set_axes_equal(ax)
    
    # Set viewing angle
    ax.view_init(elev=20, azim=45)
    
    # Add grid
    ax.grid(True, alpha=0.3)
    
    # Tight layout
    plt.tight_layout()
    
    return fig


def draw_bounding_box(ax, min_bound, max_bound, color, label):
    """
    Draw a wireframe bounding box on the 3D axes.
    
    Args:
        ax: matplotlib 3D axes
        min_bound: [x_min, y_min, z_min]
        max_bound: [x_max, y_max, z_max]
        color: [r, g, b] color values
        label: string label for the box type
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
            linewidth=2,
            alpha=0.8
        )
    
    # Add a label at the center of the bounding box
    center = (min_bound + max_bound) / 2
    ax.text(
        center[0], center[1], center[2],
        label.upper(),
        color=color,
        fontsize=8,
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


def launch_visualization(render_dict):
    """
    Convenience function to create and display the visualization window.
    
    Args:
        render_dict: render dictionary from pipeline
    """
    
    fig = create_visualization_window(render_dict)
    plt.show()


if __name__ == "__main__":
    # Test with sample data
    print("This module is meant to be imported, not run directly.")
    print("Use: from interface.visualization import create_visualization_window")
