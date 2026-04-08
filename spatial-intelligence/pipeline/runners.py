import time
import threading
import sys
import open3d as o3d
from pathlib import Path
from queue import Queue, LifoQueue, Empty
from pipeline.data_producer import FrameProducer
from pipeline.config_loader import load_config, reload_config
from pipeline.coordinate_transform import radar_to_world
from pipeline.manager import process_frame, process_frame_dbscan_only
from pipeline.rendering import generate_passthrough_render_dict
from pipeline.frame_stacker import FrameStacker, WINDOW_SIZE
from pipeline.hazard_tracker import HazardTracker
from pipeline.differential_analysis import capture_ground_z, build_baseline_z
from pipeline.hazard_detection import run_dbscan

_PROJECT_ROOT = Path(__file__).parent.parent.parent  # spatial-intelligence/../ = project root

# Lazy imports — keep the pipeline functional when optional packages are absent.
sys.path.insert(0, str(_PROJECT_ROOT / "lighting-array"))
sys.path.insert(0, str(_PROJECT_ROOT / "end-to-end"))
try:
    from light_array_plugin import compute_light_states as _compute_lights
except ImportError:
    _compute_lights = None

try:
    from frame_recorder import FrameRecorder as _FrameRecorder
except ImportError:
    _FrameRecorder = None


def _apply_lighting(render_dict, config):
    """Compute lighting array state and inject into render_dict."""
    if _compute_lights is None:
        return
    lighting_cfg = config.get("lighting", {})
    if not lighting_cfg.get("enabled", False):
        return
    sun_angle = lighting_cfg.get("sun_angle_deg", 90.0)
    max_range = config.get("sensor", {}).get("max_range_m", 30.0)
    bboxes = render_dict.get("bounding_boxes", [])
    render_dict["light_array_state"] = _compute_lights(bboxes, sun_angle, max_range)

def run_continuous_mode_with_gui(
    pcd_path,
    frame_rate=4.0,
    max_frames=None,
    parallel=True,
    config_reload_interval=5.0,
    producer=None,
    passthrough=False,
    dbscan_only=False,
    sensor_cfg=None,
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
        dbscan_only: If True, skip ground plane and negative hazard detection;
                     only coordinate transform, DBSCAN, and rendering are executed.
        sensor_cfg: Path to the DSP .cfg file used (written into recording manifests).
    """
    
    print("\n" + "="*60)
    print("CONTINUOUS STREAMING MODE WITH GUI")
    if passthrough:
        print("  ** PASSTHROUGH MODE: Pipeline processing bypassed **")
    if dbscan_only:
        print("  ** DBSCAN-ONLY MODE: Ground plane & negative hazard detection bypassed **")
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

    # Shared calibration state between consumer thread and GUI
    # Keys:
    #   collecting (bool)   – True while consumer is buffering cal frames
    #   requested (bool)    – GUI sets True to trigger collection
    #   n_frames (int)      – how many frames to collect
    #   collected (int)     – frames collected so far
    #   baseline_z (float|None) – Baseline Plane Z or None
    #   message (str)       – human-readable status
    calibration_state = {
        'collecting': False,
        'requested': False,
        'n_frames': 10,
        'collected': 0,
        'baseline_z': None,
        'message': '',
    }

    # Shared recording state between consumer thread and GUI
    # Keys:
    #   active (bool)          – True while recording frames
    #   start_requested (bool) – GUI sets True to begin recording
    #   stop_requested (bool)  – GUI sets True to finalise recording
    #   frames_recorded (int)  – counter displayed in GUI
    #   manifest_path (str|None) – path to generated manifest after stop
    recording_state = {
        'active': False,
        'start_requested': False,
        'stop_requested': False,
        'frames_recorded': 0,
        'manifest_path': None,
    }
    recorder = _FrameRecorder() if _FrameRecorder is not None else None
    
    # Load initial configuration
    config = load_config()
    stack_enabled = config.get("stack", {}).get("enabled", False)
    stacker = FrameStacker()
    tracker = HazardTracker(config)
    baseline_z = None  # No baseline until calibrated
    calibration_state['n_frames'] = config.get('differential', {}).get('calibration_frames', 10)

    # Process first frame for initial display
    print("\nProcessing initial frame for GUI...")
    pcd_frame = o3d.io.read_point_cloud(str(pcd_path))
    if stack_enabled:
        stacker.add(pcd_frame)
        # Initial frame goes through without waiting for a full batch
    if passthrough:
        pcd_frame = radar_to_world(pcd_frame, config)
        initial_render_dict = generate_passthrough_render_dict(pcd_frame, verbose=False)
    elif dbscan_only:
        pcd_frame = radar_to_world(pcd_frame, config)
        initial_render_dict = process_frame_dbscan_only(pcd_frame, config, verbose=False)
    else:
        initial_render_dict = process_frame(pcd_frame, config, parallel=parallel, verbose=False, baseline_z=baseline_z)
    # Apply temporal tracking to initial frame bboxes
    if 'bounding_boxes' in initial_render_dict:
        initial_render_dict['bounding_boxes'] = tracker.update(initial_render_dict['bounding_boxes'])
    _apply_lighting(initial_render_dict, config)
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
        nonlocal stacker, stack_enabled, baseline_z
        frames_processed = 0
        last_config_reload = time.time()
        local_config = config.copy()
        local_baseline_z = baseline_z
        infinite_mode = max_frames is None or max_frames == 0
        cal_z_values = []  # per-frame ground-Z values during calibration
        
        try:
            while not stop_event.is_set():
                # Check frame limit (if not infinite)
                if not infinite_mode and frames_processed >= max_frames:
                    break
                
                try:
                    # Reload config periodically
                    if time.time() - last_config_reload > config_reload_interval:
                        local_config = reload_config()
                        stack_enabled = local_config.get("stack", {}).get("enabled", False)
                        if not stack_enabled:
                            stacker.reset()
                        tracker.reload_config(local_config)
                        last_config_reload = time.time()
                    
                    # Get frame
                    pcd_frame = data_queue.get(timeout=1.0)

                    if stack_enabled:
                        stacker.add(pcd_frame)
                        if not stacker.is_ready():
                            continue  # Buffer filling - wait for 8 frames
                        pcd_frame = stacker.drain()

                    # ---- Recording ----
                    if recorder is not None:
                        if recording_state.get('start_requested'):
                            recording_state['start_requested'] = False
                            recording_state['manifest_path'] = None
                            recorder.start(metadata={
                                'baseline_z': local_baseline_z,
                                'pipeline_config': local_config,
                                'sensor_cfg': sensor_cfg or '',
                            })
                            recording_state['active'] = True
                            recording_state['frames_recorded'] = 0

                        if recording_state.get('active'):
                            recorder.record_frame(pcd_frame)
                            recording_state['frames_recorded'] = recorder.frame_count

                        if recording_state.get('stop_requested'):
                            recording_state['stop_requested'] = False
                            manifest_path = recorder.stop()
                            recording_state['active'] = False
                            recording_state['manifest_path'] = str(manifest_path) if manifest_path else None

                    # ---- Calibration frame collection ----
                    if calibration_state['requested'] and not calibration_state['collecting']:
                        # Start a new calibration run
                        cal_z_values.clear()
                        calibration_state['collecting'] = True
                        calibration_state['collected'] = 0
                        calibration_state['message'] = 'Collecting frames...'
                        calibration_state['requested'] = False
                        print(f"[Calibrate] Starting baseline collection ({calibration_state['n_frames']} frames)...")

                    if calibration_state['collecting']:
                        import copy as _copy
                        cal_pcd = radar_to_world(_copy.deepcopy(pcd_frame), local_config)
                        # Run DBSCAN to get clusters, then capture ground Z
                        cluster_list, _ = run_dbscan(cal_pcd, local_config, verbose=False)
                        try:
                            mean_z, _ = capture_ground_z(cluster_list, local_config)
                            cal_z_values.append(mean_z)
                        except ValueError:
                            pass  # No valid ground cluster this frame — skip
                        calibration_state['collected'] = len(cal_z_values)
                        calibration_state['message'] = f"Collecting {len(cal_z_values)}/{calibration_state['n_frames']}..."
                        print(f"  [Calibrate] frame {len(cal_z_values)}/{calibration_state['n_frames']}")

                        if len(cal_z_values) >= calibration_state['n_frames']:
                            # Build baseline
                            try:
                                new_bz = build_baseline_z(cal_z_values)

                                # Activate immediately — no disk persistence
                                local_baseline_z = new_bz
                                baseline_z = new_bz
                                calibration_state['baseline_z'] = new_bz
                                calibration_state['message'] = f'Baseline Z = {new_bz:.3f} m'
                                print(f"[Calibrate] \u2713 Baseline Z = {new_bz:.3f} m")
                            except Exception as e:
                                calibration_state['message'] = f'Calibration failed: {e}'
                                print(f"[Calibrate] \u2717 Error: {e}")
                            finally:
                                calibration_state['collecting'] = False
                                cal_z_values.clear()

                    # Process frame - catch pipeline errors gracefully
                    try:
                        if passthrough:
                            pcd_frame = radar_to_world(pcd_frame, local_config)
                            render_dict = generate_passthrough_render_dict(pcd_frame, verbose=False)
                        elif dbscan_only:
                            pcd_frame = radar_to_world(pcd_frame, local_config)
                            render_dict = process_frame_dbscan_only(pcd_frame, local_config, verbose=False)
                        else:
                            render_dict = process_frame(pcd_frame, local_config, parallel=parallel, verbose=False, baseline_z=local_baseline_z)
                        
                        # Apply temporal tracking to bboxes
                        if 'bounding_boxes' in render_dict:
                            render_dict['bounding_boxes'] = tracker.update(render_dict['bounding_boxes'])

                        # Compute lighting array state
                        _apply_lighting(render_dict, local_config)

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
        from interface.streaming_gui import launch_streaming_gui
        launch_streaming_gui(render_queue, config, initial_render_dict, pause_event, stacker, calibration_state, recording_state)
    except KeyboardInterrupt:
        print("\nShutdown requested...")
    finally:
        stop_event.set()
        # Finalise any in-progress recording
        if recorder is not None and recording_state.get('active'):
            recorder.stop()
            recording_state['active'] = False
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
    passthrough=False,
    dbscan_only=False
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
        dbscan_only: If True, skip ground plane and negative hazard detection;
                     only coordinate transform, DBSCAN, and rendering are executed.
    """
    
    print("\n" + "="*60)
    print("CONTINUOUS PROCESSING MODE")
    if passthrough:
        print("  ** PASSTHROUGH MODE: Pipeline processing bypassed **")
    if dbscan_only:
        print("  ** DBSCAN-ONLY MODE: Ground plane & negative hazard detection bypassed **")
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
    stack_enabled = config.get("stack", {}).get("enabled", False)
    stacker = FrameStacker()
    tracker = HazardTracker(config)
    baseline_z = None  # No baseline until calibrated via GUI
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
                    stack_enabled = config.get("stack", {}).get("enabled", False)
                    if not stack_enabled:
                        stacker.reset()
                    tracker.reload_config(config)
                    last_config_reload = time.time()
                
                # Get frame from queue (with timeout to allow config reload)
                pcd_frame = data_queue.get(timeout=1.0)

                if stack_enabled:
                    stacker.add(pcd_frame)
                    if not stacker.is_ready():
                        continue  # Buffer filling - wait for 8 frames
                    pcd_frame = stacker.drain()
                
                # Process frame - catch pipeline errors gracefully
                frame_start = time.time()
                try:
                    if passthrough:
                        pcd_frame = radar_to_world(pcd_frame, config)
                        render_dict = generate_passthrough_render_dict(pcd_frame, verbose=False)
                    elif dbscan_only:
                        pcd_frame = radar_to_world(pcd_frame, config)
                        render_dict = process_frame_dbscan_only(pcd_frame, config, verbose=False)
                    else:
                        render_dict = process_frame(pcd_frame, config, parallel=parallel, verbose=False, baseline_z=baseline_z)
                    frame_duration = time.time() - frame_start
                    
                    # Apply temporal tracking to bboxes
                    if 'bounding_boxes' in render_dict:
                        render_dict['bounding_boxes'] = tracker.update(render_dict['bounding_boxes'])

                    # Compute lighting array state
                    _apply_lighting(render_dict, config)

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
