#!/usr/bin/env python3
"""
Data producer for PointCloud frame streaming.

Provides simulated frame streaming from test data for Phase 3 continuous processing.
Supports configurable frame rate (target: 4Hz for Raspberry Pi deployment).

Usage:
    # Single-threaded frame generation
    producer = FrameProducer('golden_test_data.pcd', frame_rate=4.0)
    for frame in producer.generate_frames(max_frames=100):
        process_frame(frame, config)
    
    # Multi-threaded producer/consumer pattern
    from queue import Queue
    data_queue = Queue(maxsize=10)
    producer = FrameProducer('golden_test_data.pcd', frame_rate=4.0)
    producer_thread = threading.Thread(
        target=producer.run_threaded,
        args=(data_queue,),
        daemon=True
    )
    producer_thread.start()
"""

import time
import open3d as o3d
import numpy as np
from pathlib import Path
from queue import Queue, Full
from typing import Optional, Iterator


class FrameProducer:
    """
    Simulated PointCloud frame producer for continuous processing pipeline.
    
    Reads a reference point cloud file and generates frames with optional variations
    to simulate real sensor data streams. Supports both single-threaded iteration
    and multi-threaded queue-based production.
    
    Attributes:
        pcd_path: Path to the reference point cloud file (.pcd or .ply)
        frame_rate: Target frame rate in Hz (default: 4.0)
        add_noise: If True, add small random variations to each frame
        noise_stddev: Standard deviation for Gaussian noise (meters)
    """
    
    def __init__(
        self, 
        pcd_path: str, 
        frame_rate: float = 4.0,
        add_noise: bool = False,
        noise_stddev: float = 0.005  # 5mm noise
    ):
        """
        Initialize frame producer.
        
        Args:
            pcd_path: Path to reference point cloud file
            frame_rate: Target frame rate in Hz
            add_noise: Whether to add random noise to frames
            noise_stddev: Standard deviation for Gaussian noise (meters)
        """
        self.pcd_path = Path(pcd_path)
        self.frame_rate = frame_rate
        self.frame_interval = 1.0 / frame_rate
        self.add_noise = add_noise
        self.noise_stddev = noise_stddev
        
        # Load reference point cloud
        if not self.pcd_path.exists():
            raise FileNotFoundError(f"Point cloud file not found: {self.pcd_path}")
        
        self.reference_pcd = o3d.io.read_point_cloud(str(self.pcd_path))
        self.num_points = len(self.reference_pcd.points)
        
        # Statistics tracking
        self.frames_produced = 0
        self.start_time = None
        self.running = False
        
        print(f"FrameProducer initialized:")
        print(f"  - Source: {self.pcd_path.name}")
        print(f"  - Points per frame: {self.num_points}")
        print(f"  - Target frame rate: {self.frame_rate} Hz")
        print(f"  - Noise enabled: {self.add_noise}")
    
    def _create_frame(self) -> o3d.geometry.PointCloud:
        """
        Create a new frame from reference point cloud.
        
        Returns:
            Open3D PointCloud object (copy of reference with optional noise)
        """
        # Create deep copy of reference point cloud
        pcd = o3d.geometry.PointCloud(self.reference_pcd)
        
        # Add noise if enabled
        if self.add_noise:
            points = np.asarray(pcd.points)
            noise = np.random.normal(0, self.noise_stddev, points.shape)
            points += noise
            pcd.points = o3d.utility.Vector3dVector(points)
        
        return pcd
    
    def generate_frames(
        self, 
        max_frames: Optional[int] = None,
        verbose: bool = False
    ) -> Iterator[o3d.geometry.PointCloud]:
        """
        Generate frames as an iterator (single-threaded mode).
        
        Args:
            max_frames: Maximum number of frames to generate (None = infinite)
            verbose: Print frame generation statistics
        
        Yields:
            Open3D PointCloud objects at the specified frame rate
        """
        self.start_time = time.time()
        self.frames_produced = 0
        
        try:
            while max_frames is None or self.frames_produced < max_frames:
                frame_start = time.time()
                
                # Generate frame
                pcd = self._create_frame()
                self.frames_produced += 1
                
                if verbose and self.frames_produced % 10 == 0:
                    elapsed = time.time() - self.start_time
                    actual_rate = self.frames_produced / elapsed
                    print(f"Produced {self.frames_produced} frames "
                          f"({actual_rate:.2f} Hz avg)")
                
                yield pcd
                
                # Sleep to maintain frame rate
                frame_duration = time.time() - frame_start
                sleep_time = max(0, self.frame_interval - frame_duration)
                if sleep_time > 0:
                    time.sleep(sleep_time)
                    
        except KeyboardInterrupt:
            print(f"\nFrameProducer stopped after {self.frames_produced} frames")
    
    def run_threaded(
        self, 
        data_queue: Queue,
        max_frames: Optional[int] = None,
        stop_event = None,
        pause_event = None
    ):
        """
        Run producer in threaded mode, pushing frames to a queue.
        
        This method is designed to be run in a separate thread using the
        producer/consumer pattern. It will continuously generate frames
        and push them to data_queue until max_frames is reached or
        stop_event is set.
        
        Args:
            data_queue: Queue to push generated frames
            max_frames: Maximum frames to produce (None = infinite)
            stop_event: Optional threading.Event to signal stop
            pause_event: Optional threading.Event to signal pause (when set, producer pauses)
        """
        self.running = True
        self.start_time = time.time()
        self.frames_produced = 0
        
        print(f"FrameProducer thread started (max_frames={max_frames or 'unlimited'})")
        
        try:
            while self.running and (max_frames is None or self.frames_produced < max_frames):
                # Check stop event
                if stop_event and stop_event.is_set():
                    break
                
                # Check pause event - sleep briefly and continue if paused
                if pause_event and pause_event.is_set():
                    time.sleep(0.1)
                    continue
                
                frame_start = time.time()
                
                # Generate frame
                pcd = self._create_frame()
                
                # Try to push to queue (with timeout to respect stop_event)
                try:
                    data_queue.put(pcd, timeout=0.1)
                    self.frames_produced += 1
                    
                    # Log progress every 10 frames
                    if self.frames_produced % 10 == 0:
                        elapsed = time.time() - self.start_time
                        actual_rate = self.frames_produced / elapsed
                        queue_size = data_queue.qsize()
                        print(f"[Producer] Frames: {self.frames_produced} | "
                              f"Rate: {actual_rate:.2f} Hz | Queue: {queue_size}")
                
                except Full:
                    # Queue full, consumer is slow - wait and retry
                    pass
                
                # Sleep to maintain frame rate
                frame_duration = time.time() - frame_start
                sleep_time = max(0, self.frame_interval - frame_duration)
                if sleep_time > 0:
                    time.sleep(sleep_time)
        
        except Exception as e:
            print(f"FrameProducer error: {e}")
            import traceback
            traceback.print_exc()
        
        finally:
            self.running = False
            elapsed = time.time() - self.start_time
            actual_rate = self.frames_produced / elapsed if elapsed > 0 else 0
            print(f"\nFrameProducer stopped:")
            print(f"  - Total frames: {self.frames_produced}")
            print(f"  - Duration: {elapsed:.2f}s")
            print(f"  - Average rate: {actual_rate:.2f} Hz")
    
    def stop(self):
        """Stop the producer (for threaded mode)."""
        self.running = False
    
    def get_stats(self) -> dict:
        """
        Get producer statistics.
        
        Returns:
            dict with keys: frames_produced, elapsed_time, average_rate
        """
        elapsed = time.time() - self.start_time if self.start_time else 0
        avg_rate = self.frames_produced / elapsed if elapsed > 0 else 0
        
        return {
            'frames_produced': self.frames_produced,
            'elapsed_time': elapsed,
            'average_rate': avg_rate,
            'target_rate': self.frame_rate
        }


def create_producer(mode: str = "simulation", **kwargs):
    """Factory function to create a frame producer.

    Selects between the simulation ``FrameProducer`` (reads from a ``.pcd``
    file) and the live ``UartFrameProducer`` (reads UART data from the
    IWR6843 radar).  See ADR-016 for details.

    Args:
        mode: ``"simulation"`` or ``"uart"``.
        **kwargs: Forwarded to the chosen producer constructor.
            For ``"simulation"``: ``pcd_path``, ``frame_rate``, ``add_noise``, ``noise_stddev``.
            For ``"uart"``: ``config_file``, ``cli_port``, ``data_port``.

    Returns:
        A producer instance with a ``run_threaded()`` method.
    """
    if mode == "simulation":
        return FrameProducer(**kwargs)
    elif mode == "uart":
        import sys as _sys
        _uart_path = str(Path(__file__).parent.parent.parent / "data-link" / "kirkster96_modified_scripts")
        if _uart_path not in _sys.path:
            _sys.path.insert(0, _uart_path)
        from read_tlv_terminal import UartFrameProducer
        return UartFrameProducer(**kwargs)
    else:
        raise ValueError(f"Unknown producer mode: {mode!r}. Use 'simulation' or 'uart'.")


def test_producer(pcd_path: str = 'golden_test_data.pcd', max_frames: int = 20):
    """
    Test the frame producer with simple iteration.
    
    Args:
        pcd_path: Path to test point cloud file
        max_frames: Number of frames to generate for test
    """
    print("="*60)
    print("Testing FrameProducer (single-threaded mode)")
    print("="*60)
    
    producer = FrameProducer(pcd_path, frame_rate=4.0, add_noise=True)
    
    start = time.time()
    frame_count = 0
    
    for pcd in producer.generate_frames(max_frames=max_frames, verbose=True):
        frame_count += 1
        num_points = len(pcd.points)
        print(f"Frame {frame_count}: {num_points} points")
    
    elapsed = time.time() - start
    actual_rate = frame_count / elapsed
    
    print("\n" + "="*60)
    print(f"Test complete:")
    print(f"  - Frames generated: {frame_count}")
    print(f"  - Duration: {elapsed:.2f}s")
    print(f"  - Actual rate: {actual_rate:.2f} Hz")
    print(f"  - Target rate: {producer.frame_rate} Hz")
    print("="*60)


if __name__ == "__main__":
    # Test with golden_test_data.pcd if available
    import sys
    
    if len(sys.argv) > 1:
        test_pcd_path = sys.argv[1]
    else:
        # Try to find golden_test_data.pcd
        test_pcd_path = Path(__file__).parent.parent / 'golden_test_data.pcd'
        if not test_pcd_path.exists():
            test_pcd_path = 'golden_test_data.pcd'
    
    try:
        test_producer(str(test_pcd_path), max_frames=20)
    except FileNotFoundError as e:
        print(f"Error: {e}")
        print("\nUsage: python data_producer.py [path_to_pcd_file]")
