"""
Configuration loader for the PointCloud processing pipeline.
Manages loading and initialization of Parameters.json from Defaults.json.

All spatial values are in meters (1.0 = 1 meter).
"""

import json
import shutil
import time
from pathlib import Path


# Default stack configuration (used if Parameters.json predates stacking support)
STACK_DEFAULTS = {
    "enabled": False,
    "window_size": 3,
    "prefilter_voxel_size": 0.05,
    "statistical_nb_neighbors": 20,
    "statistical_std_ratio": 2.0,
    "downsample_after_stack": False,
    "output_voxel_size": 0.05,
    "max_points": 200000,
    "apply_in_passthrough": False,
}


# Configuration file paths (relative to project root, not spatial-intelligence)
_PROJECT_ROOT = Path(__file__).parent.parent.parent  # spatial-intelligence/../ = project root
DEFAULTS_PATH = _PROJECT_ROOT / "Defaults.json"
PARAMETERS_PATH = _PROJECT_ROOT / "Parameters.json"


def _apply_stack_defaults(config: dict) -> dict:
    """Ensure a 'stack' section exists with default values."""
    merged = STACK_DEFAULTS.copy()
    if 'stack' in config and isinstance(config['stack'], dict):
        merged.update(config['stack'])
    config['stack'] = merged
    return config


def load_config(force_reset: bool = False) -> dict:
    """
    Load pipeline configuration from Parameters.json.
    
    Initializes Parameters.json from Defaults.json if missing or force_reset=True.
    This is the production mode behavior - preserves interface changes across restarts.
    
    All spatial values are in meters (1.0 = 1 meter) per TDC-86 spec:
    - sensor.height_m: 0.5m (sensor mounted height)
    - sensor.expected_ground_z_m: -0.5m (ground relative to sensor)
    - sensor.max_range_m: 30m (active mapping range)
    - thresholds.voxel_size: 0.04m (4cm grid resolution)
    - thresholds.min_hazard_size: 0.20m (minimum detectable hazard)
    - thresholds.slope_degrees: 35° (incline threshold)
    
    Args:
        force_reset: If True, reset Parameters.json from Defaults.json (default: False)
    
    Returns:
        dict: Configuration dictionary with 'sensor', 'ransac', 'dbscan', 'thresholds' sections
    
    Raises:
        FileNotFoundError: If Defaults.json is missing
    """
    # Check if Defaults.json exists
    if not DEFAULTS_PATH.exists():
        raise FileNotFoundError(f"Defaults.json not found at {DEFAULTS_PATH}")
    
    # Initialize Parameters.json if missing or force_reset requested
    if force_reset or not PARAMETERS_PATH.exists():
        if force_reset:
            print(f"Force reset: Copying {DEFAULTS_PATH} to {PARAMETERS_PATH}...")
        else:
            print(f"Parameters.json not found. Initializing from {DEFAULTS_PATH}...")
        
        shutil.copy(DEFAULTS_PATH, PARAMETERS_PATH)
        
        # Update timestamp
        with open(PARAMETERS_PATH, 'r') as f:
            config = json.load(f)
        config['updated_unix_s'] = time.time()
        with open(PARAMETERS_PATH, 'w') as f:
            json.dump(config, f, indent=2)
        
        print(f"✓ Parameters.json initialized from Defaults.json")
    else:
        print(f"Loading existing Parameters.json (preserving interface changes)...")
    
    # Load configuration
    with open(PARAMETERS_PATH, 'r') as f:
        config = json.load(f)
    
    # Apply stack defaults (for older Parameters.json files)
    _apply_stack_defaults(config)

    # Print configuration summary
    print("Configuration loaded (all spatial units in meters):")
    if 'sensor' in config:
        print(f"  Sensor height: {config['sensor']['height_m']}m, ground at Z={config['sensor']['expected_ground_z_m']}m")
        print(f"  Max range: {config['sensor']['max_range_m']}m")
    print(f"  Voxel size: {config['thresholds']['voxel_size']}m ({config['thresholds']['voxel_size']*100:.0f}cm)")
    print(f"  Min hazard size: {config['thresholds'].get('min_hazard_size', 0.20)}m")
    print(f"  Slope threshold: {config['thresholds']['slope_degrees']}°")
    print(f"  RANSAC distance_threshold: {config['ransac']['distance_threshold']}m")
    print(f"  DBSCAN eps: {config['dbscan']['eps']}m, min_points: {config['dbscan']['min_points']}")
    stack_cfg = config.get('stack', {})
    print(
        "  Stack: enabled={enabled}, window={window}, prefilter_voxel={voxel}m".format(
            enabled=stack_cfg.get('enabled', False),
            window=stack_cfg.get('window_size', STACK_DEFAULTS['window_size']),
            voxel=stack_cfg.get('prefilter_voxel_size', STACK_DEFAULTS['prefilter_voxel_size'])
        )
    )
    
    return config


def reload_config() -> dict:
    """
    Reload configuration from Parameters.json (for live parameter updates).
    
    Used in Phase 2 concurrent pipeline to pick up interface changes without restart.
    
    Returns:
        dict: Configuration dictionary
    
    Raises:
        FileNotFoundError: If Parameters.json is missing
    """
    if not PARAMETERS_PATH.exists():
        raise FileNotFoundError(
            f"Parameters.json not found at {PARAMETERS_PATH}. "
            "Run load_config() first to initialize."
        )
    
    with open(PARAMETERS_PATH, 'r') as f:
        return _apply_stack_defaults(json.load(f))


if __name__ == "__main__":
    # Test configuration loader
    print("Testing configuration loader...")
    print("=" * 60)
    
    config = load_config()
    
    print("\n" + "=" * 60)
    print("Full configuration:")
    print(json.dumps(config, indent=2))
