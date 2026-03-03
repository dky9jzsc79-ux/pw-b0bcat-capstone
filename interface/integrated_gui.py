"""
Integrated GUI with embedded matplotlib visualization and parameter controls.

Combines 3D point cloud visualization with real-time parameter adjustment in a single window.
Resolves macOS framework conflicts by embedding matplotlib into Tkinter canvas.
"""

import json
import os
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from interface.visualization import create_visualization_figure


# ----------------------------
# Config / JSON output location
# ----------------------------
_PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_PATH = str(_PROJECT_ROOT / "Parameters.json")
DEFAULTS_PATH = str(_PROJECT_ROOT / "Defaults.json")

# -------------
# Debounce state
# -------------
_last_write_time = 0.0
_debounce_ms = 150
_pending_write_after_id = None


def atomic_write_json(path: str, data: dict):
    """
    Safely write JSON so readers never see a partial file.
    1) write to temp file
    2) fsync
    3) atomically replace target
    """
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_config_", dir=directory)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass
        raise


def write_config_debounced(root: tk.Tk, model: dict):
    """
    Debounced writer: schedules a JSON write slightly in the future so rapid slider drags
    don't pound the disk. If another change happens before the timer, we reschedule.
    """
    global _pending_write_after_id
    if _pending_write_after_id is not None:
        try:
            root.after_cancel(_pending_write_after_id)
        except Exception:
            pass
        _pending_write_after_id = None

    def _do_flush():
        global _pending_write_after_id
        _pending_write_after_id = None
        flush_config_to_disk(model)

    _pending_write_after_id = root.after(_debounce_ms, _do_flush)


def flush_config_to_disk(model: dict):
    """Immediate write of the current model to CONFIG_PATH."""
    model["updated_unix_s"] = time.time()
    if "interface" not in model:
        model["interface"] = {}
    atomic_write_json(CONFIG_PATH, model)
    # Trace: confirm write hit disk
    tracking = model.get('tracking', {})
    print(f"[CONFIG WRITE] Parameters.json flushed  "
          f"iou={tracking.get('iou_threshold','?')}  "
          f"alpha={tracking.get('ema_alpha','?')}  "
          f"dbscan.eps={model.get('dbscan',{}).get('eps','?')}  "
          f"t={model['updated_unix_s']:.2f}")


class IntegratedGUI:
    """
    Main integrated GUI window with embedded matplotlib visualization and parameter controls.
    """
    
    def __init__(self, render_dict, config):
        """
        Initialize the integrated GUI.
        
        Args:
            render_dict: Pipeline results to visualize
            config: Current configuration dictionary
        """
        self.render_dict = render_dict
        self.config = config
        self.root = tk.Tk()
        self.root.title("PointCloud Hazard Detection - Integrated Interface")
        
        # Configure style for touch-friendly sliders
        style = ttk.Style()
        style.configure('Thick.Horizontal.TScale', sliderlength=40, sliderrelief=tk.RAISED)
        
        # Set window size and make it resizable
        self.root.geometry("1200x700")
        self.root.minsize(800, 600)
        
        # Configure root grid weights for resizing
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        
        # Create main layout
        self._create_main_layout()
        
    def _create_main_layout(self):
        """Create the main split-pane layout."""
        # Create horizontal paned window (left=visualization, right=controls)
        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.grid(row=0, column=0, sticky="nsew")
        
        # Left panel: Visualization
        self.viz_frame = ttk.Frame(paned, relief=tk.SUNKEN)
        paned.add(self.viz_frame, weight=3)
        
        # Right panel: Controls
        self.control_frame = ttk.Frame(paned, relief=tk.RAISED)
        paned.add(self.control_frame, weight=1)

        # Wrap controls in a scrollable canvas so tall panels remain usable
        self.control_canvas = tk.Canvas(self.control_frame, highlightthickness=0)
        self.control_scrollbar = ttk.Scrollbar(
            self.control_frame,
            orient=tk.VERTICAL,
            command=self.control_canvas.yview,
        )
        self.control_canvas.configure(yscrollcommand=self.control_scrollbar.set)

        # Frame that actually holds the control widgets
        self.control_content = ttk.Frame(self.control_canvas, padding=10)
        self.control_content.bind(
            "<Configure>", lambda e: self.control_canvas.configure(scrollregion=self.control_canvas.bbox("all"))
        )
        self.control_canvas.create_window((0, 0), window=self.control_content, anchor="nw")

        # Enable mouse wheel scrolling when pointer is over the control column
        self.control_canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.control_canvas.bind_all("<Button-4>", self._on_mousewheel)  # Linux scroll up
        self.control_canvas.bind_all("<Button-5>", self._on_mousewheel)  # Linux scroll down

        # Keep canvas width in sync with available space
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
        # Windows / macOS report event.delta; Linux may use Button-4/5
        if hasattr(event, "delta") and event.delta:
            self.control_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        elif event.num == 4:  # Scroll up
            self.control_canvas.yview_scroll(-3, "units")
        elif event.num == 5:  # Scroll down
            self.control_canvas.yview_scroll(3, "units")
        
        # Populate panels
        self._create_visualization_panel()
        self._create_parameter_panel()
        self._create_summary_panel()
        
    def _create_visualization_panel(self):
        """Embed matplotlib 3D plot in Tkinter canvas."""
        # Create matplotlib figure (smaller size for embedding)
        self.fig = create_visualization_figure(self.render_dict, self.config, figsize=(8, 6))
        
        # Embed in Tkinter
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.viz_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        # Add navigation toolbar
        toolbar_frame = ttk.Frame(self.viz_frame)
        toolbar_frame.pack(side=tk.BOTTOM, fill=tk.X)
        toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame)
        toolbar.update()
        
    def _create_parameter_panel(self):
        """Create parameter control sliders."""
        param_frame = ttk.LabelFrame(self.control_content, text="Parameters", padding=10)
        param_frame.pack(fill=tk.BOTH, expand=False, pady=(0, 10))
        
        # Configure grid
        param_frame.columnconfigure(0, weight=1)
        
        # ---- Ground Plane (cm)
        ttk.Label(param_frame, text="Ground Plane (cm)", font=('TkDefaultFont', 10, 'bold')).grid(
            row=0, column=0, sticky="w", pady=(0, 2)
        )
        
        initial_ransac_cm = self.config.get("interface", {}).get(
            "ransac_distance_threshold_cm",
            self.config["ransac"]["distance_threshold"] * 100.0
        )
        self.var_ransac = tk.DoubleVar(value=initial_ransac_cm)
        
        ransac_scale = ttk.Scale(
            param_frame, from_=0.01, to=5.0, orient="horizontal",
            variable=self.var_ransac, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        ransac_scale.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        
        self.lbl_ransac = ttk.Label(param_frame, text=f"{self.var_ransac.get():.1f} cm")
        self.lbl_ransac.grid(row=2, column=0, sticky="w", pady=(0, 10))
        
        # ---- Clustering Radius (m)
        ttk.Label(param_frame, text="Clustering Radius (m)", font=('TkDefaultFont', 10, 'bold')).grid(
            row=3, column=0, sticky="w", pady=(0, 2)
        )
        
        initial_eps = self.config.get("interface", {}).get("dbscan", {}).get(
            "epsilon_m",
            self.config["dbscan"]["eps"]
        )
        self.var_eps = tk.DoubleVar(value=initial_eps)
        
        eps_scale = ttk.Scale(
            param_frame, from_=0.0001, to=0.05, orient="horizontal",
            variable=self.var_eps, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        eps_scale.grid(row=4, column=0, sticky="ew", pady=(0, 5))
        
        self.lbl_eps = ttk.Label(param_frame, text=f"{self.var_eps.get():.2f} m")
        self.lbl_eps.grid(row=5, column=0, sticky="w", pady=(0, 10))
        
        # ---- Clustering Min Points
        ttk.Label(param_frame, text="Clustering Min Points (pts)", font=('TkDefaultFont', 10, 'bold')).grid(
            row=6, column=0, sticky="w", pady=(0, 2)
        )
        
        initial_minpts = self.config.get("interface", {}).get("dbscan", {}).get(
            "min_points",
            self.config["dbscan"]["min_points"]
        )
        self.var_minpts = tk.IntVar(value=initial_minpts)
        
        minpts_scale = ttk.Scale(
            param_frame, from_=1, to=10, orient="horizontal",
            variable=self.var_minpts, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        minpts_scale.grid(row=7, column=0, sticky="ew", pady=(0, 5))
        
        self.lbl_minpts = ttk.Label(param_frame, text=f"{self.var_minpts.get()} pts")
        self.lbl_minpts.grid(row=8, column=0, sticky="w", pady=(0, 10))

        # ---- Tracking: IoU Threshold
        ttk.Label(param_frame, text="Tracking IoU Threshold", font=('TkDefaultFont', 10, 'bold')).grid(
            row=9, column=0, sticky="w", pady=(0, 2)
        )

        initial_iou = self.config.get("tracking", {}).get("iou_threshold", 0.3)
        self.var_iou = tk.DoubleVar(value=initial_iou)

        iou_scale = ttk.Scale(
            param_frame, from_=0.0, to=1.0, orient="horizontal",
            variable=self.var_iou, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        iou_scale.grid(row=10, column=0, sticky="ew", pady=(0, 5))

        self.lbl_iou = ttk.Label(param_frame, text=f"{self.var_iou.get():.2f}")
        self.lbl_iou.grid(row=11, column=0, sticky="w", pady=(0, 10))

        # ---- Tracking: EMA Alpha
        ttk.Label(param_frame, text="Tracking EMA Alpha", font=('TkDefaultFont', 10, 'bold')).grid(
            row=12, column=0, sticky="w", pady=(0, 2)
        )

        initial_alpha = self.config.get("tracking", {}).get("ema_alpha", 0.6)
        self.var_alpha = tk.DoubleVar(value=initial_alpha)

        alpha_scale = ttk.Scale(
            param_frame, from_=0.0, to=1.0, orient="horizontal",
            variable=self.var_alpha, command=self._on_parameter_change,
            style='Thick.Horizontal.TScale', length=300
        )
        alpha_scale.grid(row=13, column=0, sticky="ew", pady=(0, 5))

        self.lbl_alpha = ttk.Label(param_frame, text=f"{self.var_alpha.get():.2f}")
        self.lbl_alpha.grid(row=14, column=0, sticky="w", pady=(0, 10))
        
        # Status label
        self.lbl_status = ttk.Label(
            param_frame,
            text="Parameters saved to Parameters.json",
            foreground="green",
            font=('TkDefaultFont', 9)
        )
        self.lbl_status.grid(row=15, column=0, sticky="w", pady=(5, 0))
        
        # Info label
        info_label = ttk.Label(
            param_frame,
            text="Close window and re-run main.py\nto see updated results",
            foreground="gray",
            font=('TkDefaultFont', 8),
            justify=tk.LEFT
        )
        info_label.grid(row=16, column=0, sticky="w", pady=(5, 0))
        
    def _create_summary_panel(self):
        """Display hazard summary information."""
        summary_frame = ttk.LabelFrame(self.control_content, text="Hazard Summary", padding=10)
        summary_frame.pack(fill=tk.BOTH, expand=True)
        
        # Configure grid
        summary_frame.columnconfigure(0, weight=1)
        
        # Extract hazard summary data
        hs = self.render_dict['hazard_summary']
        slope_status = 'HAZARDOUS' if hs['slope_hazard'] else 'SAFE'
        slope_angle = hs['slope_angle_deg']
        num_craters = hs.get('num_crater_hazards', int(hs['crater_detected']))
        num_rocks = hs['num_rock_hazards']
        total_hazards = hs['total_hazards']
        
        # Total hazards
        ttk.Label(
            summary_frame,
            text=f"Total Hazards: {total_hazards}",
            font=('TkDefaultFont', 12, 'bold')
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))
        
        # Slope status
        slope_color = 'red' if hs['slope_hazard'] else 'green'
        ttk.Label(
            summary_frame,
            text=f"• Slope: {slope_status}",
            font=('TkDefaultFont', 10)
        ).grid(row=1, column=0, sticky="w", pady=2)
        
        ttk.Label(
            summary_frame,
            text=f"  ({slope_angle:.1f}°)",
            foreground=slope_color,
            font=('TkDefaultFont', 9)
        ).grid(row=2, column=0, sticky="w", pady=(0, 5))
        
        # Craters
        ttk.Label(
            summary_frame,
            text=f"• Craters: {num_craters}",
            font=('TkDefaultFont', 10)
        ).grid(row=3, column=0, sticky="w", pady=2)
        
        if num_craters > 0:
            max_depth = hs.get('max_crater_depth_m', 0.0)
            ttk.Label(
                summary_frame,
                text=f"  (max depth: {max_depth:.3f} m)",
                foreground='orange',
                font=('TkDefaultFont', 9)
            ).grid(row=4, column=0, sticky="w", pady=(0, 5))
        else:
            ttk.Label(
                summary_frame,
                text="  (none detected)",
                foreground='gray',
                font=('TkDefaultFont', 9)
            ).grid(row=4, column=0, sticky="w", pady=(0, 5))
        
        # Rocks
        ttk.Label(
            summary_frame,
            text=f"• Rocks: {num_rocks}",
            font=('TkDefaultFont', 10)
        ).grid(row=5, column=0, sticky="w", pady=2)
        
        if num_rocks > 0:
            ttk.Label(
                summary_frame,
                text=f"  (above-ground obstacles)",
                foreground='red',
                font=('TkDefaultFont', 9)
            ).grid(row=6, column=0, sticky="w", pady=(0, 5))
        else:
            ttk.Label(
                summary_frame,
                text="  (none detected)",
                foreground='gray',
                font=('TkDefaultFont', 9)
            ).grid(row=6, column=0, sticky="w", pady=(0, 5))
        
    def _on_parameter_change(self, *_):
        """Handle parameter slider changes."""
        # Get current slider values
        ransac_cm = float(self.var_ransac.get())
        eps_m = float(self.var_eps.get())
        min_pts = int(self.var_minpts.get())
        iou_thresh = float(self.var_iou.get())
        ema_alpha = float(self.var_alpha.get())
        
        # Update interface section (UI state)
        if "interface" not in self.config:
            self.config["interface"] = {}
        if "dbscan" not in self.config["interface"]:
            self.config["interface"]["dbscan"] = {}
        
        self.config["interface"]["ransac_distance_threshold_cm"] = ransac_cm
        self.config["interface"]["dbscan"]["epsilon_m"] = eps_m
        self.config["interface"]["dbscan"]["min_points"] = min_pts
        
        # Update pipeline section (actual values pipeline reads)
        self.config["ransac"]["distance_threshold"] = ransac_cm / 100.0  # Convert to meters
        self.config["dbscan"]["eps"] = eps_m
        self.config["dbscan"]["min_points"] = min_pts

        # Update tracking section
        if "tracking" not in self.config:
            self.config["tracking"] = {}
        self.config["tracking"]["iou_threshold"] = iou_thresh
        self.config["tracking"]["ema_alpha"] = ema_alpha
        
        # Update display labels
        self.lbl_ransac.config(text=f"{ransac_cm:.1f} cm")
        self.lbl_eps.config(text=f"{eps_m:.2f} m")
        self.lbl_minpts.config(text=f"{min_pts} pts")
        self.lbl_iou.config(text=f"{iou_thresh:.2f}")
        self.lbl_alpha.config(text=f"{ema_alpha:.2f}")
        
        # Debounced write
        write_config_debounced(self.root, self.config)
        
        # Update status label
        self.lbl_status.config(text="Parameters updated", foreground="orange")
        self.root.after(400, lambda: self.lbl_status.config(
            text="Parameters saved to Parameters.json",
            foreground="green"
        ))
        
    def run(self):
        """Start the Tkinter main loop."""
        self.root.mainloop()


def launch_integrated_gui(render_dict, config):
    """
    Launch the integrated GUI window.
    
    Args:
        render_dict: Pipeline results to visualize
        config: Configuration dictionary
    """
    app = IntegratedGUI(render_dict, config)
    app.run()


if __name__ == "__main__":
    print("This module is meant to be imported, not run directly.")
    print("Use: from interface.integrated_gui import launch_integrated_gui")
