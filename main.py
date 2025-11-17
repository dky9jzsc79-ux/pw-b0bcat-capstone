#!/usr/bin/env python3
"""
Main pipeline orchestrator for PointCloud hazard detection.

Phase 1: Sequential execution of all 6 pipeline stages.
Phase 2: Interface integration with GUI parameter control and 3D visualization.
Phase 3: Threading, parallel execution, and continuous streaming mode.
"""

import argparse
import sys
import time
import open3d as o3d
from pathlib import Path

# Import pipeline modules
from pipeline.config_loader import load_config
from pipeline.ground_plane import segment_and_filter, GroundPlaneReliabilityError
from pipeline.hazard_detection import detect_positive_hazards, detect_negative_hazards
from pipeline.classification import classify_hazards
from pipeline.rendering import generate_render_dict


def process_frame(pcd_frame, config, parallel=True, verbose=True):
    """
    Execute the complete hazard detection pipeline on a single frame.
    
    Args:
        pcd_frame: Open3D PointCloud to process
        config: Configuration dictionary
        parallel: Use parallel execution for Stages 3 & 4 (default: True)
        verbose: Print detailed pipeline output (default: True)
    
    Returns:
        dict: render_dict with all visualization data and hazard metadata
        
    Raises:
        GroundPlaneReliabilityError: If ground plane segmentation fails reliability check
    """
    import threading
    import queue
    import sys
    import os
    
    if verbose:
        print("\n" + "="*60)
        print(f"STARTING PIPELINE EXECUTION {'(Parallel Mode)' if parallel else '(Sequential Mode)'}")
        print("="*60)
    
    # Stage 1 & 2: Ground plane segmentation and filtering
    ground_PC, positive_PC, negative_PC, plane_eq, reliability_warning = segment_and_filter(pcd_frame, config, verbose=verbose)
    
    if parallel:
        # Phase 3: Parallel execution of Stages 3 & 4
        results_queue = queue.Queue()
        
        def worker_stage3():
            """Worker thread for Stage 3: Positive hazard detection"""
            try:
                cluster_list, noise_PC = detect_positive_hazards(positive_PC, config, verbose=verbose)
                results_queue.put(('stage3', cluster_list, noise_PC, None))
            except Exception as e:
                results_queue.put(('stage3', None, None, e))
        
        def worker_stage4():
            """Worker thread for Stage 4: Negative hazard detection"""
            try:
                depth_map, grid_meta = detect_negative_hazards(ground_PC, negative_PC, plane_eq, config, verbose=verbose)
                results_queue.put(('stage4', depth_map, grid_meta, None))
            except Exception as e:
                results_queue.put(('stage4', None, None, e))
        
        # Launch parallel worker threads
        t3 = threading.Thread(target=worker_stage3, name="Stage3-PositiveHazards")
        t4 = threading.Thread(target=worker_stage4, name="Stage4-NegativeHazards")
        
        t3.start()
        t4.start()
        
        # Collect results from both threads
        results = {}
        for _ in range(2):
            stage_id, data1, data2, error = results_queue.get()
            if error:
                raise error
            results[stage_id] = (data1, data2)
        
        # Wait for threads to complete
        t3.join()
        t4.join()
        
        # Unpack results
        cluster_list, noise_PC = results['stage3']
        depth_map, grid_meta = results['stage4']
        
    else:
        # Phase 1: Sequential execution (backward compatible)
        # Stage 3: Positive hazard detection (DBSCAN clustering)
        cluster_list, noise_PC = detect_positive_hazards(positive_PC, config, verbose=verbose)
        
        # Stage 4: Negative hazard detection (hybrid depth map)
        depth_map, grid_meta = detect_negative_hazards(ground_PC, negative_PC, plane_eq, config, verbose=verbose)
    
    # Stage 5: Hazard classification
    bbox_list, hazard_summary = classify_hazards(cluster_list, depth_map, plane_eq, grid_meta, config, verbose=verbose)
    
    # Stage 6: Prepare render dictionary for visualization
    render_dict = generate_render_dict(ground_PC, noise_PC, bbox_list, hazard_summary, plane_eq, reliability_warning, verbose=verbose)
    
    if verbose:
        print("\n" + "="*60)
        print("PIPELINE EXECUTION COMPLETE")
        print("="*60)
    
    return render_dict


def run_continuous_mode_with_gui(
    pcd_path,
    frame_rate=4.0,
    max_frames=None,
    parallel=True,
    config_reload_interval=5.0
):
    """
    Run continuous streaming mode with real-time GUI visualization (Phase 3.5).
    
    Args:
        pcd_path: Path to reference point cloud file
        frame_rate: Target frame rate (Hz)
        max_frames: Maximum frames to process (None for infinite)
        parallel: Use parallel execution for Stages 3 & 4
        config_reload_interval: Seconds between config reloads
    """
    import threading
    from queue import Queue, Empty
    from pipeline.data_producer import FrameProducer
    from pipeline.config_loader import reload_config
    from interface.streaming_gui import launch_streaming_gui
    
    print("\n" + "="*60)
    print("CONTINUOUS STREAMING MODE WITH GUI (Phase 3.5)")
    print("="*60)
    print(f"Configuration:")
    print(f"  - Frame rate: {frame_rate} Hz")
    if max_frames is None or max_frames == 0:
        print(f"  - Max frames: INFINITE (continuous until stopped)")
    else:
        print(f"  - Max frames: {max_frames}")
    print(f"  - Parallel execution: {parallel}")
    print(f"  - Real-time GUI: Enabled")
    print("="*60)
    
    # Initialize queues and events
    data_queue = Queue(maxsize=10)
    render_queue = Queue(maxsize=50)  # Larger for GUI display
    stop_event = threading.Event()
    pause_event = threading.Event()  # Controls producer pause state
    
    # Load initial configuration
    config = load_config()
    
    # Process first frame for initial display
    print("\nProcessing initial frame for GUI...")
    pcd_frame = o3d.io.read_point_cloud(str(pcd_path))
    initial_render_dict = process_frame(pcd_frame, config, parallel=parallel, verbose=False)
    render_queue.put(initial_render_dict)
    
    # Start producer thread with pause_event
    producer = FrameProducer(pcd_path, frame_rate=frame_rate, add_noise=False)
    producer_thread = threading.Thread(
        target=producer.run_threaded,
        args=(data_queue, max_frames, stop_event, pause_event),
        name="FrameProducer",
        daemon=True
    )
    producer_thread.start()
    
    # Start consumer thread
    def consumer_worker():
        """Background thread that processes frames from queue."""
        frames_processed = 0
        last_config_reload = time.time()
        local_config = config.copy()
        infinite_mode = max_frames is None or max_frames == 0
        
        try:
            while not stop_event.is_set():
                # Check frame limit (if not infinite)
                if not infinite_mode and frames_processed >= max_frames:
                    break
                
                try:
                    # Reload config periodically
                    if time.time() - last_config_reload > config_reload_interval:
                        local_config = reload_config()
                        last_config_reload = time.time()
                    
                    # Get frame
                    pcd_frame = data_queue.get(timeout=1.0)
                    
                    # Process frame - catch pipeline errors gracefully
                    try:
                        render_dict = process_frame(pcd_frame, local_config, parallel=parallel, verbose=False)
                        
                        # Push to render queue (non-blocking)
                        try:
                            render_queue.put(render_dict, block=False)
                        except:
                            # Queue full, discard oldest
                            try:
                                render_queue.get(block=False)
                                render_queue.put(render_dict, block=False)
                            except:
                                pass
                        
                        frames_processed += 1
                        
                    except Exception as frame_error:
                        # Log frame processing error but continue in infinite mode
                        print(f"[Consumer] Frame processing error (skipping frame): {frame_error}")
                        if not infinite_mode:
                            raise  # Re-raise in non-infinite mode
                        # In infinite mode, just skip this frame and continue
                    
                except Empty:
                    if not infinite_mode and not producer_thread.is_alive():
                        break
                    continue
                    
        except Exception as e:
            print(f"Consumer error: {e}")
        finally:
            stop_event.set()
            if infinite_mode:
                print(f"\nConsumer stopped after {frames_processed} frames (infinite mode)")
            else:
                print(f"\nConsumer stopped after {frames_processed} frames")
    
    consumer_thread = threading.Thread(
        target=consumer_worker,
        name="Consumer",
        daemon=True
    )
    consumer_thread.start()
    
    # Launch GUI on main thread (macOS requirement)
    print("\nLaunching streaming GUI on main thread...")
    print("Close GUI window to stop streaming\n")
    
    try:
        launch_streaming_gui(render_queue, config, initial_render_dict, pause_event)
    except KeyboardInterrupt:
        print("\nShutdown requested...")
    finally:
        stop_event.set()
        producer.stop()
        # Wait for threads
        producer_thread.join(timeout=2.0)
        consumer_thread.join(timeout=2.0)
        print("Streaming mode stopped")


def run_continuous_mode(
    pcd_path,
    frame_rate=4.0,
    max_frames=None,
    parallel=True,
    config_reload_interval=5.0
):
    """
    Run pipeline in continuous streaming mode with producer/consumer pattern.
    
    Args:
        pcd_path: Path to reference point cloud file
        frame_rate: Target frame rate (Hz)
        max_frames: Maximum frames to process (None for infinite)
        parallel: Use parallel execution for Stages 3 & 4
        config_reload_interval: Seconds between config reloads
    """
    import threading
    from queue import Queue, Empty
    from pipeline.data_producer import FrameProducer
    from pipeline.config_loader import reload_config
    
    print("\n" + "="*60)
    print("CONTINUOUS PROCESSING MODE (Phase 3)")
    print("="*60)
    print(f"Configuration:")
    print(f"  - Frame rate: {frame_rate} Hz")
    print(f"  - Max frames: {max_frames or 'unlimited'}")
    print(f"  - Parallel execution: {parallel}")
    print(f"  - Config reload interval: {config_reload_interval}s")
    print("="*60)
    
    # Initialize queues
    data_queue = Queue(maxsize=10)  # Incoming frames
    render_queue = Queue(maxsize=10)  # Outgoing results
    stop_event = threading.Event()
    
    # Load initial configuration
    config = load_config()
    last_config_reload = time.time()
    
    # Start producer thread
    producer = FrameProducer(pcd_path, frame_rate=frame_rate, add_noise=False)
    # Use very high limit for infinite mode
    producer_max_frames = 999999999 if max_frames is None else max_frames
    producer_thread = threading.Thread(
        target=producer.run_threaded,
        args=(data_queue, producer_max_frames, stop_event),
        name="FrameProducer",
        daemon=True
    )
    producer_thread.start()
    
    # Consumer loop - process frames from queue
    frames_processed = 0
    start_time = time.time()
    infinite_mode = max_frames is None
    
    try:
        print("\n[Consumer] Started - waiting for frames...")
        print("Press Ctrl+C to stop\n")
        
        while not stop_event.is_set():
            # Check frame limit (if not infinite)
            if not infinite_mode and frames_processed >= max_frames:
                break
            try:
                # Check if config needs reload
                if time.time() - last_config_reload > config_reload_interval:
                    print(f"[Consumer] Reloading configuration...")
                    config = reload_config()
                    last_config_reload = time.time()
                
                # Get frame from queue (with timeout to allow config reload)
                pcd_frame = data_queue.get(timeout=1.0)
                
                # Process frame - catch pipeline errors gracefully
                frame_start = time.time()
                try:
                    render_dict = process_frame(pcd_frame, config, parallel=parallel, verbose=False)
                    frame_duration = time.time() - frame_start
                    
                    # Push result to render queue (non-blocking - discard if full)
                    try:
                        render_queue.put(render_dict, block=False)
                    except:
                        # Queue full, discard oldest result
                        try:
                            render_queue.get(block=False)
                            render_queue.put(render_dict, block=False)
                        except:
                            pass  # Queue operations failed, continue
                    
                    frames_processed += 1
                    
                    # Log progress - compact single-line output that overwrites
                    elapsed = time.time() - start_time
                    actual_rate = frames_processed / elapsed
                    hazards = render_dict['hazard_summary']['total_hazards']
                    warning = "⚠" if render_dict.get('reliability_warning', False) else " "
                    status = f"\r[Frame {frames_processed:4d}] {frame_duration:.3f}s | {actual_rate:.2f} Hz | Hazards: {hazards} {warning} | Queue: {data_queue.qsize()}  "
                    sys.stdout.write(status)
                    sys.stdout.flush()
                    
                except Exception as frame_error:
                    # Log frame processing error but continue in infinite mode
                    print(f"[Consumer] Frame processing error (skipping frame): {frame_error}")
                    if not infinite_mode:
                        raise  # Re-raise in non-infinite mode
                    # In infinite mode, just skip this frame and continue
                
            except Empty:
                # Queue empty, check if producer finished (but only in non-infinite mode)
                if not infinite_mode and not producer_thread.is_alive():
                    print("[Consumer] Producer finished, no more frames")
                    break
                continue
    
    except KeyboardInterrupt:
        print("\n\n[Consumer] Shutdown requested...")
        stop_event.set()
    
    finally:
        # Cleanup
        producer.stop()
        stop_event.set()
        producer_thread.join(timeout=2.0)
        
        elapsed = time.time() - start_time
        actual_rate = frames_processed / elapsed if elapsed > 0 else 0
        
        print("\n" + "="*60)
        print("CONTINUOUS PROCESSING SUMMARY")
        print("="*60)
        print(f"  - Frames processed: {frames_processed}")
        print(f"  - Duration: {elapsed:.2f}s")
        print(f"  - Average rate: {actual_rate:.2f} Hz")
        print(f"  - Target rate: {frame_rate} Hz")
        print(f"  - Results in queue: {render_queue.qsize()}")
        print("="*60)


def main():
    """
    Main entry point for the pipeline.
    
    Loads configuration, reads test data, executes pipeline, and displays results.
    Optionally launches GUI parameter control and/or 3D visualization.
    
    Phase 1: Sequential single-frame processing
    Phase 2: Interface integration (GUI + visualization)
    Phase 3: Parallel execution + continuous streaming mode
    """
    import time
    
    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description='PointCloud Hazard Detection Pipeline',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Single-frame modes (Phase 1 & 2)
  python main.py                     # Run pipeline with console output only
  python main.py --visualize         # Run pipeline and show 3D visualization
  python main.py --gui               # Run pipeline and launch parameter GUI
  python main.py --integrated        # Run pipeline with integrated GUI (recommended)
  
  # Continuous streaming mode (Phase 3)
  python main.py --continuous --frames 100    # Process 100 frames at 4Hz (console)
  python main.py --continuous --rate 10       # Process at 10Hz (stress test)
  
  # Streaming with real-time GUI (Phase 3.5) - Infinite Mode!
  python main.py --continuous-gui --infinite --rate 4.0    # Run forever with live visualization
  python main.py --continuous-gui --frames 0 --rate 4.0    # Alternative: --frames 0 = infinite
  python main.py --continuous-gui --frames 50 --rate 4.0   # Limited run with live visualization
  python main.py --continuous-gui --infinite --rate 10.0   # High-speed infinite mode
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
    parser.add_argument(
        '--continuous',
        action='store_true',
        help='Run in continuous streaming mode with producer/consumer pattern (Phase 3)'
    )
    parser.add_argument(
        '--continuous-gui',
        action='store_true',
        help='Run continuous streaming with real-time GUI visualization (Phase 3.5)'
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
    
    args = parser.parse_args()
    
    print("PointCloud Hazard Detection Pipeline - Phase 3 (Threading & Optimization)")
    print("="*60)
    
    # Load test data path
    test_data_path = Path(__file__).parent / 'golden_test_data.pcd'
    if not test_data_path.exists():
        test_data_path = Path(__file__).parent / 'pipeline' / 'golden_test_data.pcd'
    
    if not test_data_path.exists():
        print(f"❌ ERROR: Test data not found")
        print("Please ensure golden_test_data.pcd exists in the project directory.")
        return 1
    
    # PHASE 3.5: Continuous streaming mode with real-time GUI
    if args.continuous_gui:
        try:
            # Determine max_frames (None for infinite)
            max_frames = None if (args.infinite or args.frames == 0) else args.frames
            
            run_continuous_mode_with_gui(
                pcd_path=test_data_path,
                frame_rate=args.rate,
                max_frames=max_frames,
                parallel=not args.sequential,
                config_reload_interval=5.0
            )
            return 0
        except KeyboardInterrupt:
            print("\nShutdown complete")
            return 0
        except Exception as e:
            print(f"❌ Continuous GUI mode error: {e}")
            import traceback
            traceback.print_exc()
            return 1
    
    # PHASE 3: Continuous streaming mode (console only)
    if args.continuous:
        try:
            # Determine max_frames (None for infinite)
            max_frames = None if (args.infinite or args.frames == 0) else args.frames
            
            run_continuous_mode(
                pcd_path=test_data_path,
                frame_rate=args.rate,
                max_frames=max_frames,
                parallel=not args.sequential,
                config_reload_interval=5.0
            )
            return 0
        except KeyboardInterrupt:
            print("\nShutdown complete")
            return 0
        except Exception as e:
            print(f"❌ Continuous mode error: {e}")
            import traceback
            traceback.print_exc()
            return 1
    
    # PHASE 1/2: Single-frame processing mode (original behavior)
    print("\nLoading configuration...")
    config = load_config()
    print("✓ Configuration loaded")
    
    print("\nLoading test data...")
    pcd_frame = o3d.io.read_point_cloud(str(test_data_path))
    print(f"✓ Loaded PointCloud with {len(pcd_frame.points)} points from {test_data_path.name}")
    
    # Execute pipeline (with parallel execution unless --sequential specified)
    try:
        parallel = not args.sequential
        render_dict = process_frame(pcd_frame, config, parallel=parallel)
        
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
