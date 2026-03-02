"""
Tests for configurable COM port support.

Verifies that serial port arguments can be provided via CLI in:
- read_tlv_terminal.py (--cli-port, --data-port)
- mmw_parse_script.py (--cli-port, --data-port)

Defaults must remain /dev/ttyACM0 and /dev/ttyACM1 (Raspberry Pi).

Usage:
    pytest test_configurable_ports.py -v
"""

import inspect
import re
import sys
from pathlib import Path

import pytest

# Add parent directories to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
sys.path.insert(
    0,
    str(Path(__file__).parent.parent.parent / "data-link"),
)


# =============================================================================
# read_tlv_terminal.py: Configurable COM Ports
# =============================================================================

class TestReadTlvTerminalPorts:
    """Verify read_tlv_terminal.py supports configurable COM ports."""

    def test_serial_config_accepts_port_args(self):
        """serialConfig() must accept cli_port and data_port parameters."""
        from read_tlv_terminal import serialConfig
        sig = inspect.signature(serialConfig)
        params = set(sig.parameters.keys())
        assert 'cli_port' in params, "serialConfig must accept cli_port"
        assert 'data_port' in params, "serialConfig must accept data_port"

    def test_serial_config_defaults_to_raspberry_pi(self):
        """serialConfig() defaults must be Raspberry Pi ports."""
        from read_tlv_terminal import serialConfig
        sig = inspect.signature(serialConfig)
        assert sig.parameters['cli_port'].default == '/dev/ttyACM0'
        assert sig.parameters['data_port'].default == '/dev/ttyACM1'

    def test_main_accepts_port_args(self):
        """main() must accept cli_port and data_port parameters."""
        from read_tlv_terminal import main
        sig = inspect.signature(main)
        params = set(sig.parameters.keys())
        assert 'cli_port' in params, "main must accept cli_port"
        assert 'data_port' in params, "main must accept data_port"

    def test_main_defaults_to_raspberry_pi(self):
        """main() port defaults must be Raspberry Pi ports."""
        from read_tlv_terminal import main
        sig = inspect.signature(main)
        assert sig.parameters['cli_port'].default == '/dev/ttyACM0'
        assert sig.parameters['data_port'].default == '/dev/ttyACM1'

    def test_stop_sensor_accepts_port_arg(self):
        """stopSensor() must accept cli_port parameter."""
        from read_tlv_terminal import stopSensor
        sig = inspect.signature(stopSensor)
        assert 'cli_port' in sig.parameters, "stopSensor must accept cli_port"

    def test_stop_sensor_defaults_to_raspberry_pi(self):
        """stopSensor() cli_port default must be Raspberry Pi port."""
        from read_tlv_terminal import stopSensor
        sig = inspect.signature(stopSensor)
        assert sig.parameters['cli_port'].default == '/dev/ttyACM0'

    def test_uart_producer_accepts_port_args(self):
        """UartFrameProducer must accept cli_port and data_port."""
        from read_tlv_terminal import UartFrameProducer
        sig = inspect.signature(UartFrameProducer.__init__)
        params = set(sig.parameters.keys())
        assert 'cli_port' in params
        assert 'data_port' in params

    def test_uart_producer_defaults_to_raspberry_pi(self):
        """UartFrameProducer defaults must be Raspberry Pi ports."""
        from read_tlv_terminal import UartFrameProducer
        sig = inspect.signature(UartFrameProducer.__init__)
        assert sig.parameters['cli_port'].default == '/dev/ttyACM0'
        assert sig.parameters['data_port'].default == '/dev/ttyACM1'

    def test_cli_has_port_arguments(self):
        """read_tlv_terminal.py __main__ block must have --cli-port and --data-port."""
        source_path = Path(__file__).parent.parent.parent / "data-link" / "read_tlv_terminal.py"
        source = source_path.read_text()
        assert "'--cli-port'" in source or '"--cli-port"' in source, (
            "read_tlv_terminal.py must have --cli-port argument"
        )
        assert "'--data-port'" in source or '"--data-port"' in source, (
            "read_tlv_terminal.py must have --data-port argument"
        )

    def test_no_hardcoded_ttyusb0_in_stop_sensor(self):
        """stopSensor() must not have hardcoded /dev/ttyUSB0."""
        source_path = Path(__file__).parent.parent.parent / "data-link" / "read_tlv_terminal.py"
        source = source_path.read_text()
        # Extract the stopSensor function body
        match = re.search(r'def stopSensor\(.*?\):\s*\n(.*?)(?=\ndef |\nclass |\Z)',
                          source, re.DOTALL)
        assert match is not None, "stopSensor function not found"
        func_body = match.group(1)
        assert '/dev/ttyUSB0' not in func_body, (
            "stopSensor should not hardcode /dev/ttyUSB0; use cli_port parameter"
        )


# =============================================================================
# mmw_parse_script.py: Configurable COM Ports
# =============================================================================

class TestMmwParseScriptPorts:
    """Verify mmw_parse_script.py supports configurable COM ports."""

    def test_serial_config_accepts_port_args(self):
        """serialConfig() in mmw_parse_script must accept port params."""
        source_path = Path(__file__).parent.parent.parent / "data-link" / "mmw_parse_script.py"
        source = source_path.read_text()
        match = re.search(r'def serialConfig\((.*?)\)', source)
        assert match is not None, "serialConfig function not found"
        params = match.group(1)
        assert 'cli_port' in params, "serialConfig must accept cli_port"
        assert 'data_port' in params, "serialConfig must accept data_port"

    def test_serial_config_defaults_to_raspberry_pi(self):
        """serialConfig() defaults must be Raspberry Pi ports, not Windows COM ports."""
        source_path = Path(__file__).parent.parent.parent / "data-link" / "mmw_parse_script.py"
        source = source_path.read_text()
        match = re.search(r'def serialConfig\((.*?)\)', source)
        assert match is not None
        params = match.group(1)
        assert '/dev/ttyACM0' in params, "cli_port default must be /dev/ttyACM0"
        assert '/dev/ttyACM1' in params, "data_port default must be /dev/ttyACM1"

    def test_no_hardcoded_com_ports(self):
        """serialConfig() must not have hardcoded Windows COM ports."""
        source_path = Path(__file__).parent.parent.parent / "data-link" / "mmw_parse_script.py"
        source = source_path.read_text()
        match = re.search(r'def serialConfig\(.*?\):\s*\n(.*?)(?=\ndef |\nclass |\Z)',
                          source, re.DOTALL)
        assert match is not None
        func_body = match.group(1)
        # Should not have hardcoded COM5/COM6
        assert "serial.Serial('COM" not in func_body, (
            "serialConfig should not hardcode Windows COM ports"
        )
        assert 'serial.Serial("COM' not in func_body, (
            "serialConfig should not hardcode Windows COM ports"
        )

    def test_main_accepts_port_args(self):
        """main() in mmw_parse_script must accept port params."""
        source_path = Path(__file__).parent.parent.parent / "data-link" / "mmw_parse_script.py"
        source = source_path.read_text()
        match = re.search(r'def main\((.*?)\)', source)
        assert match is not None, "main function not found"
        params = match.group(1)
        assert 'cli_port' in params, "main must accept cli_port"
        assert 'data_port' in params, "main must accept data_port"

    def test_cli_has_port_arguments(self):
        """mmw_parse_script.py __main__ block must have --cli-port and --data-port."""
        source_path = Path(__file__).parent.parent.parent / "data-link" / "mmw_parse_script.py"
        source = source_path.read_text()
        assert "'--cli-port'" in source or '"--cli-port"' in source, (
            "mmw_parse_script.py must have --cli-port argument"
        )
        assert "'--data-port'" in source or '"--data-port"' in source, (
            "mmw_parse_script.py must have --data-port argument"
        )


# =============================================================================
# main.py: Configurable COM Ports (already present, verify consistency)
# =============================================================================

class TestMainPyPorts:
    """Verify main.py port arguments default to Raspberry Pi."""

    def test_main_py_cli_port_default(self):
        """main.py --cli-port must default to /dev/ttyACM0."""
        source_path = Path(__file__).parent.parent.parent / "main.py"
        source = source_path.read_text()
        assert "default='/dev/ttyACM0'" in source or 'default="/dev/ttyACM0"' in source

    def test_main_py_data_port_default(self):
        """main.py --data-port must default to /dev/ttyACM1."""
        source_path = Path(__file__).parent.parent.parent / "main.py"
        source = source_path.read_text()
        assert "default='/dev/ttyACM1'" in source or 'default="/dev/ttyACM1"' in source


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
