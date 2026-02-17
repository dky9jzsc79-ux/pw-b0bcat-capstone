import time
import threading
import sys
import open3d as o3d
from queue import Queue, LifoQueue, Empty
from pipeline.data_producer import FrameProducer
from pipeline.config_loader import load_config, reload_config
from pipeline.manager import process_frame
from pipeline.rendering import generate_passthrough_render_dict
from interface.streaming_gui import launch_streaming_gui
from pipeline.frame_stacker import FrameStacker

def run_continuous_mode_with_gui(
    pcd_path,
    frame_rate=4.0,
    max_frames=None,
    parallel=True,
    config_reload_interval=5.0,
    producer=None,
    passthrough=False
):
    """
    Run continuous streaming mode with real-time GUI visualization.
    
    Args:
        pcd_path: Path to reference point cloud file
        frame_rate: Target frame rate (Hz)
        max_frames: Maximum frames to process (None for infinite)
        parallel: Use parallel execution for Stages 3 & 4
        config_reload_interval: Seconds between config reloads
        producer: Optional pre-configured frame producer (e.g. UartFrameProducer).
                  If None, a simulated FrameProducer is created from pcd_path.
        passthrough: If True, render raw PointCloud frames without pipeline processing.
    """
    
    print("\n" + "="*60)
    print("CONTINUOUS STREAMING MODE WITH GUI")
    if passthrough:
        print("  ** PASSTHROUGH MODE: Pipeline processing bypassed **")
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
    data_queue = LifoQueue(maxsize=10)  # LIFO per ADR-003: operator sees newest frame
    render_queue = Queue(maxsize=50)  # Larger for GUI display
    stop_event = threading.Event()
    pause_event = threading.Event()  # Controls producer pause state
    
    # Load initial configuration
    config = load_config()
    stack_cfg = config.get("stack", {})
    allow_stack = stack_cfg.get("enabled") and (not passthrough or stack_cfg.get("apply_in_passthrough"))
    stacker = FrameStacker(stack_cfg) if allow_stack else None
    
    # Process first frame for initial display
    print("\nProcessing initial frame for GUI...")
    pcd_frame = o3d.io.read_point_cloud(str(pcd_path))
    if stacker:
        pcd_frame = stacker.add_and_stack(pcd_frame)
    if passthrough:
        initial_render_dict = generate_passthrough_render_dict(pcd_frame, verbose=False)
    else:
        initial_render_dict = process_frame(pcd_frame, config, parallel=parallel, verbose=False)
    render_queue.put(initial_render_dict)
    
    # Start producer thread with pause_event
    if producer is None:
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
        nonlocal stacker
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
                        new_stack_cfg = local_config.get("stack", {})
                        allow_stack = new_stack_cfg.get("enabled") and (not passthrough or new_stack_cfg.get("apply_in_passthrough"))
                        if allow_stack:
                            if stacker is None:
                                stacker = FrameStacker(new_stack_cfg)
                            else:
                                stacker.update_config(new_stack_cfg)
                        else:
                            stacker = None
                        last_config_reload = time.time()
                    
                    # Get frame
                    pcd_frame = data_queue.get(timeout=1.0)

                    if stacker is not None:
                        pcd_frame = stacker.add_and_stack(pcd_frame)
                    
                    # Process frame - catch pipeline errors gracefully
                    try:
                        if passthrough:
                            render_dict = generate_passthrough_render_dict(pcd_frame, verbose=False)
                        else:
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
    config_reload_interval=5.0,
    producer=None,
    passthrough=False
):
    """
    Run pipeline in continuous streaming mode with producer/consumer pattern.
    
    Args:
        pcd_path: Path to reference point cloud file
        frame_rate: Target frame rate (Hz)
        max_frames: Maximum frames to process (None for infinite)
        parallel: Use parallel execution for Stages 3 & 4
        config_reload_interval: Seconds between config reloads
        producer: Optional pre-configured frame producer (e.g. UartFrameProducer).
                  If None, a simulated FrameProducer is created from pcd_path.
        passthrough: If True, render raw PointCloud frames without pipeline processing.
    """
    
    print("\n" + "="*60)
    print("CONTINUOUS PROCESSING MODE")
    if passthrough:
        print("  ** PASSTHROUGH MODE: Pipeline processing bypassed **")
    print("="*60)
    print(f"Configuration:")
    print(f"  - Frame rate: {frame_rate} Hz")
    print(f"  - Max frames: {max_frames or 'unlimited'}")
    print(f"  - Parallel execution: {parallel}")
    print(f"  - Config reload interval: {config_reload_interval}s")
    print("="*60)
    
    # Initialize queues
    data_queue = LifoQueue(maxsize=10)  # LIFO per ADR-003: operator sees newest frame
    render_queue = Queue(maxsize=10)  # Outgoing results
    stop_event = threading.Event()
    
    # Load initial configuration
    config = load_config()
    stack_cfg = config.get("stack", {})
    allow_stack = stack_cfg.get("enabled") and (not passthrough or stack_cfg.get("apply_in_passthrough"))
    stacker = FrameStacker(stack_cfg) if allow_stack else None
    last_config_reload = time.time()
    
    # Start producer thread
    if producer is None:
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
                    new_stack_cfg = config.get("stack", {})
                    allow_stack = new_stack_cfg.get("enabled") and (not passthrough or new_stack_cfg.get("apply_in_passthrough"))
                    if allow_stack:
                        if stacker is None:
                            stacker = FrameStacker(new_stack_cfg)
                        else:
                            stacker.update_config(new_stack_cfg)
                    else:
                        stacker = None
                    last_config_reload = time.time()
                
                # Get frame from queue (with timeout to allow config reload)
                pcd_frame = data_queue.get(timeout=1.0)

                if stacker is not None:
                    pcd_frame = stacker.add_and_stack(pcd_frame)
                
                # Process frame - catch pipeline errors gracefully
                frame_start = time.time()
                try:
                    if passthrough:
                        render_dict = generate_passthrough_render_dict(pcd_frame, verbose=False)
                    else:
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
