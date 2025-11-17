"""
Configuration loader for the PointCloud processing pipeline.
Manages loading and initialization of Parameters.json from Defaults.json.
"""

import json
import shutil
import time
from pathlib import Path


def load_config(force_reset=False):
    """
    Load pipeline configuration from Parameters.json.
    
    Initializes Parameters.json from Defaults.json if missing or force_reset=True.
    This is the production mode behavior - preserves interface changes across restarts.
    
    Args:
        force_reset: If True, reset Parameters.json from Defaults.json (default: False)
    
    Returns:
        dict: Configuration dictionary with 'ransac', 'dbscan', 'thresholds' sections
    
    Raises:
        FileNotFoundError: If Defaults.json is missing
    """
    # Paths relative to project root
    defaults_path = Path(__file__).parent.parent / 'Defaults.json'
    parameters_path = Path(__file__).parent.parent / 'Parameters.json'
    
    # Check if Defaults.json exists
    if not defaults_path.exists():
        raise FileNotFoundError(f"Defaults.json not found at {defaults_path}")
    
    # Initialize Parameters.json if missing or force_reset requested
    if force_reset or not parameters_path.exists():
        print(f"Initializing Parameters.json from Defaults.json...")
        shutil.copy(defaults_path, parameters_path)
        
        # Update timestamp
        with open(parameters_path, 'r') as f:
            config = json.load(f)
        config['updated_unix_s'] = time.time()
        with open(parameters_path, 'w') as f:
            json.dump(config, f, indent=2)
        print("✓ Parameters.json initialized")
    else:
        print("Loading existing Parameters.json (preserving interface changes)...")
    
    # Load configuration
    with open(parameters_path, 'r') as f:
        config = json.load(f)
    
    # Print configuration summary
    print("Configuration loaded:")
    print(f"  RANSAC distance_threshold: {config['ransac']['distance_threshold']}m")
    print(f"  DBSCAN eps: {config['dbscan']['eps']}m, min_points: {config['dbscan']['min_points']}")
    print(f"  Last updated: {config['updated_unix_s']}")
    
    return config


def reload_config():
    """
    Reload configuration from Parameters.json (for live parameter updates).
    
    Used in Phase 2 concurrent pipeline to pick up interface changes without restart.
    
    Returns:
        dict: Configuration dictionary
    
    Raises:
        FileNotFoundError: If Parameters.json is missing
    """
    parameters_path = Path(__file__).parent.parent / 'Parameters.json'
    
    if not parameters_path.exists():
        raise FileNotFoundError(
            f"Parameters.json not found. Call load_config() first to initialize."
        )
    
    with open(parameters_path, 'r') as f:
        config = json.load(f)
    
    return config

import json
import os
import shutil
import time
from pathlib import Path


# Configuration file paths (relative to project root)
DEFAULTS_PATH = Path(__file__).parent.parent / "Defaults.json"
PARAMETERS_PATH = Path(__file__).parent.parent / "Parameters.json"


def load_config(force_reset: bool = False) -> dict:
    """
    Load pipeline configuration from Parameters.json.
    
    On first run (or if Parameters.json doesn't exist), initializes it from Defaults.json.
    On subsequent runs, loads existing Parameters.json (preserving interface changes).
    
    Args:
        force_reset: If True, always reset Parameters.json from Defaults.json.
                    Useful for testing/debugging. Default: False (production mode).
    
    Returns:
        dict: Configuration dictionary with 'ransac', 'dbscan', 'thresholds', etc.
    
    Raises:
        FileNotFoundError: If Defaults.json doesn't exist.
    """
    
    # Check if Defaults.json exists
    if not DEFAULTS_PATH.exists():
        raise FileNotFoundError(
            f"Defaults.json not found at {DEFAULTS_PATH}. "
            "Cannot initialize configuration."
        )
    
    # Initialize Parameters.json from Defaults.json if needed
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
    
    # Load and return configuration
    with open(PARAMETERS_PATH, 'r') as f:
        config = json.load(f)
    
    print(f"Configuration loaded:")
    print(f"  RANSAC distance_threshold: {config['ransac']['distance_threshold']}m")
    print(f"  DBSCAN eps: {config['dbscan']['eps']}m, min_points: {config['dbscan']['min_points']}")
    print(f"  Last updated: {config.get('updated_unix_s', 'unknown')}")
    
    return config


def reload_config() -> dict:
    """
    Reload configuration from Parameters.json without initialization.
    
    Useful for picking up interface changes during pipeline execution.
    
    Returns:
        dict: Updated configuration dictionary.
    """
    if not PARAMETERS_PATH.exists():
        raise FileNotFoundError(
            f"Parameters.json not found at {PARAMETERS_PATH}. "
            "Run load_config() first to initialize."
        )
    
    with open(PARAMETERS_PATH, 'r') as f:
        return json.load(f)


if __name__ == "__main__":
    # Test configuration loader
    print("Testing configuration loader...")
    print("=" * 60)
    
    config = load_config()
    
    print("\n" + "=" * 60)
    print("Full configuration:")
    print(json.dumps(config, indent=2))
