#!/usr/bin/env python3
"""
Main pipeline orchestrator for PointCloud hazard detection.

Phase 1: Sequential execution of all 6 pipeline stages.
Phase 2: Interface integration with GUI parameter control and 3D visualization.
Phase 3 (future): Add threading for parallel Stages 3 & 4.
"""

import argparse
import open3d as o3d
from pathlib import Path

# Import pipeline modules
from pipeline.config_loader import load_config
from pipeline.ground_plane import segment_and_filter, GroundPlaneReliabilityError
from pipeline.hazard_detection import detect_positive_hazards, detect_negative_hazards
from pipeline.classification import classify_hazards
from pipeline.rendering import generate_render_dict


def process_frame(pcd_frame, config):
    """
    Execute full sequential pipeline for one PointCloud frame.
    
    Pipeline stages:
        1 & 2: Ground plane segmentation + pre-cluster filtering
        3: Positive hazard detection (DBSCAN clustering)
        4: Negative hazard detection (hybrid depth map)
        5: Hazard classification (slope, rocks, craters)
        6: Render dictionary generation
    
    Args:
        pcd_frame: Open3D PointCloud object containing the frame to process
        config: Configuration dictionary from load_config()
    
    Returns:
        dict: render_dict with all visualization data and hazard metadata
        
    Raises:
        GroundPlaneReliabilityError: If ground plane segmentation fails reliability check
    """
    
    print("\n" + "="*60)
    print("STARTING PIPELINE EXECUTION")
    print("="*60)
    
    # Stage 1 & 2: Ground plane segmentation and pre-cluster filtering
    ground_PC, positive_PC, negative_PC, plane_eq = segment_and_filter(pcd_frame, config)
    
    # Stage 3: Positive hazard detection (DBSCAN clustering)
    cluster_list, noise_PC = detect_positive_hazards(positive_PC, config)
    
    # Stage 4: Negative hazard detection (hybrid depth map)
    depth_map, grid_meta = detect_negative_hazards(ground_PC, negative_PC, plane_eq, config)
    
    # Stage 5: Hazard classification
    bbox_list, hazard_summary = classify_hazards(cluster_list, depth_map, plane_eq, grid_meta, config)
    
    # Stage 6: Render dictionary generation
    render_dict = generate_render_dict(ground_PC, noise_PC, bbox_list, hazard_summary, plane_eq)
    
    print("\n" + "="*60)
    print("PIPELINE EXECUTION COMPLETE")
    print("="*60)
    
    return render_dict


def main():
    """
    Main entry point for the pipeline.
    
    Loads configuration, reads test data, executes pipeline, and displays results.
    Optionally launches GUI parameter control and/or 3D visualization.
    """
    
    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description='PointCloud Hazard Detection Pipeline',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                     # Run pipeline with console output only
  python main.py --visualize         # Run pipeline and show 3D visualization
  python main.py --gui               # Run pipeline and launch parameter GUI
  python main.py --integrated        # Run pipeline with integrated GUI (recommended)
  python main.py --gui --visualize   # Run pipeline with both GUI and visualization (legacy)
        """
    )
    parser.add_argument(
        '--gui',
        action='store_true',
        help='Launch GUI parameter control window (updates Parameters.json in real-time)'
    )
    parser.add_argument(
        '--visualize',
        action='store_true',
        help='Display 3D visualization of pipeline results'
    )
    parser.add_argument(
        '--integrated',
        action='store_true',
        help='Launch integrated GUI with embedded visualization and parameter controls (Phase 2.5)'
    )
    
    args = parser.parse_args()
    
    print("PointCloud Hazard Detection Pipeline - Phase 2 (Interface Integration)")
    print("="*60)
    
    # Load configuration (initializes Parameters.json from Defaults.json if missing)
    print("\nLoading configuration...")
    config = load_config()
    print("✓ Configuration loaded")
    
    # Load test data
    print("\nLoading test data...")
    test_data_path = Path(__file__).parent / 'golden_test_data.pcd'
    
    if not test_data_path.exists():
        # Try alternate location (pipeline subdirectory)
        test_data_path = Path(__file__).parent / 'pipeline' / 'golden_test_data.pcd'
    
    if not test_data_path.exists():
        print(f"❌ ERROR: Test data not found at {test_data_path}")
        print("Please ensure golden_test_data.pcd exists in the project directory.")
        return 1
    
    pcd_frame = o3d.io.read_point_cloud(str(test_data_path))
    print(f"✓ Loaded PointCloud with {len(pcd_frame.points)} points from {test_data_path.name}")
    
    # Execute pipeline first (GUI mode will run pipeline, then launch GUI)
    try:
        render_dict = process_frame(pcd_frame, config)
        
        # Display summary
        print("\n" + "="*60)
        print("PIPELINE RESULTS SUMMARY")
        print("="*60)
        print(f"Total hazards detected: {render_dict['hazard_summary']['total_hazards']}")
        print(f"  - Slope hazards: {int(render_dict['hazard_summary']['slope_hazard'])} "
              f"({render_dict['hazard_summary']['slope_angle_deg']:.1f}°)")
        print(f"  - Crater hazards: {int(render_dict['hazard_summary']['crater_detected'])}")
        print(f"  - Rock hazards: {render_dict['hazard_summary']['num_rock_hazards']}")
        print(f"\nRender dictionary ready with:")
        print(f"  - {len(render_dict['ground_points'])} ground points")
        print(f"  - {len(render_dict['noise_points'])} noise points")
        print(f"  - {len(render_dict['bounding_boxes'])} bounding boxes")
        print("\n✓ Pipeline execution successful!")
        
        # Launch integrated GUI if requested (Phase 2.5)
        if args.integrated:
            print("\n" + "="*60)
            print("Launching integrated GUI (Phase 2.5)...")
            print("="*60)
            print("Features:")
            print("  • 3D visualization with interactive controls")
            print("  • Real-time parameter adjustment")
            print("  • Hazard summary display")
            print("  • Close window and re-run main.py to see updated results")
            print("="*60)
            try:
                from interface.integrated_gui import launch_integrated_gui
                launch_integrated_gui(render_dict, config)
                print("\n✓ Integrated GUI closed")
            except ImportError as e:
                print(f"⚠ Warning: Could not launch integrated GUI: {e}")
                print("  Make sure matplotlib and tkinter are installed.")
            except Exception as e:
                print(f"⚠ Warning: Integrated GUI error: {e}")
                import traceback
                traceback.print_exc()
            return 0
        
        # Check for incompatible options on macOS
        if args.visualize and args.gui:
            print("\n" + "="*60)
            print("⚠ WARNING: --gui and --visualize together may be unstable on macOS")
            print("="*60)
            print("\nRecommended workflows:")
            print("  1. View results first:  python main.py --visualize")
            print("  2. Adjust parameters:   python main.py --gui")
            print("  3. Re-run with new parameters")
            print("\nContinuing with visualization only...")
            print("(Run separately with --gui to adjust parameters)")
            args.gui = False  # Disable GUI when both requested
        
        # Launch 3D visualization if requested
        if args.visualize:
            print("\nLaunching 3D visualization...")
            try:
                from interface.visualization import launch_visualization
                launch_visualization(render_dict, config)
                print("✓ Visualization window closed")
            except ImportError as e:
                print(f"⚠ Warning: Could not launch visualization: {e}")
                print("  Make sure matplotlib is installed.")
            except Exception as e:
                print(f"⚠ Warning: Visualization error: {e}")
        
        # Launch GUI on main thread if requested (macOS requirement)
        # Note: GUI must run on main thread on macOS, so this blocks until GUI closes
        if args.gui:
            print("\n" + "="*60)
            print("Launching parameter control GUI on main thread...")
            print("Modify parameters in GUI window (changes saved to Parameters.json)")
            print("Close GUI window to exit.")
            print("="*60)
            try:
                from interface.interface import main as gui_main
                gui_main()  # Blocks until GUI window is closed
                print("\n✓ Parameter GUI closed")
            except ImportError as e:
                print(f"⚠ Warning: Could not launch GUI: {e}")
            except KeyboardInterrupt:
                print("\n\nShutdown requested... exiting")
        
        return 0
        
    except GroundPlaneReliabilityError as e:
        print(f"\n❌ Pipeline aborted: {e}")
        print("Frame skipped due to unreliable ground plane segmentation.")
        return 1
    
    except Exception as e:
        print(f"\n❌ Pipeline error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
