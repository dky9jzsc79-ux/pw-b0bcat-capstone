"""
Spatial Intelligence Test Suite

Test modules for Final Product Specification Section 8.4 verification.

Modules:
    test_data_gen: PointCloudGenerator for synthetic test data
    test_spatial_subsystem: Pytest test suite for pipeline verification
"""

from testing.test_data_gen import PointCloudGenerator, generate_test_scene, MAX_SCENE_POINTS

__all__ = ['PointCloudGenerator', 'generate_test_scene', 'MAX_SCENE_POINTS']
