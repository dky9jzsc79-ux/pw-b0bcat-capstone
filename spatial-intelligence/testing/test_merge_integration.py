"""
ADR-016 Merge Integration Tests

Verifies the Data-Link / Spatial-Intelligence merge requirements:
- LifoQueue is used for data_queue in runners (ADR-003 compliance)
- UartFrameProducer has the same run_threaded interface as FrameProducer
- Factory function creates correct producer types

Usage:
    pytest test_merge_integration.py -v
"""

import inspect
import sys
import threading
import time
from pathlib import Path
from queue import LifoQueue, Full

import numpy as np
import open3d as o3d
import pytest

# Add parent directories to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
sys.path.insert(
    0,
    str(Path(__file__).parent.parent.parent / "data-link" / "kirkster96_modified_scripts"),
)

from pipeline.data_producer import FrameProducer, create_producer


# =============================================================================
# ADR-003: LifoQueue Compliance
# =============================================================================

class TestLifoQueueCompliance:
    """Verify data_queue uses LifoQueue (ADR-003)."""

    def test_runners_import_lifo_queue(self):
        """runners.py must import LifoQueue."""
        runners_path = Path(__file__).parent.parent / "pipeline" / "runners.py"
        source = runners_path.read_text()
        assert "LifoQueue" in source, "runners.py must import LifoQueue"

    def test_data_queue_is_lifo_in_source(self):
        """Both runner functions must instantiate data_queue as LifoQueue."""
        runners_path = Path(__file__).parent.parent / "pipeline" / "runners.py"
        source = runners_path.read_text()
        # There should be no 'data_queue = Queue(' (FIFO) remaining
        import re
        fifo_pattern = re.compile(r'data_queue\s*=\s*Queue\(')
        matches = fifo_pattern.findall(source)
        assert len(matches) == 0, (
            f"Found FIFO Queue for data_queue in runners.py: {matches}"
        )

    def test_lifo_queue_semantics(self):
        """LifoQueue returns newest item first (stack behavior)."""
        q = LifoQueue(maxsize=10)
        q.put("frame_old")
        q.put("frame_new")
        # LIFO: newest item should come out first
        assert q.get() == "frame_new"
        assert q.get() == "frame_old"


# =============================================================================
# ADR-016: UartFrameProducer Interface Compatibility
# =============================================================================

class TestUartFrameProducerInterface:
    """Verify UartFrameProducer has the same interface as FrameProducer."""

    def test_uart_producer_class_exists(self):
        """UartFrameProducer class must be importable."""
        from read_tlv_terminal import UartFrameProducer
        assert UartFrameProducer is not None

    def test_uart_producer_has_run_threaded(self):
        """UartFrameProducer must have run_threaded method."""
        from read_tlv_terminal import UartFrameProducer
        assert hasattr(UartFrameProducer, 'run_threaded')
        assert callable(getattr(UartFrameProducer, 'run_threaded'))

    def test_uart_producer_has_stop(self):
        """UartFrameProducer must have stop method."""
        from read_tlv_terminal import UartFrameProducer
        assert hasattr(UartFrameProducer, 'stop')
        assert callable(getattr(UartFrameProducer, 'stop'))

    def test_run_threaded_signature_compatible(self):
        """UartFrameProducer.run_threaded params must match FrameProducer."""
        from read_tlv_terminal import UartFrameProducer

        sim_sig = inspect.signature(FrameProducer.run_threaded)
        uart_sig = inspect.signature(UartFrameProducer.run_threaded)

        sim_params = set(sim_sig.parameters.keys()) - {'self'}
        uart_params = set(uart_sig.parameters.keys()) - {'self'}

        # UartFrameProducer must accept at least the same parameters
        assert sim_params <= uart_params, (
            f"UartFrameProducer.run_threaded missing params: "
            f"{sim_params - uart_params}"
        )

    def test_uart_producer_stop_sets_flag(self):
        """Calling stop() must set running = False."""
        from read_tlv_terminal import UartFrameProducer
        producer = UartFrameProducer(config_file="dummy.cfg")
        producer.running = True
        producer.stop()
        assert producer.running is False


# =============================================================================
# ADR-016: Factory Function
# =============================================================================

class TestProducerFactory:
    """Verify create_producer factory function."""

    def test_simulation_mode(self):
        """create_producer('simulation') returns FrameProducer."""
        pcd_path = Path(__file__).parent.parent.parent / "golden_test_data.pcd"
        producer = create_producer(mode="simulation", pcd_path=str(pcd_path))
        assert isinstance(producer, FrameProducer)

    def test_uart_mode(self):
        """create_producer('uart') returns UartFrameProducer."""
        from read_tlv_terminal import UartFrameProducer
        producer = create_producer(mode="uart", config_file="dummy.cfg")
        assert isinstance(producer, UartFrameProducer)

    def test_invalid_mode_raises(self):
        """create_producer with unknown mode raises ValueError."""
        with pytest.raises(ValueError, match="Unknown producer mode"):
            create_producer(mode="unknown")

    def test_factory_both_have_run_threaded(self):
        """Both factory outputs expose run_threaded."""
        from read_tlv_terminal import UartFrameProducer

        pcd_path = Path(__file__).parent.parent.parent / "golden_test_data.pcd"
        sim = create_producer(mode="simulation", pcd_path=str(pcd_path))
        uart = create_producer(mode="uart", config_file="dummy.cfg")

        assert hasattr(sim, 'run_threaded')
        assert hasattr(uart, 'run_threaded')

    def test_factory_both_have_stop(self):
        """Both factory outputs expose stop."""
        from read_tlv_terminal import UartFrameProducer

        pcd_path = Path(__file__).parent.parent.parent / "golden_test_data.pcd"
        sim = create_producer(mode="simulation", pcd_path=str(pcd_path))
        uart = create_producer(mode="uart", config_file="dummy.cfg")

        assert hasattr(sim, 'stop')
        assert hasattr(uart, 'stop')


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
