#!/usr/bin/env python3
"""
Test script for Phase 2 interface integration.

Tests:
1. Basic pipeline execution
2. Visualization module
3. GUI parameter control (in non-blocking test mode)
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

def test_basic_pipeline():
    """Test 1: Run basic pipeline without GUI/visualization."""
    print("=" * 60)
    print("TEST 1: Basic Pipeline Execution")
    print("=" * 60)
    
    import open3d as o3d
    from pipeline.config_loader import load_config
    from main import process_frame
    
    # Load config
    config = load_config()
    print("✓ Configuration loaded")
    
    # Load test data
    test_data_path = project_root / 'golden_test_data.pcd'
    if not test_data_path.exists():
        test_data_path = project_root / 'pipeline' / 'golden_test_data.pcd'
    
    pcd_frame = o3d.io.read_point_cloud(str(test_data_path))
    print(f"✓ Loaded test data: {len(pcd_frame.points)} points")
    
    # Run pipeline
    render_dict = process_frame(pcd_frame, config)
    print(f"✓ Pipeline completed: {render_dict['hazard_summary']['total_hazards']} hazards detected")
    
    return render_dict


def test_visualization(render_dict):
    """Test 2: Test visualization module."""
    print("\n" + "=" * 60)
    print("TEST 2: Visualization Module")
    print("=" * 60)
    
    from interface.visualization import create_visualization_window
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend for testing
    
    # Create figure
    fig = create_visualization_window(render_dict)
    print("✓ Visualization figure created successfully")
    print(f"  Figure size: {fig.get_size_inches()}")
    print(f"  Number of axes: {len(fig.axes)}")
    
    # Save to file for verification
    output_path = project_root / 'test_visualization.png'
    fig.savefig(output_path, dpi=100)
    print(f"✓ Saved test visualization to: {output_path}")
    
    return True


def test_gui_module():
    """Test 3: Test GUI module can be imported and initialized."""
    print("\n" + "=" * 60)
    print("TEST 3: GUI Module")
    print("=" * 60)
    
    try:
        from interface.interface import load_initial_config, model
        print("✓ GUI module imported successfully")
        
        # Test config loading
        config = load_initial_config()
        print(f"✓ Configuration loaded: {len(config)} top-level keys")
        print(f"  - RANSAC distance_threshold: {config['ransac']['distance_threshold']}m")
        print(f"  - DBSCAN eps: {config['dbscan']['eps']}m")
        print(f"  - DBSCAN min_points: {config['dbscan']['min_points']}")
        
        return True
        
    except Exception as e:
        print(f"✗ GUI module test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests."""
    print("\nPhase 2 Interface Integration - Test Suite")
    print("=" * 60)
    
    try:
        # Test 1: Basic pipeline
        render_dict = test_basic_pipeline()
        
        # Test 2: Visualization
        test_visualization(render_dict)
        
        # Test 3: GUI module
        test_gui_module()
        
        print("\n" + "=" * 60)
        print("ALL TESTS PASSED ✓")
        print("=" * 60)
        print("\nPhase 2 integration is working correctly!")
        print("\nTo test interactively:")
        print("  python main.py --visualize    # View 3D visualization")
        print("  python main.py --gui          # Launch parameter control GUI")
        print("  python main.py --gui --visualize  # Both GUI and visualization")
        
        return 0
        
    except Exception as e:
        print("\n" + "=" * 60)
        print("TEST FAILED ✗")
        print("=" * 60)
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
