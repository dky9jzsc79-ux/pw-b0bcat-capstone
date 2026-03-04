#!/usr/bin/env python3
"""
Main pipeline orchestrator for PointCloud hazard detection.

Supports:
1. Sequential execution of all pipeline stages.
2. Interface integration with GUI parameter control and 3D visualization.
3. Threading, parallel execution, and continuous streaming mode.
"""

import argparse
import sys
import traceback
from pathlib import Path

# Add spatial-intelligence to Python path for pipeline imports
_PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(_PROJECT_ROOT / "spatial-intelligence"))

import open3d as o3d

# Import pipeline modules
from pipeline.config_loader import load_config
from pipeline.manager import process_frame, process_frame_dbscan_only
from pipeline.runners import run_continuous_mode, run_continuous_mode_with_gui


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
  # Single-frame modes
  python main.py                     # Run pipeline with console output only
  python main.py --visualize         # Run pipeline and show 3D visualization
  python main.py --gui               # Run pipeline and launch parameter GUI
  python main.py --integrated        # Run pipeline with integrated GUI (recommended)
  
  # Continuous streaming mode
  python main.py --continuous --frames 100    # Process 100 frames at 4Hz (console)
  python main.py --continuous --rate 10       # Process at 10Hz (stress test)
  
  # Streaming with real-time GUI - Infinite Mode!
  python main.py --continuous-gui --infinite --rate 4.0    # Run forever with live visualization
  python main.py --continuous-gui --frames 0 --rate 4.0    # Alternative: --frames 0 = infinite
  python main.py --continuous-gui --frames 50 --rate 4.0   # Limited run with live visualization
  python main.py --continuous-gui --infinite --rate 10.0   # High-speed infinite mode
  
  # Live UART radar mode (requires IWR6843 hardware)
  python main.py --continuous --live                        # Live radar, console only
  python main.py --continuous-gui --live --infinite          # Live radar with GUI, run forever
  python main.py --continuous-gui --live --config my.cfg    # Custom radar config
  python main.py --continuous-gui --live --cli-port /dev/ttyACM0 --data-port /dev/ttyACM1

  # CSV replay mode - replay a captured radar log as live data
  python main.py --continuous-gui --replay data-link/radar_log_20260204_121407.csv --infinite
  python main.py --continuous-gui --replay data-link/radar_log_20260204_121407.csv --replay-loop --infinite
  python main.py --continuous-gui --replay data-link/radar_log_20260204_121407.csv --replay-speed 2.0
  python main.py --continuous     --replay data-link/radar_log_20260204_121407.csv --frames 50

  # Passthrough mode - render raw frames without pipeline processing
  python main.py --continuous-gui --passthrough --infinite   # Passthrough with GUI, run forever
  python main.py --continuous --passthrough --frames 50      # Passthrough console, 50 frames
  python main.py --continuous-gui --live --passthrough        # Live radar passthrough with GUI

  # DBSCAN-only mode - skip ground plane & negative hazard detection
  python main.py --dbscan-only                                # Single-frame DBSCAN-only
  python main.py --continuous-gui --dbscan-only --infinite     # Streaming DBSCAN-only with GUI
  python main.py --continuous --dbscan-only --frames 50        # Console DBSCAN-only, 50 frames
  python main.py --continuous-gui --live --dbscan-only         # Live radar DBSCAN-only with GUI

  # Test landscape visualizer - View generated test scenes
  python main.py --test-viz                         # Launch with default 'mixed' scene
  python main.py --test-viz --scene flat            # Start with flat ground scene
  python main.py --test-viz --scene crater          # Start with crater scene
  python main.py --test-viz --auto-cycle            # Auto-cycle through all scenes
  python main.py --test-viz --scene rock --auto-cycle   # Start from rock, then cycle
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
        help='Launch integrated GUI with embedded visualization and parameter controls'
    )
    parser.add_argument(
        '--continuous',
        action='store_true',
        help='Run in continuous streaming mode with producer/consumer pattern'
    )
    parser.add_argument(
        '--continuous-gui',
        action='store_true',
        help='Run continuous streaming with real-time GUI visualization'
    )
    parser.add_argument(
        '--frames',
        type=int,
        default=100,
        help='Maximum frames to process in continuous mode (default: 100, 0=infinite)'
    )
    parser.add_argument(
        '--infinite',
        action='store_true',
        help='Run continuous mode infinitely until stopped (same as --frames 0)'
    )
    parser.add_argument(
        '--rate',
        type=float,
        default=4.0,
        help='Target frame rate for continuous mode in Hz (default: 4.0)'
    )
    parser.add_argument(
        '--sequential',
        action='store_true',
        help='Disable parallel execution (use sequential Stages 3 & 4)'
    )
    parser.add_argument(
        '--test-viz',
        action='store_true',
        help='Launch test visualizer GUI to view generated test landscapes'
    )
    parser.add_argument(
        '--scene',
        type=str,
        default='mixed',
        choices=['flat', 'rock', 'crater', 'mixed', 'slope', 'noise'],
        help='Initial scene type for test visualizer (default: mixed)'
    )
    parser.add_argument(
        '--auto-cycle',
        action='store_true',
        help='Start test visualizer in auto-cycle mode'
    )
    parser.add_argument(
        '--live',
        action='store_true',
        help='Use live UART radar data instead of simulated .pcd frames (requires --continuous or --continuous-gui)'
    )
    parser.add_argument(
        '--passthrough',
        action='store_true',
        help='Render raw PointCloud frames from the data-link producer, bypassing all spatial-intelligence processing'
    )
    parser.add_argument(
        '--dbscan-only',
        action='store_true',
        help='Skip ground plane segmentation and negative hazard detection; run only coordinate transform, DBSCAN clustering, and rendering'
    )
    parser.add_argument(
        '--config',
        type=str,
        default=None,
        help='Path to radar sensor config file for --live mode (default: data-link default)'
    )
    parser.add_argument(
        '--cli-port',
        type=str,
        default='/dev/ttyACM0',
        help='CLI serial port for --live mode (default: /dev/ttyACM0)'
    )
    parser.add_argument(
        '--data-port',
        type=str,
        default='/dev/ttyACM1',
        help='Data serial port for --live mode (default: /dev/ttyACM1)'
    )
    parser.add_argument(
        '--log',
        action='store_true',
        help='Enable CSV logging of detected objects in --live mode'
    )
    parser.add_argument(
        '--csv-dir',
        type=str,
        default=None,
        help='Directory to save CSV log files in --live mode (default: current directory, requires --live --log)'
    )
    parser.add_argument(
        '--replay',
        type=str,
        default=None,
        metavar='CSV_PATH',
        help='Replay a radar log CSV as live PointCloud frames (requires --continuous or --continuous-gui)'
    )
    parser.add_argument(
        '--replay-speed',
        type=float,
        default=1.0,
        help='Replay speed multiplier for --replay mode (default: 1.0 = real-time, 2.0 = double speed)'
    )
    parser.add_argument(
        '--replay-loop',
        action='store_true',
        help='Loop the CSV replay indefinitely (use with --continuous-gui --infinite)'
    )
    parser.add_argument(
        '--calibrate',
        action='store_true',
        help='Capture frames and build a calibration baseline for differential analysis, then exit'
    )
    parser.add_argument(
        '--calibration-frames',
        type=int,
        default=None,
        help='Number of frames to capture for calibration (default: from config differential.calibration_frames)'
    )
    
    args = parser.parse_args()
    
    # Validate --live flag usage
    if args.live and not (args.continuous or args.continuous_gui):
        print("❌ ERROR: --live requires --continuous or --continuous-gui")
        return 1

    # Validate --replay flag usage
    if args.replay and not (args.continuous or args.continuous_gui):
        print("❌ ERROR: --replay requires --continuous or --continuous-gui")
        return 1

    if args.live and args.replay:
        print("❌ ERROR: --live and --replay are mutually exclusive")
        return 1

    # Validate --passthrough flag usage
    if args.passthrough and not (args.continuous or args.continuous_gui):
        print("❌ ERROR: --passthrough requires --continuous or --continuous-gui")
        return 1

    # Validate --dbscan-only flag usage
    if args.dbscan_only and args.passthrough:
        print("❌ ERROR: --dbscan-only and --passthrough are mutually exclusive")
        return 1

    # Build live producer if requested
    live_producer = None
    if args.live:
        try:
            sys.path.insert(0, str(_PROJECT_ROOT / "data-link"))
            from read_tlv_terminal import UartFrameProducer
            config_file = args.config or str(
                _PROJECT_ROOT / "data-link"
                / "profile_2026_01_24T01_43_13_860.cfg"
            )
            live_producer = UartFrameProducer(
                config_file=config_file,
                cli_port=args.cli_port,
                data_port=args.data_port,
                csv_dir=args.csv_dir if args.log else None,
            )
            print(f"✓ Live UART producer configured (config={config_file})")
            if args.log:
                csv_dest = args.csv_dir or "current directory"
                print(f"✓ CSV logging enabled → {csv_dest}")
        except ImportError as e:
            print(f"❌ ERROR: Could not import UartFrameProducer: {e}")
            return 1

    # Build CSV replay producer if requested
    if args.replay:
        try:
            sys.path.insert(0, str(_PROJECT_ROOT / "data-link"))
            from csv_frame_producer import CsvFrameProducer
            replay_loop = args.replay_loop or (args.infinite or args.frames == 0)
            live_producer = CsvFrameProducer(
                csv_path=args.replay,
                frame_rate=args.rate,
                replay_speed=args.replay_speed,
                loop=replay_loop,
            )
            print(f"✓ CSV replay producer configured ({args.replay})")
        except (ImportError, FileNotFoundError, ValueError) as e:
            print(f"❌ ERROR: Could not create CsvFrameProducer: {e}")
            return 1

    print("PointCloud Hazard Detection Pipeline")
    print("="*60)

    # ---- Calibration mode ------------------------------------------------
    if args.calibrate:
        try:
            import datetime
            from pipeline.config_loader import load_config as _load_cfg
            from pipeline.coordinate_transform import radar_to_world

            config = _load_cfg()
            diff_cfg = config.get('differential', {})
            n_frames = args.calibration_frames or diff_cfg.get('calibration_frames', 10)
            print(f"\n[Calibrate] Capturing {n_frames} frames for baseline...")

            # Determine data source (live, replay, or simulated)
            if live_producer is not None:
                from queue import Queue
                import threading
                data_q = Queue(maxsize=50)
                stop_ev = threading.Event()
                t = threading.Thread(
                    target=live_producer.run_threaded,
                    args=(data_q, n_frames, stop_ev),
                    daemon=True,
                )
                t.start()
                captured = []
                while len(captured) < n_frames and not stop_ev.is_set():
                    try:
                        pcd = data_q.get(timeout=5.0)
                        pcd = radar_to_world(pcd, config)
                        captured.append(pcd)
                        print(f"  captured frame {len(captured)}/{n_frames}")
                    except Exception:
                        break
                stop_ev.set()
                live_producer.stop()
            else:
                # Simulated data
                test_data_path = Path(__file__).parent / 'golden_test_data.pcd'
                if not test_data_path.exists():
                    test_data_path = Path(__file__).parent / 'pipeline' / 'golden_test_data.pcd'
                if not test_data_path.exists():
                    print("❌ ERROR: No data source for calibration (provide --live or --replay, or ensure golden_test_data.pcd exists)")
                    return 1
                pcd = o3d.io.read_point_cloud(str(test_data_path))
                pcd = radar_to_world(pcd, config)
                captured = [pcd] * n_frames
                print(f"  Using simulated data ({test_data_path.name}) × {n_frames}")

            if len(captured) == 0:
                print("❌ ERROR: No frames captured for calibration")
                return 1

            from pipeline.differential_analysis import CalibrationBaseline
            baseline = CalibrationBaseline()
            baseline.calibrate_from_frames(captured, config)

            ts = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
            cal_dir = _PROJECT_ROOT / "calibration"
            cal_dir.mkdir(exist_ok=True)
            save_path = cal_dir / f"{ts}.npz"
            baseline.save(str(save_path))

            # Write baseline_path into Parameters.json (never Defaults.json)
            rel_path = str(save_path.relative_to(_PROJECT_ROOT))
            params_path = _PROJECT_ROOT / "Parameters.json"
            import json as _json
            with open(params_path, 'r') as f:
                params = _json.load(f)
            params.setdefault('differential', {})['baseline_path'] = rel_path
            import time as _time
            params['updated_unix_s'] = _time.time()
            with open(params_path, 'w') as f:
                _json.dump(params, f, indent=2)

            print(f"\n✓ Calibration baseline saved to: {save_path}")
            print(f"✓ Parameters.json updated: differential.baseline_path = \"{rel_path}\"")
            return 0

        except Exception as e:
            print(f"❌ Calibration error: {e}")
            traceback.print_exc()
            return 1
    
    # Test visualizer mode - launches GUI with generated test landscapes
    if args.test_viz:
        try:
            print("\nLaunching Test Landscape Visualizer...")
            print("="*60)
            print("Features:")
            print("  • Generate and visualize test point cloud scenes")
            print("  • Switch between scene types (flat, rock, crater, mixed, slope, noise)")
            print("  • Adjust generator parameters in real-time")
            print("  • Auto-cycle through all test scenes")
            print("  • Process each scene through the full pipeline")
            print("="*60)
            
            # Load config for pipeline processing
            config = load_config()
            
            from testing.test_visualizer import TestVisualizerGUI
            gui = TestVisualizerGUI(config, initial_scene=args.scene)
            
            # Start auto-cycle if requested
            if args.auto_cycle:
                gui.auto_cycling = True
                gui.cycle_button.config(text="⏹ Stop Auto-Cycle")
                gui.root.after(100, gui._auto_cycle_step)
            
            gui.run()
            print("\n✓ Test Visualizer closed")
            return 0
        except ImportError as e:
            print(f"❌ ERROR: Could not import test visualizer: {e}")
            print("  Make sure all dependencies are installed.")
            traceback.print_exc()
            return 1
        except Exception as e:
            print(f"❌ Test visualizer error: {e}")
            traceback.print_exc()
            return 1
    
    # Load test data path
    test_data_path = Path(__file__).parent / 'golden_test_data.pcd'
    if not test_data_path.exists():
        test_data_path = Path(__file__).parent / 'pipeline' / 'golden_test_data.pcd'
    
    if not test_data_path.exists():
        print(f"❌ ERROR: Test data not found")
        print("Please ensure golden_test_data.pcd exists in the project directory.")
        return 1
    
    # Continuous streaming mode with real-time GUI
    if args.continuous_gui:
        try:
            # Determine max_frames (None for infinite)
            max_frames = None if (args.infinite or args.frames == 0) else args.frames
            
            run_continuous_mode_with_gui(
                pcd_path=test_data_path,
                frame_rate=args.rate,
                max_frames=max_frames,
                parallel=not args.sequential,
                config_reload_interval=5.0,
                producer=live_producer,
                passthrough=args.passthrough,
                dbscan_only=args.dbscan_only
            )
            return 0
        except KeyboardInterrupt:
            print("\nShutdown complete")
            return 0
        except Exception as e:
            print(f"❌ Continuous GUI mode error: {e}")
            traceback.print_exc()
            return 1
    
    # Continuous streaming mode (console only)
    if args.continuous:
        try:
            # Determine max_frames (None for infinite)
            max_frames = None if (args.infinite or args.frames == 0) else args.frames
            
            run_continuous_mode(
                pcd_path=test_data_path,
                frame_rate=args.rate,
                max_frames=max_frames,
                parallel=not args.sequential,
                config_reload_interval=5.0,
                producer=live_producer,
                passthrough=args.passthrough,
                dbscan_only=args.dbscan_only
            )
            return 0
        except KeyboardInterrupt:
            print("\nShutdown complete")
            return 0
        except Exception as e:
            print(f"❌ Continuous mode error: {e}")
            traceback.print_exc()
            return 1
    
    # Single-frame processing mode
    print("\nLoading configuration...")
    config = load_config()
    print("✓ Configuration loaded")
    
    # Load calibration baseline from config (if available)
    from pipeline.differential_analysis import CalibrationBaseline as _CB
    baseline = None
    diff_cfg = config.get('differential', {})
    bp = diff_cfg.get('baseline_path', '')
    if bp:
        bp_path = Path(bp) if Path(bp).is_absolute() else _PROJECT_ROOT / bp
        if bp_path.exists():
            baseline = _CB.load(str(bp_path))
            print(f"✓ Calibration baseline loaded from {bp_path}")
        else:
            print(f"⚠ Calibration baseline not found at {bp_path}")
    
    print("\nLoading test data...")
    pcd_frame = o3d.io.read_point_cloud(str(test_data_path))
    print(f"✓ Loaded PointCloud with {len(pcd_frame.points)} points from {test_data_path.name}")
    
    # Execute pipeline (with parallel execution unless --sequential specified)
    try:
        parallel = not args.sequential
        if args.dbscan_only:
            render_dict = process_frame_dbscan_only(pcd_frame, config, verbose=True)
        else:
            render_dict = process_frame(pcd_frame, config, parallel=parallel, baseline=baseline)
        
        # Display summary
        print("\n" + "="*60)
        print("PIPELINE RESULTS SUMMARY")
        print("="*60)
        print(f"Total hazards detected: {render_dict['hazard_summary']['total_hazards']}")
        print(f"  - Slope hazards: {int(render_dict['hazard_summary']['slope_hazard'])} "
              f"({render_dict['hazard_summary']['slope_angle_deg']:.1f}°)")
        print(f"  - Crater hazards: {render_dict['hazard_summary'].get('num_crater_hazards', int(render_dict['hazard_summary']['crater_detected']))}")
        print(f"  - Rock hazards: {render_dict['hazard_summary']['num_rock_hazards']}")
        print(f"\nRender dictionary ready with:")
        print(f"  - {len(render_dict['ground_points'])} ground points")
        print(f"  - {len(render_dict['noise_points'])} noise points")
        print(f"  - {len(render_dict['bounding_boxes'])} bounding boxes")
        print("\n✓ Pipeline execution successful!")
        
        # Launch integrated GUI if requested
        if args.integrated:
            print("\n" + "="*60)
            print("Launching integrated GUI...")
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
        
    except Exception as e:
        print(f"\n❌ Pipeline error: {e}")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
