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
from interface.visualization import create_visualization_figure, _draw_sensor_triad
from interface.integrated_gui import atomic_write_json, write_config_debounced, CONFIG_PATH, DEFAULTS_PATH


class StreamingIntegratedGUI:
    """
    Integrated GUI with real-time streaming visualization.
    
    Consumes from render_queue and updates the display in real-time
    as frames are processed by the pipeline.
    """
    
    def __init__(self, render_queue, config, initial_render_dict=None, pause_event=None, stacker=None, calibration_state=None, recording_state=None):
        """
        Initialize streaming GUI.
        
        Args:
            render_queue: Queue containing processed render_dict results
            config: Current configuration dictionary
            initial_render_dict: Optional initial frame to display
            pause_event: Optional threading.Event to control producer pause state
            stacker: Optional FrameStacker instance for buffer depth display
            calibration_state: Shared dict for baseline calibration control
            recording_state: Shared dict for recording control
        """
        self.render_queue = render_queue
        self.config = config
        self.current_render_dict = initial_render_dict
        self.pause_event = pause_event
        self.stacker = stacker
        self.calibration_state = calibration_state or {}
        self.recording_state = recording_state or {}
        
        # Streaming state
        self.running = True
        self.paused = False
        self.frames_displayed = 0
        self.start_time = time.time()
        self.last_update_time = time.time()
        
        # View mode state
        self.view_mode = 'top_down'  # 'perspective', 'top_down', 'side_yz'
        
        # Create main window
        self.root = tk.Tk()
        self.root.title("PointCloud Hazard Detection - Streaming Mode (Phase 3.5)")
        self.root.geometry("1400x800")
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
        
        # Configure style for touch-friendly sliders
        style = ttk.Style()
        style.configure('Thick.Horizontal.TScale', sliderlength=40, sliderrelief=tk.RAISED)
        
        # Create layout
        self._create_main_layout()
        self._create_visualization_panel()
        self._create_control_panel()
        self._create_recording_panel()
        self._create_calibration_panel()
        self._create_view_mode_selector()
        self._create_stacking_controls()
        self._create_parameter_panel()
        self._create_lighting_panel()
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

        # Wrap controls in a scrollable canvas to handle tall panels
        self.control_canvas = tk.Canvas(self.control_frame, highlightthickness=0)
        self.control_scrollbar = ttk.Scrollbar(
            self.control_frame,
            orient=tk.VERTICAL,
            command=self.control_canvas.yview,
        )
        self.control_canvas.configure(yscrollcommand=self.control_scrollbar.set)

        self.control_content = ttk.Frame(self.control_canvas, padding=10)
        self.control_content.bind(
            "<Configure>", lambda e: self.control_canvas.configure(scrollregion=self.control_canvas.bbox("all"))
        )
        self.control_canvas.create_window((0, 0), window=self.control_content, anchor="nw")

        # Enable mouse wheel scrolling when pointer is over the control column
        self.control_canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.control_canvas.bind_all("<Button-4>", self._on_mousewheel)  # Linux scroll up
        self.control_canvas.bind_all("<Button-5>", self._on_mousewheel)  # Linux scroll down

        # Keep canvas width synced to available space
        self.control_frame.bind(
            "<Configure>",
            lambda e: self.control_canvas.configure(
                width=max(0, e.width - self.control_scrollbar.winfo_width())
            ),
        )

        self.control_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.control_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _on_mousewheel(self, event):
        """Scroll the control canvas with the mouse wheel."""
        if hasattr(event, "delta") and event.delta:
            self.control_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        elif event.num == 4:
            self.control_canvas.yview_scroll(-3, "units")
        elif event.num == 5:
            self.control_canvas.yview_scroll(3, "units")
    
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
        control_group = ttk.LabelFrame(self.control_content, text="Streaming Controls", padding=10)
        control_group.pack(fill=tk.X, padx=10, pady=10)
        
        # Frame counter
        self.frame_label = ttk.Label(control_group, text="Frames: 0", font=('Arial', 12, 'bold'))
        self.frame_label.pack(pady=5)
        
        # Uptime display
        self.uptime_label = ttk.Label(control_group, text="Uptime: 0s", font=('Arial', 10))
        self.uptime_label.pack(pady=2)
        
        # FPS display
        self.fps_label = ttk.Label(control_group, text="FPS: 0.00", font=('Arial', 12))
        self.fps_label.pack(pady=5)
        
        # Queue size
        self.queue_label = ttk.Label(control_group, text="Queue: 0", font=('Arial', 10))
        self.queue_label.pack(pady=5)

        # Stacker buffer depth
        self.stacker_label = ttk.Label(control_group, text="Stack: -", font=('Arial', 10))
        self.stacker_label.pack(pady=2)
        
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
            text="Continuous streaming mode\nPause/Resume or Close window",
            font=('Arial', 9),
            foreground='gray'
        )
        instructions.pack(pady=10)
    
    def _create_recording_panel(self):
        """Create recording controls for accuracy test data capture."""
        rec_group = ttk.LabelFrame(self.control_content, text="Record for Accuracy Test", padding=10)
        rec_group.pack(fill=tk.X, padx=10, pady=10)

        self.rec_status_label = ttk.Label(
            rec_group, text="⏹ Not recording",
            font=('Arial', 10, 'bold'), foreground='gray'
        )
        self.rec_status_label.pack(pady=(0, 5))

        self.rec_frames_label = ttk.Label(
            rec_group, text="",
            font=('Arial', 9), foreground='gray'
        )
        self.rec_frames_label.pack(pady=(0, 5))

        self.record_button = ttk.Button(
            rec_group,
            text="⏺ Start Recording",
            command=self._toggle_recording,
            width=18,
        )
        self.record_button.pack(pady=5)

        ttk.Label(
            rec_group,
            text="Records raw frames to CSV\nand generates a manifest stub\nfor the accuracy test.",
            font=('Arial', 9),
            foreground='gray',
        ).pack(anchor=tk.W)

    def _toggle_recording(self):
        """Handle record button toggle."""
        rs = self.recording_state
        if not rs:
            return
        if rs.get('active'):
            # Stop recording
            rs['stop_requested'] = True
            self.record_button.config(state=tk.DISABLED)
        else:
            # Start recording
            rs['start_requested'] = True
            self.record_button.config(state=tk.DISABLED)

    def _update_recording_display(self):
        """Update recording panel from shared state (called from GUI update loop)."""
        rs = self.recording_state
        if not rs:
            return
        if rs.get('active'):
            n = rs.get('frames_recorded', 0)
            self.rec_status_label.config(text="⏺ Recording...", foreground='#cc0000')
            self.rec_frames_label.config(text=f"Frames: {n}")
            self.record_button.config(state=tk.NORMAL, text="⏹ Stop Recording")
        elif rs.get('manifest_path'):
            mp = rs['manifest_path']
            self.rec_status_label.config(text="✓ Saved", foreground='#006600')
            self.rec_frames_label.config(text=str(mp))
            self.record_button.config(state=tk.NORMAL, text="⏺ Start Recording")
        else:
            self.rec_status_label.config(text="⏹ Not recording", foreground='gray')
            self.rec_frames_label.config(text="")
            self.record_button.config(state=tk.NORMAL, text="⏺ Start Recording")

    def _create_calibration_panel(self):
        """Create calibration baseline controls."""
        cal_group = ttk.LabelFrame(self.control_content, text="Calibration Baseline", padding=10)
        cal_group.pack(fill=tk.X, padx=10, pady=10)

        # Status indicator
        bz = self.calibration_state.get('baseline_z')
        has_baseline = bz is not None
        status_text = f"✓ Baseline Z = {bz:.3f} m" if has_baseline else "⚠ No baseline"
        status_color = '#006600' if has_baseline else '#cc3300'
        self.cal_status_label = ttk.Label(
            cal_group, text=status_text,
            font=('Arial', 10, 'bold'), foreground=status_color
        )
        self.cal_status_label.pack(pady=(0, 5))

        # Progress / message
        self.cal_message_label = ttk.Label(
            cal_group, text="",
            font=('Arial', 9), foreground='gray'
        )
        self.cal_message_label.pack(pady=(0, 5))

        # Calibrate button
        self.calibrate_button = ttk.Button(
            cal_group,
            text="▶ Calibrate Now",
            command=self._on_calibrate,
            width=18
        )
        self.calibrate_button.pack(pady=5)

        ttk.Label(
            cal_group,
            text=f"Captures {self.calibration_state.get('n_frames', 10)} frames\nfrom live data stream",
            font=('Arial', 9),
            foreground='gray'
        ).pack(anchor=tk.W)

    def _on_calibrate(self):
        """Handle calibrate button press."""
        if self.calibration_state.get('collecting'):
            return  # Already collecting
        self.calibration_state['requested'] = True
        self.calibrate_button.config(state=tk.DISABLED)
        self.cal_status_label.config(text="⏳ Collecting...", foreground='#cc6600')

    def _update_calibration_display(self):
        """Update calibration panel from shared state (called from GUI update loop)."""
        cs = self.calibration_state
        if not cs:
            return
        if cs.get('collecting'):
            n = cs.get('collected', 0)
            total = cs.get('n_frames', 10)
            self.cal_status_label.config(text=f"⏳ Collecting {n}/{total}...", foreground='#cc6600')
            self.cal_message_label.config(text=cs.get('message', ''))
            self.calibrate_button.config(state=tk.DISABLED)
        elif cs.get('baseline_z') is not None:
            bz = cs['baseline_z']
            self.cal_status_label.config(text=f"✓ Baseline Z = {bz:.3f} m", foreground='#006600')
            self.cal_message_label.config(text=cs.get('message', ''))
            self.calibrate_button.config(state=tk.NORMAL, text="▶ Re-Calibrate")
        else:
            self.cal_status_label.config(text="⚠ No baseline", foreground='#cc3300')
            self.cal_message_label.config(text=cs.get('message', ''))
            self.calibrate_button.config(state=tk.NORMAL)

    def _create_view_mode_selector(self):
        """Create view mode selection (Perspective / Top Down)."""
        view_group = ttk.LabelFrame(self.control_content, text="View Mode", padding=10)
        view_group.pack(fill=tk.X, padx=10, pady=10)
        
        self.view_var = tk.StringVar(value=self.view_mode)
        
        view_modes = [
            ('perspective', 'Perspective (3D)'),
            ('top_down', 'Top Down (XY)'),
            ('side_yz', 'Side (YZ)'),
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
    
    def _on_view_mode_change(self):
        """Handle view mode selection change."""
        self.view_mode = self.view_var.get()
        # Re-render current frame with new view mode
        if self.current_render_dict is not None:
            self._update_visualization(self.current_render_dict)

    def _create_stacking_controls(self):
        """Create stacking controls - single enable/disable checkbox."""
        stack_group = ttk.LabelFrame(self.control_content, text="Frame Stacking", padding=10)
        stack_group.pack(fill=tk.X, padx=10, pady=10)

        stack_cfg = self.config.get("stack", {})
        self.var_stack_enabled = tk.BooleanVar(value=bool(stack_cfg.get("enabled", False)))

        ttk.Checkbutton(
            stack_group,
            text="Enable frame stacking",
            variable=self.var_stack_enabled,
            command=self._on_stack_change
        ).pack(anchor=tk.W, pady=(0, 4))

        ttk.Label(
            stack_group,
            text="Merges last 8 frames\ninto a 4000-pt cloud",
            font=('Arial', 9),
            foreground='gray'
        ).pack(anchor=tk.W)
    
    def _create_parameter_panel(self):
        """Create interactive parameter sliders with live updating."""
        param_group = ttk.LabelFrame(self.control_content, text="Pipeline Parameters", padding=10)
        param_group.pack(fill=tk.X, padx=10, pady=10)
        
        # Info label
        info = ttk.Label(
            param_group,
            text="Adjust parameters in real-time\nSaved to Parameters.json",
            font=('Arial', 9),
            foreground='blue'
        )
        info.pack(pady=5)
        
        # Clustering Radius
        ttk.Label(param_group, text="Clustering Radius (m)", font=('Arial', 9, 'bold')).pack(
            anchor=tk.W, pady=(10, 2)
        )
        
        initial_eps = self.config.get("interface", {}).get("dbscan", {}).get(
            "epsilon_m",
            self.config["dbscan"]["eps"]
        )
        self.var_eps = tk.DoubleVar(value=initial_eps)
        
        eps_scale = ttk.Scale(
            param_group, from_=0.05, to=1.5, orient="horizontal",
            variable=self.var_eps, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        eps_scale.pack(fill=tk.X, pady=(0, 5))
        
        self.eps_value_label = ttk.Label(
            param_group,
            text=f"{self.var_eps.get():.2f} m",
            font=('Arial', 10)
        )
        self.eps_value_label.pack(anchor=tk.W)
        
        # Clustering Min Points
        ttk.Label(param_group, text="Clustering Min Points (pts)", font=('Arial', 9, 'bold')).pack(
            anchor=tk.W, pady=(10, 2)
        )
        
        initial_minpts = self.config.get("interface", {}).get("dbscan", {}).get(
            "min_points",
            self.config["dbscan"]["min_points"]
        )
        self.var_minpts = tk.IntVar(value=initial_minpts)
        
        minpts_scale = ttk.Scale(
            param_group, from_=1, to=10, orient="horizontal",
            variable=self.var_minpts, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        minpts_scale.pack(fill=tk.X, pady=(0, 5))
        
        self.min_points_value_label = ttk.Label(
            param_group,
            text=f"{self.var_minpts.get()} pts",
            font=('Arial', 10)
        )
        self.min_points_value_label.pack(anchor=tk.W)

        # ---- Tracking: IoU Threshold ----
        ttk.Label(param_group, text="Tracking IoU Threshold", font=('Arial', 9, 'bold')).pack(
            anchor=tk.W, pady=(10, 2)
        )

        initial_iou = self.config.get("tracking", {}).get("iou_threshold", 0.3)
        self.var_iou = tk.DoubleVar(value=initial_iou)

        iou_scale = ttk.Scale(
            param_group, from_=0.0, to=1.0, orient="horizontal",
            variable=self.var_iou, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        iou_scale.pack(fill=tk.X, pady=(0, 5))

        self.iou_value_label = ttk.Label(
            param_group,
            text=f"{self.var_iou.get():.2f}",
            font=('Arial', 10)
        )
        self.iou_value_label.pack(anchor=tk.W)

        # ---- Tracking: EMA Alpha ----
        ttk.Label(param_group, text="Tracking EMA Alpha", font=('Arial', 9, 'bold')).pack(
            anchor=tk.W, pady=(10, 2)
        )

        initial_alpha = self.config.get("tracking", {}).get("ema_alpha", 0.6)
        self.var_alpha = tk.DoubleVar(value=initial_alpha)

        alpha_scale = ttk.Scale(
            param_group, from_=0.0, to=1.0, orient="horizontal",
            variable=self.var_alpha, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        alpha_scale.pack(fill=tk.X, pady=(0, 5))

        self.alpha_value_label = ttk.Label(
            param_group,
            text=f"{self.var_alpha.get():.2f}",
            font=('Arial', 10)
        )
        self.alpha_value_label.pack(anchor=tk.W)
    
    def _on_parameter_change(self, *_):
        """Handle parameter slider changes - write to config file."""
        # Get current slider values
        eps_m = float(self.var_eps.get())
        min_pts = int(self.var_minpts.get())
        iou_thresh = float(self.var_iou.get())
        ema_alpha = float(self.var_alpha.get())
        
        # Update interface section (UI state)
        if "interface" not in self.config:
            self.config["interface"] = {}
        if "dbscan" not in self.config["interface"]:
            self.config["interface"]["dbscan"] = {}
        
        self.config["interface"]["dbscan"]["epsilon_m"] = eps_m
        self.config["interface"]["dbscan"]["min_points"] = min_pts
        
        # Update pipeline section (actual values pipeline reads)
        self.config["dbscan"]["eps"] = eps_m
        self.config["dbscan"]["min_points"] = min_pts

        # Update tracking section
        if "tracking" not in self.config:
            self.config["tracking"] = {}
        self.config["tracking"]["iou_threshold"] = iou_thresh
        self.config["tracking"]["ema_alpha"] = ema_alpha
        
        # Update display labels
        self.eps_value_label.config(text=f"{eps_m:.2f} m")
        self.min_points_value_label.config(text=f"{min_pts} pts")
        self.iou_value_label.config(text=f"{iou_thresh:.2f}")
        self.alpha_value_label.config(text=f"{ema_alpha:.2f}")
        
        # Debounced write to disk
        write_config_debounced(self.root, self.config)

    def _on_stack_change(self, *_):
        """Handle stacking toggle and persist to config."""
        if "stack" not in self.config:
            self.config["stack"] = {}

        self.config["stack"]["enabled"] = bool(self.var_stack_enabled.get())

        write_config_debounced(self.root, self.config)
    
    # ------------------------------------------------------------------
    # Lighting Array Panel
    # ------------------------------------------------------------------

    _LIGHT_LABELS = [
        ("High Spot L", "high_spot_l"),
        ("High Spot R", "high_spot_r"),
        ("Low Spot L",  "low_spot_l"),
        ("Low Spot R",  "low_spot_r"),
        ("Far Flood L", "far_flood_l"),
        ("Far Flood R", "far_flood_r"),
        ("Close Fl. L", "close_flood_l"),
        ("Close Fl. R", "close_flood_r"),
    ]

    def _create_lighting_panel(self):
        """Create the lighting-array status panel with sun-angle slider and 8 indicators."""
        light_group = ttk.LabelFrame(self.control_content, text="Lighting Array", padding=10)
        light_group.pack(fill=tk.X, padx=10, pady=10)

        # Sun-angle slider
        ttk.Label(light_group, text="Sun Angle (°)", font=('Arial', 9, 'bold')).pack(
            anchor=tk.W, pady=(0, 2)
        )

        initial_sun = self.config.get("lighting", {}).get("sun_angle_deg", 90.0)
        self.var_sun_angle = tk.DoubleVar(value=initial_sun)

        sun_scale = ttk.Scale(
            light_group, from_=0, to=180, orient="horizontal",
            variable=self.var_sun_angle, command=self._on_sun_angle_change,
            style='Thick.Horizontal.TScale', length=300
        )
        sun_scale.pack(fill=tk.X, pady=(0, 2))

        self.sun_angle_value_label = ttk.Label(
            light_group, text=f"{initial_sun:.0f}°  (SIDE_LIT)",
            font=('Arial', 10)
        )
        self.sun_angle_value_label.pack(anchor=tk.W, pady=(0, 8))

        # 8 light indicators in a 4-row × 2-col grid
        indicator_frame = tk.Frame(light_group, bg='#2b2b2b')
        indicator_frame.pack(fill=tk.X, pady=4)

        self._light_indicators = {}  # key -> (canvas, oval_id, pct_label)
        radius = 14
        size = radius * 2 + 4

        for idx, (label_text, key) in enumerate(self._LIGHT_LABELS):
            row, col = divmod(idx, 2)

            cell = tk.Frame(indicator_frame, bg='#2b2b2b')
            cell.grid(row=row, column=col, padx=8, pady=4, sticky='w')

            canvas = tk.Canvas(cell, width=size, height=size,
                               bg='#2b2b2b', highlightthickness=0)
            canvas.pack(side=tk.LEFT, padx=(0, 4))
            oval = canvas.create_oval(2, 2, size - 2, size - 2,
                                      fill='#3a3a3a', outline='#555555')

            info_frame = tk.Frame(cell, bg='#2b2b2b')
            info_frame.pack(side=tk.LEFT)
            tk.Label(info_frame, text=label_text, fg='#cccccc', bg='#2b2b2b',
                     font=('Arial', 8)).pack(anchor=tk.W)
            pct_label = tk.Label(info_frame, text="0%", fg='#888888',
                                 bg='#2b2b2b', font=('Arial', 9, 'bold'))
            pct_label.pack(anchor=tk.W)

            self._light_indicators[key] = (canvas, oval, pct_label)

    def _on_sun_angle_change(self, *_):
        """Persist sun-angle slider value to config."""
        angle = float(self.var_sun_angle.get())
        if "lighting" not in self.config:
            self.config["lighting"] = {}
        self.config["lighting"]["sun_angle_deg"] = angle

        # Derive state label for display
        if angle <= 45:
            state = "ECLIPSED"
        elif angle <= 135:
            state = "SIDE_LIT"
        else:
            state = "BACKLIT"
        self.sun_angle_value_label.config(text=f"{angle:.0f}°  ({state})")

        write_config_debounced(self.root, self.config)

    def _update_lighting_indicators(self):
        """Refresh the 8 light-indicator circles from the current render_dict."""
        light_state = {}
        if self.current_render_dict:
            light_state = self.current_render_dict.get('light_array_state', {})

        for key, (canvas, oval, pct_label) in self._light_indicators.items():
            pwm = light_state.get(key, 0.0)
            pct = int(round(pwm * 100))

            if pwm > 0.01:
                # Interpolate grey→yellow based on PWM
                r = int(60 + 195 * pwm)
                g = int(60 + 195 * pwm)
                b = int(60)
                fill = f'#{r:02x}{g:02x}{b:02x}'
                pct_label.config(text=f"{pct}%", fg='#ffdd44')
            else:
                fill = '#3a3a3a'
                pct_label.config(text="0%", fg='#888888')

            canvas.itemconfig(oval, fill=fill)

    def _create_summary_panel(self):
        """Create hazard summary display."""
        summary_group = ttk.LabelFrame(self.control_content, text="Current Hazards", padding=10)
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
        """Toggle pause state and control producer via pause_event."""
        self.paused = not self.paused
        
        # Update pause_event to control producer
        if self.pause_event:
            if self.paused:
                self.pause_event.set()  # Signal producer to pause
            else:
                self.pause_event.clear()  # Signal producer to resume
        
        if self.paused:
            self.pause_button.config(text="Resume")
            self.status_bar.config(text="Status: PAUSED (Producer & Consumer) | Press Resume to continue")
        else:
            self.pause_button.config(text="Pause")
            self.status_bar.config(text="Status: RUNNING")
    
    def _update_visualization(self, render_dict):
        """Update the matplotlib figure with new frame data."""
        try:
            # Clear current figure
            self.fig.clear()
            
            # Create new visualization
            import matplotlib.pyplot as plt
            ax = self.fig.add_subplot(111, projection='3d')
            
            # Plot ground points
            ground_size = render_dict.get('ground_point_size', 5)
            if len(render_dict['ground_points']) > 0:
                ax.scatter(
                    render_dict['ground_points'][:, 0],
                    render_dict['ground_points'][:, 1],
                    render_dict['ground_points'][:, 2],
                    c=render_dict['ground_colors'],
                    marker='o',
                    s=ground_size,
                    alpha=0.8,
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
                    label='Noise'
                )
            
            # Draw bounding boxes
            for bbox in render_dict['bounding_boxes']:
                self._draw_bbox(ax, bbox)

            # Draw sensor axes triad at the origin
            _draw_sensor_triad(ax, self.config)

            # Draw baseline ground plane as translucent blue surface
            plane_eq = render_dict.get('plane_equation', {})
            coeffs = plane_eq.get('coefficients', [0, 0, 1, 0])
            baseline_z = -coeffs[3] if coeffs[2] != 0 else None
            plane_color = render_dict.get('baseline_plane_color')
            if baseline_z is not None and plane_color is not None:
                import numpy as _np
                sensor = self.config.get('sensor', {})
                viz_cfg = self.config.get('visualization', {})
                axes_lim = viz_cfg.get('axes_limits', {})
                max_r = sensor.get('max_range_m', 30.0)
                x_lo = axes_lim.get('x_min', -max_r / 2)
                x_hi = axes_lim.get('x_max',  max_r / 2)
                y_lo = axes_lim.get('y_min', -max_r / 2)
                y_hi = axes_lim.get('y_max',  max_r / 2)
                xx, yy = _np.meshgrid([x_lo, x_hi], [y_lo, y_hi])
                zz = _np.full_like(xx, baseline_z)
                ax.plot_surface(xx, yy, zz,
                                color=plane_color, alpha=0.15,
                                edgecolor=plane_color, linewidth=0.5,
                                label='Baseline Plane')
            
            # Set labels based on view mode
            if self.view_mode == 'top_down':
                ax.set_xlabel('X Lateral (m)')
                ax.set_ylabel('Y Range (m)')
                ax.set_zlabel('Z Height (m)')
            elif self.view_mode == 'side_yz':
                ax.set_xlabel('X Lateral (m)')
                ax.set_ylabel('Y Range (m)')
                ax.set_zlabel('Z Height (m)')
            else:
                ax.set_xlabel('X Lateral (m)')
                ax.set_ylabel('Y Range (m)')
                ax.set_zlabel('Z Height (m)')
            
            summary = render_dict['hazard_summary']
            title = f"Frame {self.frames_displayed} | Hazards: {summary['total_hazards']}"
            ax.set_title(title, fontsize=12, fontweight='bold')
            
            # Add warning overlay if ground plane is unreliable
            if render_dict.get('reliability_warning', False):
                warning_text = "⚠ WARNING: Ground Plane Unreliable"
                ax.text2D(0.5, 0.95, warning_text, transform=ax.transAxes,
                         fontsize=11, fontweight='bold',
                         color='red', ha='center', va='top',
                         bbox=dict(boxstyle='round', facecolor='yellow', alpha=0.8, 
                                  edgecolor='red', linewidth=2))
            
            # Add warning overlay if no calibration baseline is loaded
            if render_dict.get('calibration_required', False):
                cal_text = "⚠ NO CALIBRATION BASELINE — run: python main.py --calibrate"
                ax.text2D(0.5, 0.02, cal_text, transform=ax.transAxes,
                         fontsize=10, fontweight='bold',
                         color='white', ha='center', va='bottom',
                         bbox=dict(boxstyle='round', facecolor='#cc3300', alpha=0.9,
                                  edgecolor='darkred', linewidth=2))
            
            ax.legend()
            ax.grid(True, alpha=0.3)
            
            # Set view based on view mode
            if self.view_mode == 'top_down':
                ax.view_init(elev=90, azim=-90)  # Looking straight down Z axis at XY plane
            elif self.view_mode == 'side_yz':
                ax.view_init(elev=0, azim=0)  # Looking along X axis at YZ plane
            else:  # perspective
                ax.view_init(elev=20, azim=45)
            
            # Use static axes from sensor config instead of auto-scaling to data
            self._set_axes_static(ax)
            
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

        # Draw label with track_id if available
        track_id = bbox.get('track_id')
        bbox_type = bbox.get('type', '')
        label = f"{bbox_type.upper()} #{track_id}" if track_id is not None else bbox_type.upper()
        if label:
            center = [(min_bound[i] + max_bound[i]) / 2 for i in range(3)]
            ax.text(center[0], center[1], center[2], label,
                    color=color, fontsize=8, fontweight='bold', ha='center')
    
    def _set_axes_static(self, ax):
        """Set fixed axes limits from sensor/visualization config.
        
        Uses the device specification (max_range_m, axes_limits) so the plot
        remains stable across frames instead of rescaling to each frame's data.
        """
        import math
        
        sensor = self.config.get('sensor', {})
        viz_cfg = self.config.get('visualization', {})
        axes_limits = viz_cfg.get('axes_limits', {})
        
        max_r = sensor.get('max_range_m', 30.0)
        ax.set_xlim(axes_limits.get('x_min', -max_r / 2),
                    axes_limits.get('x_max',  max_r / 2))
        ax.set_ylim(axes_limits.get('y_min', -max_r / 2),
                    axes_limits.get('y_max',  max_r / 2))
        ax.set_zlim(axes_limits.get('z_min', -5.0),
                    axes_limits.get('z_max',  5.0))
    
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

Craters: {summary.get('num_crater_hazards', int(summary['crater_detected']))}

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
            
            # Update uptime and queue size
            elapsed = time.time() - self.start_time
            if elapsed < 60:
                uptime_str = f"Uptime: {int(elapsed)}s"
            elif elapsed < 3600:
                uptime_str = f"Uptime: {int(elapsed/60)}m {int(elapsed%60)}s"
            else:
                uptime_str = f"Uptime: {int(elapsed/3600)}h {int((elapsed%3600)/60)}m"
            self.uptime_label.config(text=uptime_str)
            
            queue_size = self.render_queue.qsize()
            self.queue_label.config(text=f"Queue: {queue_size}")

            if self.stacker is not None and self.config.get("stack", {}).get("enabled", False):
                from pipeline.frame_stacker import WINDOW_SIZE
                buf = len(self.stacker.buffer)
                self.stacker_label.config(text=f"Stack: {buf}/{WINDOW_SIZE}")
            else:
                self.stacker_label.config(text="Stack: off")

            # Update calibration panel
            self._update_calibration_display()

            # Update recording panel
            self._update_recording_display()

            # Update lighting array indicators
            self._update_lighting_indicators()
            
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


def launch_streaming_gui(render_queue, config, initial_render_dict=None, pause_event=None, stacker=None, calibration_state=None, recording_state=None):
    """
    Launch streaming integrated GUI.
    
    Args:
        render_queue: Queue containing processed render_dict results
        config: Current configuration dictionary
        initial_render_dict: Optional initial frame to display
        pause_event: Optional threading.Event to control producer pause state
        stacker: Optional FrameStacker instance for buffer depth display
        calibration_state: Optional shared dict for baseline calibration control
        recording_state: Optional shared dict for recording control
    """
    gui = StreamingIntegratedGUI(render_queue, config, initial_render_dict, pause_event, stacker, calibration_state, recording_state)
    gui.run()


if __name__ == "__main__":
    print("This module should be imported and used via launch_streaming_gui()")
    print("Example:")
    print("  from interface.streaming_gui import launch_streaming_gui")
    print("  launch_streaming_gui(render_queue, config)")
