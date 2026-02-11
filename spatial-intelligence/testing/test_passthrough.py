"""
Passthrough Mode Tests

Verifies the passthrough rendering feature that bypasses spatial-intelligence
processing and renders raw Open3D PointCloud frames directly.

Tests cover:
- generate_passthrough_render_dict produces a GUI-compatible render_dict
- Render dict structure matches the contract expected by streaming_gui
- Passthrough parameter wiring in runner functions

Usage:
    pytest test_passthrough.py -v
"""

import re
import sys
import threading
import time
from pathlib import Path
from queue import LifoQueue, Queue, Empty

import numpy as np
import open3d as o3d
import pytest

# Add parent directories to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.rendering import generate_passthrough_render_dict


# =============================================================================
# Passthrough render dict structure
# =============================================================================

class TestPassthroughRenderDict:
    """Verify generate_passthrough_render_dict produces a valid render dict."""

    @pytest.fixture
    def sample_pcd(self):
        """Create a simple Open3D PointCloud with 100 random points."""
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(np.random.rand(100, 3))
        return pcd

    def test_returns_dict(self, sample_pcd):
        """Passthrough render dict must be a dict."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        assert isinstance(result, dict)

    def test_ground_points_match_input(self, sample_pcd):
        """All input points should appear as ground_points."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        expected = np.asarray(sample_pcd.points)
        np.testing.assert_array_equal(result['ground_points'], expected)

    def test_ground_colors_shape(self, sample_pcd):
        """ground_colors must be Nx3, same length as ground_points."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        assert result['ground_colors'].shape == (100, 3)

    def test_noise_points_empty(self, sample_pcd):
        """Passthrough should have no noise points."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        assert result['noise_points'].shape == (0, 3)
        assert result['noise_colors'].shape == (0, 3)

    def test_bounding_boxes_empty(self, sample_pcd):
        """Passthrough should have no bounding boxes."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        assert result['bounding_boxes'] == []

    def test_hazard_summary_zero(self, sample_pcd):
        """Passthrough hazard summary must report zero hazards."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        summary = result['hazard_summary']
        assert summary['total_hazards'] == 0
        assert summary['slope_hazard'] is False
        assert summary['num_rock_hazards'] == 0
        assert summary['num_crater_hazards'] == 0

    def test_has_plane_equation(self, sample_pcd):
        """Passthrough must include a stub plane_equation."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        assert 'plane_equation' in result
        assert 'coefficients' in result['plane_equation']
        assert 'normal' in result['plane_equation']

    def test_reliability_warning_false(self, sample_pcd):
        """Passthrough reliability_warning should be False."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        assert result['reliability_warning'] is False

    def test_required_keys_present(self, sample_pcd):
        """All keys required by the streaming GUI must be present."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        required = {
            'ground_points', 'ground_colors',
            'noise_points', 'noise_colors',
            'bounding_boxes', 'hazard_summary',
            'plane_equation', 'reliability_warning',
        }
        assert required <= set(result.keys())

    def test_empty_point_cloud(self):
        """Passthrough should handle an empty PointCloud gracefully."""
        pcd = o3d.geometry.PointCloud()
        result = generate_passthrough_render_dict(pcd, verbose=False)
        assert result['ground_points'].shape == (0, 3)
        assert result['ground_colors'].shape == (0, 3)

    def test_hazard_summary_gui_keys(self, sample_pcd):
        """Hazard summary must include all keys used by streaming_gui._update_summary_display."""
        result = generate_passthrough_render_dict(sample_pcd, verbose=False)
        summary = result['hazard_summary']
        # Keys used in streaming_gui.py _update_summary_display
        assert 'total_hazards' in summary
        assert 'slope_hazard' in summary
        assert 'slope_angle_deg' in summary
        assert 'num_rock_hazards' in summary
        # Either 'num_crater_hazards' or 'crater_detected' must exist
        assert 'num_crater_hazards' in summary or 'crater_detected' in summary


# =============================================================================
# Runner passthrough parameter wiring
# =============================================================================

class TestRunnerPassthroughParameter:
    """Verify that runner functions accept the passthrough parameter."""

    def _runners_source(self):
        runners_path = Path(__file__).parent.parent / "pipeline" / "runners.py"
        return runners_path.read_text()

    def test_run_continuous_mode_has_passthrough_param(self):
        """run_continuous_mode must declare a 'passthrough' parameter."""
        source = self._runners_source()
        assert "def run_continuous_mode(" in source
        # Find the function signature block and check for passthrough
        import re
        match = re.search(
            r'def run_continuous_mode\([^)]*passthrough[^)]*\)', source, re.DOTALL
        )
        assert match is not None, "run_continuous_mode must have a 'passthrough' parameter"

    def test_run_continuous_mode_with_gui_has_passthrough_param(self):
        """run_continuous_mode_with_gui must declare a 'passthrough' parameter."""
        source = self._runners_source()
        assert "def run_continuous_mode_with_gui(" in source
        import re
        match = re.search(
            r'def run_continuous_mode_with_gui\([^)]*passthrough[^)]*\)', source, re.DOTALL
        )
        assert match is not None, "run_continuous_mode_with_gui must have a 'passthrough' parameter"

    def test_runners_import_passthrough_render(self):
        """runners.py must import generate_passthrough_render_dict."""
        source = self._runners_source()
        assert "generate_passthrough_render_dict" in source

    def test_passthrough_defaults_false(self):
        """passthrough default must be False in both runner functions."""
        source = self._runners_source()
        assert "passthrough=False" in source


# =============================================================================
# Passthrough consumer integration (lightweight, no GUI)
# =============================================================================

class TestPassthroughConsumerIntegration:
    """Verify that passthrough mode produces render dicts without calling the pipeline."""

    def test_passthrough_consumer_produces_render_dict(self):
        """A simple producer→passthrough→render_queue loop must work end-to-end."""
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(np.random.rand(50, 3))

        data_queue = LifoQueue(maxsize=5)
        render_queue = Queue(maxsize=5)
        stop_event = threading.Event()

        # Push one frame
        data_queue.put(pcd)

        # Simulate passthrough consumer: get frame, passthrough render, put result
        frame = data_queue.get(timeout=1.0)
        render_dict = generate_passthrough_render_dict(frame, verbose=False)
        render_queue.put(render_dict)

        result = render_queue.get(timeout=1.0)
        assert result['ground_points'].shape == (50, 3)
        assert result['hazard_summary']['total_hazards'] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
