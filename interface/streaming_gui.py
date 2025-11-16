"""
Streaming Integrated GUI for Phase 3.5

Real-time visualization for continuous frame processing with:
- Live point cloud updates from render_queue
- Frame rate display and monitoring
- Pause/Resume/Stop controls
- Dynamic hazard summary updates
"""

import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from pathlib import Path

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from interface.visualization import create_visualization_figure
from interface.integrated_gui import atomic_write_json, CONFIG_PATH, DEFAULTS_PATH


class StreamingIntegratedGUI:
    """
    Integrated GUI with real-time streaming visualization.
    
    Consumes from render_queue and updates the display in real-time
    as frames are processed by the pipeline.
    """
    
    def __init__(self, render_queue, config, initial_render_dict=None):
        """
        Initialize streaming GUI.
        
        Args:
            render_queue: Queue containing processed render_dict results
            config: Current configuration dictionary
            initial_render_dict: Optional initial frame to display
        """
        self.render_queue = render_queue
        self.config = config
        self.current_render_dict = initial_render_dict
        
        # Streaming state
        self.running = True
        self.paused = False
        self.frames_displayed = 0
        self.start_time = time.time()
        self.last_update_time = time.time()
        
        # Create main window
        self.root = tk.Tk()
        self.root.title("PointCloud Hazard Detection - Streaming Mode (Phase 3.5)")
        self.root.geometry("1400x800")
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
        
        # Create layout
        self._create_main_layout()
        self._create_visualization_panel()
        self._create_control_panel()
        self._create_parameter_panel()
        self._create_summary_panel()
        self._create_status_bar()
        
        # Start update loop
        self._schedule_update()
    
    def _create_main_layout(self):
        """Create split-pane layout."""
        # Main paned window (horizontal split)
        self.paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        self.paned.pack(fill=tk.BOTH, expand=True)
        
        # Left panel - visualization (70% width)
        self.viz_frame = ttk.Frame(self.paned)
        self.paned.add(self.viz_frame, weight=3)
        
        # Right panel - controls and parameters (30% width)
        self.control_frame = ttk.Frame(self.paned)
        self.paned.add(self.control_frame, weight=1)
    
    def _create_visualization_panel(self):
        """Create matplotlib visualization with initial frame."""
        # Create figure
        if self.current_render_dict:
            self.fig = create_visualization_figure(self.current_render_dict, figsize=(10, 8))
        else:
            import matplotlib.pyplot as plt
            self.fig = plt.figure(figsize=(10, 8))
            ax = self.fig.add_subplot(111, projection='3d')
            ax.text(0.5, 0.5, 0.5, "Waiting for frames...", 
                   ha='center', va='center', fontsize=16)
        
        # Embed in Tkinter
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.viz_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        # Add navigation toolbar
        toolbar_frame = ttk.Frame(self.viz_frame)
        toolbar_frame.pack(fill=tk.X)
        self.toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame)
        self.toolbar.update()
    
    def _create_control_panel(self):
        """Create streaming control buttons."""
        control_group = ttk.LabelFrame(self.control_frame, text="Streaming Controls", padding=10)
        control_group.pack(fill=tk.X, padx=10, pady=10)
        
        # Frame counter
        self.frame_label = ttk.Label(control_group, text="Frames: 0", font=('Arial', 12, 'bold'))
        self.frame_label.pack(pady=5)
        
        # FPS display
        self.fps_label = ttk.Label(control_group, text="FPS: 0.00", font=('Arial', 12))
        self.fps_label.pack(pady=5)
        
        # Queue size
        self.queue_label = ttk.Label(control_group, text="Queue: 0", font=('Arial', 10))
        self.queue_label.pack(pady=5)
        
        # Pause/Resume button
        self.pause_button = ttk.Button(
            control_group, 
            text="⏸ Pause",
            command=self._toggle_pause,
            width=15
        )
        self.pause_button.pack(pady=5)
        
        # Stop button
        self.stop_button = ttk.Button(
            control_group,
            text="⏹ Stop & Close",
            command=self._on_closing,
            width=15
        )
        self.stop_button.pack(pady=5)
        
        # Instructions
        instructions = ttk.Label(
            control_group,
            text="Pipeline processing in background\nClose to stop streaming",
            font=('Arial', 9),
            foreground='gray'
        )
        instructions.pack(pady=10)
    
    def _create_parameter_panel(self):
        """Create parameter sliders (read-only display in streaming mode)."""
        param_group = ttk.LabelFrame(self.control_frame, text="Pipeline Parameters", padding=10)
        param_group.pack(fill=tk.X, padx=10, pady=10)
        
        # Info label
        info = ttk.Label(
            param_group,
            text="Parameters are live-reloading\nevery 5 seconds from file",
            font=('Arial', 9),
            foreground='blue'
        )
        info.pack(pady=5)
        
        # RANSAC Distance
        ttk.Label(param_group, text="RANSAC Distance:").pack(anchor=tk.W, pady=(10, 2))
        self.ransac_value_label = ttk.Label(
            param_group, 
            text=f"{self.config['ransac']['distance_threshold']*100:.1f} cm",
            font=('Arial', 10, 'bold')
        )
        self.ransac_value_label.pack(anchor=tk.W)
        
        # DBSCAN Epsilon
        ttk.Label(param_group, text="DBSCAN Epsilon:").pack(anchor=tk.W, pady=(10, 2))
        self.eps_value_label = ttk.Label(
            param_group,
            text=f"{self.config['dbscan']['eps']:.2f} m",
            font=('Arial', 10, 'bold')
        )
        self.eps_value_label.pack(anchor=tk.W)
        
        # DBSCAN Min Points
        ttk.Label(param_group, text="DBSCAN Min Points:").pack(anchor=tk.W, pady=(10, 2))
        self.min_points_value_label = ttk.Label(
            param_group,
            text=f"{self.config['dbscan']['min_points']} pts",
            font=('Arial', 10, 'bold')
        )
        self.min_points_value_label.pack(anchor=tk.W)
    
    def _create_summary_panel(self):
        """Create hazard summary display."""
        summary_group = ttk.LabelFrame(self.control_frame, text="Current Hazards", padding=10)
        summary_group.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Create text widget for summary
        self.summary_text = tk.Text(
            summary_group,
            height=8,
            width=30,
            font=('Courier', 10),
            wrap=tk.WORD,
            state=tk.DISABLED
        )
        self.summary_text.pack(fill=tk.BOTH, expand=True)
        
        # Initial summary
        self._update_summary_display()
    
    def _create_status_bar(self):
        """Create status bar at bottom."""
        self.status_bar = ttk.Label(
            self.root,
            text="Status: Running | Waiting for frames...",
            relief=tk.SUNKEN,
            anchor=tk.W,
            font=('Arial', 9)
        )
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
    
    def _toggle_pause(self):
        """Toggle pause/resume."""
        self.paused = not self.paused
        if self.paused:
            self.pause_button.config(text="▶ Resume")
            self.status_bar.config(text="Status: PAUSED | Press Resume to continue")
        else:
            self.pause_button.config(text="⏸ Pause")
            self.status_bar.config(text="Status: Running | Processing frames...")
    
    def _update_visualization(self, render_dict):
        """Update the matplotlib figure with new frame data."""
        try:
            # Clear current figure
            self.fig.clear()
            
            # Create new visualization
            import matplotlib.pyplot as plt
            ax = self.fig.add_subplot(111, projection='3d')
            
            # Plot ground points
            if len(render_dict['ground_points']) > 0:
                ax.scatter(
                    render_dict['ground_points'][:, 0],
                    render_dict['ground_points'][:, 1],
                    render_dict['ground_points'][:, 2],
                    c=render_dict['ground_colors'],
                    marker='.',
                    s=1,
                    alpha=0.3,
                    label='Ground'
                )
            
            # Plot noise points
            if len(render_dict['noise_points']) > 0:
                ax.scatter(
                    render_dict['noise_points'][:, 0],
                    render_dict['noise_points'][:, 1],
                    render_dict['noise_points'][:, 2],
                    c=render_dict['noise_colors'],
                    marker='.',
                    s=2,
                    alpha=0.6,
                    label='Noise'
                )
            
            # Draw bounding boxes
            for bbox in render_dict['bounding_boxes']:
                self._draw_bbox(ax, bbox)
            
            # Set labels and title
            ax.set_xlabel('X (m)')
            ax.set_ylabel('Y (m)')
            ax.set_zlabel('Z (m)')
            
            summary = render_dict['hazard_summary']
            title = f"Frame {self.frames_displayed} | Hazards: {summary['total_hazards']}"
            ax.set_title(title, fontsize=12, fontweight='bold')
            
            ax.legend()
            ax.grid(True, alpha=0.3)
            ax.view_init(elev=20, azim=45)
            
            # Equal aspect ratio
            self._set_axes_equal(ax, render_dict)
            
            # Redraw canvas
            self.canvas.draw_idle()
            
        except Exception as e:
            print(f"Visualization update error: {e}")
    
    def _draw_bbox(self, ax, bbox):
        """Draw a bounding box wireframe."""
        min_bound = bbox['min_bound']
        max_bound = bbox['max_bound']
        color = bbox['color']
        
        # Define 8 corners
        corners = [
            [min_bound[0], min_bound[1], min_bound[2]],
            [max_bound[0], min_bound[1], min_bound[2]],
            [max_bound[0], max_bound[1], min_bound[2]],
            [min_bound[0], max_bound[1], min_bound[2]],
            [min_bound[0], min_bound[1], max_bound[2]],
            [max_bound[0], min_bound[1], max_bound[2]],
            [max_bound[0], max_bound[1], max_bound[2]],
            [min_bound[0], max_bound[1], max_bound[2]],
        ]
        
        # Define 12 edges
        edges = [
            [0,1], [1,2], [2,3], [3,0],  # Bottom face
            [4,5], [5,6], [6,7], [7,4],  # Top face
            [0,4], [1,5], [2,6], [3,7]   # Vertical edges
        ]
        
        # Draw edges
        for edge in edges:
            points = [corners[edge[0]], corners[edge[1]]]
            ax.plot3D(*zip(*points), color=color, linewidth=2, alpha=0.8)
    
    def _set_axes_equal(self, ax, render_dict):
        """Set equal aspect ratio for 3D plot."""
        # Get all points
        all_points = []
        if len(render_dict['ground_points']) > 0:
            all_points.append(render_dict['ground_points'])
        if len(render_dict['noise_points']) > 0:
            all_points.append(render_dict['noise_points'])
        
        if not all_points:
            return
        
        import numpy as np
        points = np.vstack(all_points)
        
        max_range = np.array([
            points[:, 0].max() - points[:, 0].min(),
            points[:, 1].max() - points[:, 1].min(),
            points[:, 2].max() - points[:, 2].min()
        ]).max() / 2.0
        
        mid_x = (points[:, 0].max() + points[:, 0].min()) * 0.5
        mid_y = (points[:, 1].max() + points[:, 1].min()) * 0.5
        mid_z = (points[:, 2].max() + points[:, 2].min()) * 0.5
        
        ax.set_xlim(mid_x - max_range, mid_x + max_range)
        ax.set_ylim(mid_y - max_range, mid_y + max_range)
        ax.set_zlim(mid_z - max_range, mid_z + max_range)
    
    def _update_summary_display(self):
        """Update hazard summary text."""
        if not self.current_render_dict:
            text = "Waiting for frames..."
        else:
            summary = self.current_render_dict['hazard_summary']
            slope_status = "HAZARDOUS" if summary['slope_hazard'] else "SAFE"
            slope_color = "red" if summary['slope_hazard'] else "green"
            
            text = f"""Total: {summary['total_hazards']} hazards

Slope: {slope_status}
  Angle: {summary['slope_angle_deg']:.1f}°

Craters: {int(summary['crater_detected'])}

Rocks: {summary['num_rock_hazards']}"""
        
        self.summary_text.config(state=tk.NORMAL)
        self.summary_text.delete(1.0, tk.END)
        self.summary_text.insert(1.0, text)
        self.summary_text.config(state=tk.DISABLED)
    
    def _schedule_update(self):
        """Schedule next GUI update."""
        if self.running:
            self.root.after(100, self._update_loop)  # Update every 100ms
    
    def _update_loop(self):
        """Main update loop - polls queue and updates display."""
        try:
            if not self.paused:
                # Try to get latest frame from queue
                updated = False
                while True:
                    try:
                        render_dict = self.render_queue.get(block=False)
                        self.current_render_dict = render_dict
                        updated = True
                    except queue.Empty:
                        break
                
                if updated:
                    # Update visualization
                    self._update_visualization(self.current_render_dict)
                    
                    # Update summary
                    self._update_summary_display()
                    
                    # Update frame counter
                    self.frames_displayed += 1
                    self.frame_label.config(text=f"Frames: {self.frames_displayed}")
                    
                    # Update FPS
                    now = time.time()
                    if now - self.last_update_time > 0:
                        fps = 1.0 / (now - self.last_update_time)
                        self.fps_label.config(text=f"FPS: {fps:.2f}")
                    self.last_update_time = now
                    
                    # Update status
                    self.status_bar.config(
                        text=f"Status: Running | Frame {self.frames_displayed} processed"
                    )
            
            # Update queue size
            queue_size = self.render_queue.qsize()
            self.queue_label.config(text=f"Queue: {queue_size}")
            
        except Exception as e:
            print(f"Update loop error: {e}")
        
        # Schedule next update
        if self.running:
            self.root.after(100, self._update_loop)
    
    def _on_closing(self):
        """Handle window close event."""
        self.running = False
        self.root.quit()
        self.root.destroy()
    
    def run(self):
        """Start the GUI main loop."""
        self.root.mainloop()


def launch_streaming_gui(render_queue, config, initial_render_dict=None):
    """
    Launch streaming integrated GUI.
    
    Args:
        render_queue: Queue containing processed render_dict results
        config: Current configuration dictionary
        initial_render_dict: Optional initial frame to display
    """
    gui = StreamingIntegratedGUI(render_queue, config, initial_render_dict)
    gui.run()


if __name__ == "__main__":
    print("This module should be imported and used via launch_streaming_gui()")
    print("Example:")
    print("  from interface.streaming_gui import launch_streaming_gui")
    print("  launch_streaming_gui(render_queue, config)")
