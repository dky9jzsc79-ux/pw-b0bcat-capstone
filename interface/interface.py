import json
import os
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont
from pathlib import Path

# ----------------------------
# Config / JSON output location
# ----------------------------
# Use absolute paths relative to project root (one level up from interface/)
_PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_PATH = str(_PROJECT_ROOT / "Parameters.json")

# -------------
# Debounce state
# -------------
_last_write_time = 0.0
_debounce_ms = 150  # delay writes so we don't spam the disk
_pending_write_after_id = None

# ----------------------
# Configuration paths
# ----------------------
DEFAULTS_PATH = str(_PROJECT_ROOT / "Defaults.json")

# ----------------------
# Shared in-memory model
# ----------------------
def load_initial_config():
    """
    Load configuration from Parameters.json.
    If Parameters.json doesn't exist, initialize it from Defaults.json.
    """
    if not os.path.exists(CONFIG_PATH):
        print(f"Parameters.json not found. Initializing from {DEFAULTS_PATH}...")
        if not os.path.exists(DEFAULTS_PATH):
            raise FileNotFoundError(f"{DEFAULTS_PATH} not found. Cannot initialize configuration.")
        
        # Copy defaults to parameters
        import shutil
        shutil.copy(DEFAULTS_PATH, CONFIG_PATH)
        print(f"✓ Parameters.json initialized from {DEFAULTS_PATH}")
    
    # Load existing Parameters.json
    with open(CONFIG_PATH, 'r') as f:
        return json.load(f)

# Initialize model from Parameters.json (or create from Defaults.json if missing)
model = load_initial_config()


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
        # best-effort cleanup if anything goes wrong
        try:
            os.unlink(tmp_path)
        except Exception:
            pass
        raise


def write_config_debounced(root: tk.Tk):
    """
    Debounced writer: schedules a JSON write slightly in the future so rapid slider drags
    don't pound the disk. If another change happens before the timer, we reschedule.
    Safely cancels previous timer and clears the stored id when it fires.
    """
    global _pending_write_after_id
    if _pending_write_after_id is not None:
        try:
            root.after_cancel(_pending_write_after_id)
        except Exception:
            # If the callback already fired, ignore cancellation errors
            pass
        _pending_write_after_id = None

    def _do_flush():
        global _pending_write_after_id
        _pending_write_after_id = None
        flush_config_to_disk()

    _pending_write_after_id = root.after(_debounce_ms, _do_flush)


def flush_config_to_disk():
    """Immediate write of the current model to CONFIG_PATH."""
    model["updated_unix_s"] = time.time()
    # Ensure interface section exists and is updated
    if "interface" not in model:
        model["interface"] = {}
    atomic_write_json(CONFIG_PATH, model)


class SliderUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Parameter Tuning → JSON")

        # Make window resizable and content stretch
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)

        main = ttk.Frame(root, padding=12)
        main.grid(row=0, column=0, sticky="nsew")
        main.columnconfigure(0, weight=1)

        # ---- RANSAC Distance Threshold (cm)
        ttk.Label(main, text="RANSAC Distance Threshold (cm)").grid(row=0, column=0, sticky="w")
        # Initialize from loaded config, converting meters to cm
        initial_ransac_cm = model.get("interface", {}).get("ransac_distance_threshold_cm", 
                                                            model["ransac"]["distance_threshold"] * 100.0)
        self.var_ransac = tk.DoubleVar(value=initial_ransac_cm)
        ransac = ttk.Scale(
            main, from_=1.0, to=100.0, orient="horizontal",
            variable=self.var_ransac, command=self._on_change
        )
        ransac.grid(row=1, column=0, sticky="ew")
        self.lbl_ransac = ttk.Label(main, text=f"{self.var_ransac.get():.1f} cm")
        self.lbl_ransac.grid(row=2, column=0, sticky="w", pady=(0,8))

        # ---- DBSCAN epsilon (m)
        ttk.Label(main, text="DBSCAN ε (epsilon radius, m)").grid(row=3, column=0, sticky="w")
        initial_eps = model.get("interface", {}).get("dbscan", {}).get("epsilon_m", 
                                                                        model["dbscan"]["eps"])
        self.var_eps = tk.DoubleVar(value=initial_eps)
        eps = ttk.Scale(
            main, from_=0.05, to=2.0, orient="horizontal",
            variable=self.var_eps, command=self._on_change
        )
        eps.grid(row=4, column=0, sticky="ew")
        self.lbl_eps = ttk.Label(main, text=f"{self.var_eps.get():.2f} m")
        self.lbl_eps.grid(row=5, column=0, sticky="w", pady=(0,8))

        # ---- DBSCAN min points
        ttk.Label(main, text="DBSCAN Min Points").grid(row=6, column=0, sticky="w")
        initial_minpts = model.get("interface", {}).get("dbscan", {}).get("min_points", 
                                                                          model["dbscan"]["min_points"])
        self.var_minpts = tk.IntVar(value=initial_minpts)
        minpts = ttk.Scale(
            main, from_=1, to=20, orient="horizontal",
            variable=self.var_minpts, command=self._on_change
        )
        minpts.grid(row=7, column=0, sticky="ew")
        self.lbl_minpts = ttk.Label(main, text=f"{self.var_minpts.get()} pts")
        self.lbl_minpts.grid(row=8, column=0, sticky="w", pady=(0,8))

        # Status line
        self.lbl_status = ttk.Label(main, text=f"Writing to {CONFIG_PATH}", foreground="green")
        self.lbl_status.grid(row=9, column=0, sticky="w", pady=(6,0))

        # First write so the file exists immediately
        flush_config_to_disk()

    def _on_change(self, *_):
        """Update the in-memory model and schedule a debounced JSON write."""
        # Pull slider values
        ransac_cm = float(self.var_ransac.get())
        eps_m = float(self.var_eps.get())
        min_pts = int(self.var_minpts.get())
        
        # Update interface section (UI display values) - ensure nested structure exists
        if "interface" not in model:
            model["interface"] = {}
        if "dbscan" not in model["interface"]:
            model["interface"]["dbscan"] = {}
            
        model["interface"]["ransac_distance_threshold_cm"] = ransac_cm
        model["interface"]["dbscan"]["epsilon_m"] = eps_m
        model["interface"]["dbscan"]["min_points"] = min_pts
        
        # CRITICAL: Update pipeline section (values pipeline actually reads)
        model["ransac"]["distance_threshold"] = ransac_cm / 100.0  # Convert cm to meters
        model["dbscan"]["eps"] = eps_m
        model["dbscan"]["min_points"] = min_pts

        # Update numeric labels
        self.lbl_ransac.config(text=f"{ransac_cm:.1f} cm")
        self.lbl_eps.config(text=f"{eps_m:.2f} m")
        self.lbl_minpts.config(text=f"{min_pts} pts")

        # Debounced write
        write_config_debounced(self.root)
        # Brief user feedback
        self.lbl_status.config(text=f"Updated {CONFIG_PATH}", foreground="orange")
        # Flip back to green after a short delay
        self.root.after(400, lambda: self.lbl_status.config(text=f"Writing to {CONFIG_PATH}", foreground="green"))


def main():
    root = tk.Tk()
    
    # Bump Tk default fonts used by ttk (Option #1)
    default_font = tkfont.nametofont("TkDefaultFont")
    text_font = tkfont.nametofont("TkTextFont")
    heading_font = tkfont.nametofont("TkHeadingFont")
    for f in (default_font, text_font, heading_font):
        f.configure(size=20)  # Adjust size to preference
    # Optional: minimum size so it looks decent on laptops
    root.minsize(520, 300)
    SliderUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
