"""
Test Landscape Visualizer

Provides a GUI for continuously visualizing test-generated point cloud landscapes.
Allows cycling through different test scenarios (flat, rock, crater, mixed, slope, noise)
and processing them through the hazard detection pipeline in real-time.

Usage:
    from testing.test_visualizer import TestVisualizerGUI
    
    gui = TestVisualizerGUI(config)
    gui.run()
    
Or via main.py:
    python main.py --test-viz
    python main.py --test-viz --scene flat
    python main.py --test-viz --scene mixed --auto-cycle
"""

import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Optional, Dict, Any, List

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

from testing.test_data_gen import PointCloudGenerator, generate_test_scene
from pipeline.manager import process_frame
from interface.visualization import create_visualization_figure
from pipeline.frame_stacker import FrameStacker


# Available test scene types
SCENE_TYPES = ['flat', 'rock', 'crater', 'mixed', 'slope', 'noise']

# Scene descriptions for UI
SCENE_DESCRIPTIONS = {
    'flat': 'Flat ground plane at Z=-0.5m (ideal case)',
    'rock': 'Flat ground with 35x35x20cm rock hazard',
    'crater': 'Flat ground with 1.2m diameter crater',
    'mixed': 'Ground with both rock and crater hazards',
    'slope': 'Sloped ground plane (30° tilt)',
    'noise': 'Random 3D noise (no structure)'
}


class TestVisualizerGUI:
    """
    GUI for visualizing test-generated point cloud landscapes.
    
    Embeds matplotlib 3D visualization in a Tkinter window with controls
    for selecting test scenes, adjusting parameters, and auto-cycling
    through different test cases.
    """
    
    def __init__(self, config: Dict[str, Any], initial_scene: str = 'mixed'):
        """
        Initialize the test visualizer GUI.
        
        Args:
            config: Pipeline configuration dictionary
            initial_scene: Initial test scene type to display
        """
        self.config = config
        self.current_scene = initial_scene if initial_scene in SCENE_TYPES else 'mixed'
        self.generator = PointCloudGenerator(seed=42)
        self.stacker = FrameStacker(config.get('stack')) if config.get('stack', {}).get('enabled') else None
        self.stack_cfg = config.get('stack', {})
        
        # State
        self.running = True
        self.auto_cycling = False
        self.cycle_interval_ms = 2000  # 2 seconds per scene
        self.current_render_dict = None
        self.frame_count = 0
        self.processing = False
        
        # Generator parameters (500 pts max per spec, 90/10 ground/hazard split)
        self.num_ground_points = 450  # 90% of 500
        self.num_hazard_points = 50   # 10% of 500
        self.slope_angle = 30.0
        self.rock_height = 0.8        # Lunar boulder height (0.8m)
        self.crater_depth = 1.0       # Lunar crater depth (1.0m)
        
        # View modes
        self.view_mode = 'perspective'  # 'perspective', 'top_down'
        
        # Create main window
        self.root = tk.Tk()
        self.root.title("Test Landscape Visualizer - Spatial Intelligence")
        self.root.geometry("1400x850")
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
        
        # Configure style
        style = ttk.Style()
        style.configure('Thick.Horizontal.TScale', sliderlength=40, sliderrelief=tk.RAISED)
        style.configure('Scene.TButton', font=('Arial', 10))
        
        # Create layout
        self._create_main_layout()
        self._create_visualization_panel()
        self._create_scene_selector()
        self._create_view_mode_selector()
        self._create_generator_controls()
        self._create_pipeline_controls()
        self._create_stacking_controls()
        self._create_action_controls()
        self._create_info_panel()
        self._create_status_bar()
        
        # Generate initial scene
        self._generate_and_display()
    
    def _create_main_layout(self):
        """Create split-pane layout."""
        # Main paned window (horizontal split)
        self.paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        self.paned.pack(fill=tk.BOTH, expand=True)
        
        # Left panel - visualization (70% width)
        self.viz_frame = ttk.Frame(self.paned)
        self.paned.add(self.viz_frame, weight=3)
        
        # Right panel - controls (30% width)
        self.control_frame = ttk.Frame(self.paned)
        self.paned.add(self.control_frame, weight=1)
        
        # Scrollable control panel
        self.control_canvas = tk.Canvas(self.control_frame)
        self.scrollbar = ttk.Scrollbar(self.control_frame, orient="vertical", 
                                        command=self.control_canvas.yview)
        self.scrollable_frame = ttk.Frame(self.control_canvas)
        
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.control_canvas.configure(scrollregion=self.control_canvas.bbox("all"))
        )
        
        self.control_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.control_canvas.configure(yscrollcommand=self.scrollbar.set)
        
        self.scrollbar.pack(side="right", fill="y")
        self.control_canvas.pack(side="left", fill="both", expand=True)
    
    def _create_visualization_panel(self):
        """Create matplotlib visualization panel."""
        # Create placeholder figure
        import matplotlib.pyplot as plt
        self.fig = plt.figure(figsize=(10, 8))
        ax = self.fig.add_subplot(111, projection='3d')
        ax.text(0.5, 0.5, 0.5, "Loading test scene...", 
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
    
    def _create_scene_selector(self):
        """Create scene type selection buttons."""
        scene_group = ttk.LabelFrame(self.scrollable_frame, text="Test Scene Selection", padding=10)
        scene_group.pack(fill=tk.X, padx=10, pady=10)
        
        # Scene type variable
        self.scene_var = tk.StringVar(value=self.current_scene)
        
        # Create radio buttons for each scene type
        for scene_type in SCENE_TYPES:
            rb = ttk.Radiobutton(
                scene_group,
                text=scene_type.capitalize(),
                value=scene_type,
                variable=self.scene_var,
                command=self._on_scene_change
            )
            rb.pack(anchor=tk.W, pady=2)
        
        # Scene description
        self.scene_desc_label = ttk.Label(
            scene_group,
            text=SCENE_DESCRIPTIONS[self.current_scene],
            font=('Arial', 9),
            foreground='gray',
            wraplength=250
        )
        self.scene_desc_label.pack(pady=(10, 0), anchor=tk.W)
    
    def _create_view_mode_selector(self):
        """Create view mode selection (tabs for different camera angles)."""
        view_group = ttk.LabelFrame(self.scrollable_frame, text="View Mode", padding=10)
        view_group.pack(fill=tk.X, padx=10, pady=10)
        
        # View mode variable
        self.view_var = tk.StringVar(value=self.view_mode)
        
        # View mode options
        view_modes = [
            ('perspective', 'Perspective (3D)'),
            ('top_down', 'Top Down (XY)'),
        ]
        
        for mode, label in view_modes:
            rb = ttk.Radiobutton(
                view_group,
                text=label,
                value=mode,
                variable=self.view_var,
                command=self._on_view_mode_change
            )
            rb.pack(anchor=tk.W, pady=2)
    
    def _create_generator_controls(self):
        """Create sliders for generator parameters."""
        gen_group = ttk.LabelFrame(self.scrollable_frame, text="Generator Parameters", padding=10)
        gen_group.pack(fill=tk.X, padx=10, pady=10)
        
        # Ground points slider (max 450 = 90% of 500pt budget)
        ttk.Label(gen_group, text="Ground Points", font=('Arial', 9, 'bold')).pack(anchor=tk.W)
        self.var_ground_points = tk.IntVar(value=self.num_ground_points)
        ground_scale = ttk.Scale(
            gen_group, from_=100, to=450, orient="horizontal",
            variable=self.var_ground_points,
            style='Thick.Horizontal.TScale', length=200
        )
        ground_scale.pack(fill=tk.X, pady=(0, 5))
        self.ground_points_label = ttk.Label(gen_group, text=f"{self.num_ground_points} pts")
        self.ground_points_label.pack(anchor=tk.W)
        self.var_ground_points.trace_add('write', self._on_param_change)
        
        # Hazard points slider (max 50 = 10% of 500pt budget)
        ttk.Label(gen_group, text="Hazard Points", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        self.var_hazard_points = tk.IntVar(value=self.num_hazard_points)
        hazard_scale = ttk.Scale(
            gen_group, from_=20, to=50, orient="horizontal",
            variable=self.var_hazard_points,
            style='Thick.Horizontal.TScale', length=200
        )
        hazard_scale.pack(fill=tk.X, pady=(0, 5))
        self.hazard_points_label = ttk.Label(gen_group, text=f"{self.num_hazard_points} pts")
        self.hazard_points_label.pack(anchor=tk.W)
        self.var_hazard_points.trace_add('write', self._on_param_change)
        
        # Slope angle slider (for slope scene)
        ttk.Label(gen_group, text="Slope Angle (°)", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        self.var_slope_angle = tk.DoubleVar(value=self.slope_angle)
        slope_scale = ttk.Scale(
            gen_group, from_=5, to=60, orient="horizontal",
            variable=self.var_slope_angle,
            style='Thick.Horizontal.TScale', length=200
        )
        slope_scale.pack(fill=tk.X, pady=(0, 5))
        self.slope_angle_label = ttk.Label(gen_group, text=f"{self.slope_angle:.0f}°")
        self.slope_angle_label.pack(anchor=tk.W)
        self.var_slope_angle.trace_add('write', self._on_param_change)
        
        # Rock height slider (lunar boulder scale: 0.2m - 2.0m)
        ttk.Label(gen_group, text="Rock Height (m)", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        self.var_rock_height = tk.DoubleVar(value=self.rock_height)
        rock_scale = ttk.Scale(
            gen_group, from_=0.2, to=2.0, orient="horizontal",
            variable=self.var_rock_height,
            style='Thick.Horizontal.TScale', length=200
        )
        rock_scale.pack(fill=tk.X, pady=(0, 5))
        self.rock_height_label = ttk.Label(gen_group, text=f"{self.rock_height:.2f} m")
        self.rock_height_label.pack(anchor=tk.W)
        self.var_rock_height.trace_add('write', self._on_param_change)
        
        # Crater depth slider (lunar scale: 0.5m - 3.0m)
        ttk.Label(gen_group, text="Crater Depth (m)", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        self.var_crater_depth = tk.DoubleVar(value=self.crater_depth)
        crater_scale = ttk.Scale(
            gen_group, from_=0.5, to=3.0, orient="horizontal",
            variable=self.var_crater_depth,
            style='Thick.Horizontal.TScale', length=200
        )
        crater_scale.pack(fill=tk.X, pady=(0, 5))
        self.crater_depth_label = ttk.Label(gen_group, text=f"{self.crater_depth:.2f} m")
        self.crater_depth_label.pack(anchor=tk.W)
        self.var_crater_depth.trace_add('write', self._on_param_change)
        
        # Random seed control
        ttk.Label(gen_group, text="Random Seed", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        seed_frame = ttk.Frame(gen_group)
        seed_frame.pack(fill=tk.X, pady=(0, 5))
        self.var_seed = tk.IntVar(value=42)
        seed_entry = ttk.Entry(seed_frame, textvariable=self.var_seed, width=10)
        seed_entry.pack(side=tk.LEFT)
        ttk.Button(seed_frame, text="Randomize", command=self._randomize_seed, width=10).pack(side=tk.LEFT, padx=5)
    
    def _create_pipeline_controls(self):
        """Create sliders for pipeline detection parameters (DBSCAN, RANSAC)."""
        pipeline_group = ttk.LabelFrame(self.scrollable_frame, text="Pipeline Parameters", padding=10)
        pipeline_group.pack(fill=tk.X, padx=10, pady=10)
        
        # Info label
        info = ttk.Label(
            pipeline_group,
            text="Adjust detection thresholds\n(Changes apply on regenerate)",
            font=('Arial', 9),
            foreground='blue'
        )
        info.pack(pady=5)
        
        # RANSAC distance threshold (in cm for readability)
        ttk.Label(pipeline_group, text="RANSAC Threshold (cm)", font=('Arial', 9, 'bold')).pack(anchor=tk.W)
        initial_ransac_cm = self.config["ransac"]["distance_threshold"] * 100.0
        self.var_ransac = tk.DoubleVar(value=initial_ransac_cm)
        ransac_scale = ttk.Scale(
            pipeline_group, from_=0.5, to=10.0, orient="horizontal",
            variable=self.var_ransac,
            style='Thick.Horizontal.TScale', length=200
        )
        ransac_scale.pack(fill=tk.X, pady=(0, 5))
        self.ransac_value_label = ttk.Label(pipeline_group, text=f"{initial_ransac_cm:.1f} cm")
        self.ransac_value_label.pack(anchor=tk.W)
        self.var_ransac.trace_add('write', self._on_pipeline_param_change)
        
        # DBSCAN epsilon (in cm for readability) - lunar scale needs larger eps
        ttk.Label(pipeline_group, text="DBSCAN Epsilon (cm)", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        initial_eps_cm = self.config["dbscan"]["eps"] * 100.0
        self.var_eps = tk.DoubleVar(value=initial_eps_cm)
        eps_scale = ttk.Scale(
            pipeline_group, from_=5.0, to=100.0, orient="horizontal",
            variable=self.var_eps,
            style='Thick.Horizontal.TScale', length=200
        )
        eps_scale.pack(fill=tk.X, pady=(0, 5))
        self.eps_value_label = ttk.Label(pipeline_group, text=f"{initial_eps_cm:.1f} cm")
        self.eps_value_label.pack(anchor=tk.W)
        self.var_eps.trace_add('write', self._on_pipeline_param_change)
        
        # DBSCAN min points
        ttk.Label(pipeline_group, text="DBSCAN Min Points", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        initial_minpts = self.config["dbscan"]["min_points"]
        self.var_minpts = tk.IntVar(value=initial_minpts)
        minpts_scale = ttk.Scale(
            pipeline_group, from_=2, to=30, orient="horizontal",
            variable=self.var_minpts,
            style='Thick.Horizontal.TScale', length=200
        )
        minpts_scale.pack(fill=tk.X, pady=(0, 5))
        self.minpts_value_label = ttk.Label(pipeline_group, text=f"{initial_minpts} pts")
        self.minpts_value_label.pack(anchor=tk.W)
        self.var_minpts.trace_add('write', self._on_pipeline_param_change)
        
        # Depth threshold for crater detection (in cm)
        ttk.Label(pipeline_group, text="Crater Depth Thresh (cm)", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        initial_depth_thresh_cm = self.config["thresholds"]["depth_threshold"] * 100.0
        self.var_depth_thresh = tk.DoubleVar(value=initial_depth_thresh_cm)
        depth_scale = ttk.Scale(
            pipeline_group, from_=1.0, to=20.0, orient="horizontal",
            variable=self.var_depth_thresh,
            style='Thick.Horizontal.TScale', length=200
        )
        depth_scale.pack(fill=tk.X, pady=(0, 5))
        self.depth_thresh_label = ttk.Label(pipeline_group, text=f"{initial_depth_thresh_cm:.1f} cm")
        self.depth_thresh_label.pack(anchor=tk.W)
        self.var_depth_thresh.trace_add('write', self._on_pipeline_param_change)

    def _create_stacking_controls(self):
        """Create controls for temporal stacking."""
        stack_group = ttk.LabelFrame(self.scrollable_frame, text="Frame Stacking", padding=10)
        stack_group.pack(fill=tk.X, padx=10, pady=10)

        stack_cfg = self.stack_cfg or {}
        self.var_stack_enabled = tk.BooleanVar(value=bool(stack_cfg.get("enabled", False)))
        self.var_stack_window = tk.IntVar(value=int(stack_cfg.get("window_size", 3)))
        self.var_stack_voxel = tk.DoubleVar(value=float(stack_cfg.get("prefilter_voxel_size", 0.05)))

        ttk.Checkbutton(
            stack_group,
            text="Enable stacking",
            variable=self.var_stack_enabled,
            command=self._on_stack_change
        ).pack(anchor=tk.W, pady=(0, 6))

        ttk.Label(stack_group, text="Window size (frames)", font=('Arial', 9, 'bold')).pack(anchor=tk.W)
        ttk.Scale(
            stack_group,
            from_=1,
            to=8,
            orient="horizontal",
            variable=self.var_stack_window,
            command=self._on_stack_change,
            style='Thick.Horizontal.TScale',
            length=200
        ).pack(fill=tk.X, pady=(0, 4))
        self.stack_window_label = ttk.Label(stack_group, text=f"{int(self.var_stack_window.get())} frames")
        self.stack_window_label.pack(anchor=tk.W)

        ttk.Label(stack_group, text="Prefilter voxel (m)", font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(8, 0))
        ttk.Scale(
            stack_group,
            from_=0.0,
            to=0.20,
            orient="horizontal",
            variable=self.var_stack_voxel,
            command=self._on_stack_change,
            style='Thick.Horizontal.TScale',
            length=200
        ).pack(fill=tk.X, pady=(0, 4))
        self.stack_voxel_label = ttk.Label(stack_group, text=f"{self.var_stack_voxel.get():.3f} m")
        self.stack_voxel_label.pack(anchor=tk.W)

    def _on_pipeline_param_change(self, *args):
        """Handle pipeline parameter slider changes - update config and labels."""
        # Get values
        ransac_cm = float(self.var_ransac.get())
        eps_cm = float(self.var_eps.get())
        minpts = int(self.var_minpts.get())
        depth_thresh_cm = float(self.var_depth_thresh.get())
        
        # Update labels
        self.ransac_value_label.config(text=f"{ransac_cm:.1f} cm")
        self.eps_value_label.config(text=f"{eps_cm:.1f} cm")
        self.minpts_value_label.config(text=f"{minpts} pts")
        self.depth_thresh_label.config(text=f"{depth_thresh_cm:.1f} cm")
        
        # Update config (convert cm to meters)
        self.config["ransac"]["distance_threshold"] = ransac_cm / 100.0
        self.config["dbscan"]["eps"] = eps_cm / 100.0
        self.config["dbscan"]["min_points"] = minpts
        self.config["thresholds"]["depth_threshold"] = depth_thresh_cm / 100.0

    def _on_stack_change(self, *args):
        """Handle stacking control changes and refresh stacker."""
        if "stack" not in self.config:
            self.config["stack"] = {}

        window = max(1, int(self.var_stack_window.get()))
        voxel = max(0.0, float(self.var_stack_voxel.get()))
        enabled = bool(self.var_stack_enabled.get())

        self.config["stack"]["enabled"] = enabled
        self.config["stack"]["window_size"] = window
        self.config["stack"]["prefilter_voxel_size"] = voxel

        self.stack_window_label.config(text=f"{window} frames")
        self.stack_voxel_label.config(text=f"{voxel:.3f} m")

        if enabled:
            if self.stacker is None:
                self.stacker = FrameStacker(self.config["stack"])
            else:
                self.stacker.update_config(self.config["stack"])
        else:
            self.stacker = None

    def _create_action_controls(self):
        """Create action buttons."""
        action_group = ttk.LabelFrame(self.scrollable_frame, text="Actions", padding=10)
        action_group.pack(fill=tk.X, padx=10, pady=10)
        
        # Regenerate button
        self.regen_button = ttk.Button(
            action_group,
            text="🔄 Regenerate Scene",
            command=self._generate_and_display,
            width=20
        )
        self.regen_button.pack(pady=5)
        
        # Auto-cycle toggle
        self.cycle_button = ttk.Button(
            action_group,
            text="▶ Start Auto-Cycle",
            command=self._toggle_auto_cycle,
            width=20
        )
        self.cycle_button.pack(pady=5)
        
        # Cycle interval slider
        ttk.Label(action_group, text="Cycle Interval (sec)", font=('Arial', 9)).pack(anchor=tk.W, pady=(10, 0))
        self.var_cycle_interval = tk.DoubleVar(value=self.cycle_interval_ms / 1000.0)
        interval_scale = ttk.Scale(
            action_group, from_=0.5, to=5.0, orient="horizontal",
            variable=self.var_cycle_interval,
            style='Thick.Horizontal.TScale', length=200
        )
        interval_scale.pack(fill=tk.X, pady=(0, 5))
        self.interval_label = ttk.Label(action_group, text=f"{self.cycle_interval_ms / 1000.0:.1f} s")
        self.interval_label.pack(anchor=tk.W)
        self.var_cycle_interval.trace_add('write', self._on_interval_change)
        
        # Close button
        ttk.Button(
            action_group,
            text="✖ Close",
            command=self._on_closing,
            width=20
        ).pack(pady=(15, 5))
    
    def _create_info_panel(self):
        """Create information/summary panel."""
        info_group = ttk.LabelFrame(self.scrollable_frame, text="Scene Info", padding=10)
        info_group.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.info_text = tk.Text(
            info_group,
            height=10,
            width=30,
            font=('Courier', 9),
            wrap=tk.WORD,
            state=tk.DISABLED
        )
        self.info_text.pack(fill=tk.BOTH, expand=True)
    
    def _create_status_bar(self):
        """Create status bar."""
        self.status_bar = ttk.Label(
            self.root,
            text="Status: Ready",
            relief=tk.SUNKEN,
            anchor=tk.W,
            font=('Arial', 9)
        )
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
    
    def _on_scene_change(self):
        """Handle scene type selection change."""
        self.current_scene = self.scene_var.get()
        self.scene_desc_label.config(text=SCENE_DESCRIPTIONS[self.current_scene])
        self._generate_and_display()
    
    def _on_view_mode_change(self):
        """Handle view mode selection change."""
        self.view_mode = self.view_var.get()
        # Re-render with new view mode (no need to regenerate scene)
        if self.current_render_dict is not None:
            self._update_visualization(self.current_render_dict)
    
    def _on_param_change(self, *args):
        """Handle parameter slider changes - update labels."""
        self.num_ground_points = int(self.var_ground_points.get())
        self.num_hazard_points = int(self.var_hazard_points.get())
        self.slope_angle = float(self.var_slope_angle.get())
        self.rock_height = float(self.var_rock_height.get())
        self.crater_depth = float(self.var_crater_depth.get())
        
        self.ground_points_label.config(text=f"{self.num_ground_points} pts")
        self.hazard_points_label.config(text=f"{self.num_hazard_points} pts")
        self.slope_angle_label.config(text=f"{self.slope_angle:.0f}°")
        self.rock_height_label.config(text=f"{self.rock_height:.2f} m")
        self.crater_depth_label.config(text=f"{self.crater_depth:.2f} m")
    
    def _on_interval_change(self, *args):
        """Handle cycle interval change."""
        self.cycle_interval_ms = int(self.var_cycle_interval.get() * 1000)
        self.interval_label.config(text=f"{self.cycle_interval_ms / 1000.0:.1f} s")
    
    def _randomize_seed(self):
        """Generate a new random seed and regenerate."""
        import random
        new_seed = random.randint(0, 99999)
        self.var_seed.set(new_seed)
        self._generate_and_display()
    
    def _toggle_auto_cycle(self):
        """Toggle auto-cycling through scenes."""
        self.auto_cycling = not self.auto_cycling
        
        if self.auto_cycling:
            self.cycle_button.config(text="⏹ Stop Auto-Cycle")
            self._auto_cycle_step()
        else:
            self.cycle_button.config(text="▶ Start Auto-Cycle")
    
    def _auto_cycle_step(self):
        """Execute one step of auto-cycling."""
        if not self.auto_cycling or not self.running:
            return
        
        # Move to next scene
        current_idx = SCENE_TYPES.index(self.current_scene)
        next_idx = (current_idx + 1) % len(SCENE_TYPES)
        self.current_scene = SCENE_TYPES[next_idx]
        self.scene_var.set(self.current_scene)
        self.scene_desc_label.config(text=SCENE_DESCRIPTIONS[self.current_scene])
        
        # Generate and display
        self._generate_and_display()
        
        # Schedule next cycle
        self.root.after(self.cycle_interval_ms, self._auto_cycle_step)
    
    def _generate_test_scene(self):
        """Generate the current test scene point cloud within sensor FoV."""
        seed = int(self.var_seed.get())
        self.generator = PointCloudGenerator(seed=seed)
        
        scene_type = self.current_scene
        
        # Use FoV-aware generation for realistic 30m range visualization
        if scene_type == 'flat':
            return self.generator.flat_ground_in_fov(num_points=self.num_ground_points)
        
        elif scene_type == 'rock':
            ground = self.generator.flat_ground_in_fov(num_points=self.num_ground_points)
            # Lunar-scale boulder at 10m range (1.5m × 1.5m × height)
            rock = self.generator.rock(
                width=1.5, depth=1.5, 
                height=self.rock_height,
                num_points=self.num_hazard_points,
                center=(2.0, 10.0, self.generator.ground_z)
            )
            return self.generator.combine(ground, rock)
        
        elif scene_type == 'crater':
            # Lunar-scale crater at 15m range (5m diameter)
            crater_center = (0.0, 15.0)
            ground = self.generator.flat_ground_in_fov_with_crater_hole(
                num_points=self.num_ground_points,
                crater_center=crater_center,
                crater_diameter=5.0
            )
            crater = self.generator.crater(
                diameter=5.0, 
                depth=self.crater_depth,
                num_points=self.num_hazard_points,
                center=(crater_center[0], crater_center[1], self.generator.ground_z)
            )
            return self.generator.combine(ground, crater)
        
        elif scene_type == 'mixed':
            # Lunar landscape: boulder at 8m, crater at 18m
            rock_pos = (3.0, 8.0)
            crater_pos = (-2.0, 18.0)
            ground = self.generator.flat_ground_in_fov_with_crater_hole(
                num_points=self.num_ground_points,
                crater_center=crater_pos,
                crater_diameter=5.0
            )
            rock = self.generator.rock(
                width=1.5, depth=1.5, 
                height=self.rock_height,
                num_points=self.num_hazard_points // 2,
                center=(rock_pos[0], rock_pos[1], self.generator.ground_z)
            )
            crater = self.generator.crater(
                diameter=5.0, 
                depth=self.crater_depth,
                num_points=self.num_hazard_points // 2,
                center=(crater_pos[0], crater_pos[1], self.generator.ground_z)
            )
            return self.generator.combine(ground, rock, crater)
        
        elif scene_type == 'slope':
            return self.generator.sloped_ground_in_fov(
                slope_deg=self.slope_angle,
                num_points=self.num_ground_points
            )
        
        elif scene_type == 'noise':
            return self.generator.noise_cloud(
                num_points=self.num_ground_points,
                extent=self.generator.max_range_m * 0.8, 
                z_min=-1.0, z_max=1.0
            )
        
        else:
            # Default fallback
            return self.generator.flat_ground_in_fov(num_points=self.num_ground_points)
    
    def _generate_and_display(self):
        """Generate a new scene and display it."""
        if self.processing:
            return
        
        self.processing = True
        self.status_bar.config(text=f"Status: Processing {self.current_scene} scene...")
        self.root.update_idletasks()
        
        try:
            # Generate point cloud
            start_time = time.time()
            pcd = self._generate_test_scene()
            if self.stacker:
                pcd = self.stacker.add_and_stack(pcd)
            gen_time = time.time() - start_time
            
            # Process through pipeline
            start_time = time.time()
            render_dict = process_frame(pcd, self.config, parallel=True, verbose=False)
            proc_time = time.time() - start_time
            
            # Debug output
            print(f"\n{'='*50}")
            print(f"DEBUG: Scene '{self.current_scene}' - Frame #{self.frame_count + 1}")
            print(f"{'='*50}")
            print(f"Input points:    {len(pcd.points)}")
            print(f"Ground points:   {len(render_dict['ground_points'])}")
            print(f"Noise points:    {len(render_dict['noise_points'])}")
            print(f"Bounding boxes:  {len(render_dict['bounding_boxes'])}")
            for bbox in render_dict['bounding_boxes']:
                extent = bbox['extent']
                print(f"  - {bbox['type'].upper()}: {extent[0]:.2f}×{extent[1]:.2f}×{extent[2]:.2f}m")
            print(f"Pipeline params: RANSAC={self.config['ransac']['distance_threshold']*100:.1f}cm, "
                  f"DBSCAN eps={self.config['dbscan']['eps']*100:.1f}cm, "
                  f"min_pts={self.config['dbscan']['min_points']}, "
                  f"depth_thresh={self.config['thresholds']['depth_threshold']*100:.1f}cm")
            print(f"{'='*50}\n")
            
            self.current_render_dict = render_dict
            self.frame_count += 1
            
            # Update visualization
            self._update_visualization(render_dict)
            
            # Update info panel
            self._update_info_panel(pcd, render_dict, gen_time, proc_time)
            
            self.status_bar.config(
                text=f"Status: Ready | Scene: {self.current_scene} | Frame #{self.frame_count} | "
                     f"Gen: {gen_time*1000:.1f}ms | Proc: {proc_time*1000:.1f}ms"
            )
            
        except Exception as e:
            self.status_bar.config(text=f"Status: Error - {str(e)}")
            import traceback
            traceback.print_exc()
        
        finally:
            self.processing = False
    
    def _update_visualization(self, render_dict):
        """Update the matplotlib figure with new scene data."""
        try:
            # Clear current figure
            self.fig.clear()
            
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
                    s=5,
                    alpha=0.5,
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
                    s=8,
                    alpha=0.6,
                    label='Noise/Hazards'
                )
            
            # Draw bounding boxes
            for bbox in render_dict['bounding_boxes']:
                self._draw_bbox(ax, bbox)
            
            # Set labels and title
            ax.set_xlabel('X (m)')
            ax.set_ylabel('Y (m)')
            ax.set_zlabel('Z (m)')
            
            summary = render_dict['hazard_summary']
            title = f"Test Scene: {self.current_scene.upper()}\n"
            title += f"Hazards: {summary['total_hazards']} | "
            title += f"Rocks: {summary['num_rock_hazards']} | "
            title += f"Craters: {summary.get('num_crater_hazards', int(summary['crater_detected']))} | "
            title += f"Slope: {summary['slope_angle_deg']:.1f}°"
            ax.set_title(title, fontsize=12, fontweight='bold')
            
            # Add warning overlay if ground plane is unreliable
            if render_dict.get('reliability_warning', False):
                warning_text = "⚠ WARNING: Ground Plane Unreliable"
                ax.text2D(0.5, 0.95, warning_text, transform=ax.transAxes,
                         fontsize=11, fontweight='bold',
                         color='red', ha='center', va='top',
                         bbox=dict(boxstyle='round', facecolor='yellow', alpha=0.8, 
                                  edgecolor='red', linewidth=2))
            
            ax.legend(loc='upper right')
            ax.grid(True, alpha=0.3)
            
            # Set view based on view mode
            if self.view_mode == 'top_down':
                ax.view_init(elev=90, azim=-90)  # Looking straight down at XY plane
            else:  # perspective
                ax.view_init(elev=20, azim=45)
            
            # Set equal aspect ratio
            self._set_axes_equal(ax, render_dict)
            
            # Redraw canvas
            self.canvas.draw_idle()
            
        except Exception as e:
            print(f"Visualization update error: {e}")
    
    def _draw_bbox(self, ax, bbox):
        """Draw a bounding box wireframe."""
        min_bound = np.array(bbox['min_bound'])
        max_bound = np.array(bbox['max_bound'])
        color = bbox['color']
        
        # Define the 8 corners of the box
        corners = np.array([
            [min_bound[0], min_bound[1], min_bound[2]],
            [max_bound[0], min_bound[1], min_bound[2]],
            [max_bound[0], max_bound[1], min_bound[2]],
            [min_bound[0], max_bound[1], min_bound[2]],
            [min_bound[0], min_bound[1], max_bound[2]],
            [max_bound[0], min_bound[1], max_bound[2]],
            [max_bound[0], max_bound[1], max_bound[2]],
            [min_bound[0], max_bound[1], max_bound[2]]
        ])
        
        # Define the 12 edges
        edges = [
            [0, 1], [1, 2], [2, 3], [3, 0],  # Bottom face
            [4, 5], [5, 6], [6, 7], [7, 4],  # Top face
            [0, 4], [1, 5], [2, 6], [3, 7]   # Vertical edges
        ]
        
        # Draw edges
        for edge in edges:
            ax.plot3D(
                [corners[edge[0]][0], corners[edge[1]][0]],
                [corners[edge[0]][1], corners[edge[1]][1]],
                [corners[edge[0]][2], corners[edge[1]][2]],
                color=color, linewidth=2
            )
        
        # Add label
        center = (min_bound + max_bound) / 2
        label = bbox['type'].upper()
        ax.text(center[0], center[1], max_bound[2] + 0.05, label,
               fontsize=8, color=color, fontweight='bold', ha='center')
    
    def _set_axes_equal(self, ax, render_dict):
        """Set equal aspect ratio for 3D plot."""
        all_points = []
        if len(render_dict['ground_points']) > 0:
            all_points.append(render_dict['ground_points'])
        if len(render_dict['noise_points']) > 0:
            all_points.append(render_dict['noise_points'])
        
        if not all_points:
            return
        
        all_points = np.vstack(all_points)
        
        max_range = np.array([
            all_points[:, 0].max() - all_points[:, 0].min(),
            all_points[:, 1].max() - all_points[:, 1].min(),
            all_points[:, 2].max() - all_points[:, 2].min()
        ]).max() / 2.0
        
        mid_x = (all_points[:, 0].max() + all_points[:, 0].min()) * 0.5
        mid_y = (all_points[:, 1].max() + all_points[:, 1].min()) * 0.5
        mid_z = (all_points[:, 2].max() + all_points[:, 2].min()) * 0.5
        
        ax.set_xlim(mid_x - max_range, mid_x + max_range)
        ax.set_ylim(mid_y - max_range, mid_y + max_range)
        ax.set_zlim(mid_z - max_range, mid_z + max_range)
    
    def _update_info_panel(self, pcd, render_dict, gen_time, proc_time):
        """Update the info panel with scene statistics."""
        summary = render_dict['hazard_summary']
        
        info_text = f"Scene: {self.current_scene.upper()}\n"
        info_text += f"Seed: {self.var_seed.get()}\n"
        info_text += f"─" * 25 + "\n"
        info_text += f"Input Points:  {len(pcd.points)}\n"
        info_text += f"Ground Points: {len(render_dict['ground_points'])}\n"
        info_text += f"Noise Points:  {len(render_dict['noise_points'])}\n"
        info_text += f"─" * 25 + "\n"
        info_text += f"Total Hazards: {summary['total_hazards']}\n"
        info_text += f"  Rock Hazards:   {summary['num_rock_hazards']}\n"
        info_text += f"  Crater Hazards: {summary.get('num_crater_hazards', int(summary['crater_detected']))}\n"
        info_text += f"  Slope Hazard:   {'YES' if summary['slope_hazard'] else 'NO'}\n"
        info_text += f"Slope Angle:   {summary['slope_angle_deg']:.1f}°\n"
        info_text += f"─" * 25 + "\n"
        info_text += f"Gen Time:  {gen_time*1000:.1f} ms\n"
        info_text += f"Proc Time: {proc_time*1000:.1f} ms\n"
        info_text += f"Frame #:   {self.frame_count}\n"
        
        if render_dict.get('reliability_warning', False):
            info_text += f"\n⚠ GROUND UNRELIABLE ⚠\n"
        
        self.info_text.config(state=tk.NORMAL)
        self.info_text.delete(1.0, tk.END)
        self.info_text.insert(tk.END, info_text)
        self.info_text.config(state=tk.DISABLED)
    
    def _on_closing(self):
        """Handle window close."""
        self.running = False
        self.auto_cycling = False
        self.root.destroy()
    
    def run(self):
        """Start the GUI main loop."""
        self.root.mainloop()


def run_test_visualizer(config: Dict[str, Any], initial_scene: str = 'mixed'):
    """
    Launch the test visualizer GUI.
    
    Args:
        config: Pipeline configuration dictionary
        initial_scene: Initial scene type ('flat', 'rock', 'crater', 'mixed', 'slope', 'noise')
    """
    gui = TestVisualizerGUI(config, initial_scene)
    gui.run()


if __name__ == "__main__":
    # Standalone test
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    
    from pipeline.config_loader import load_config
    
    config = load_config()
    run_test_visualizer(config, initial_scene='mixed')
