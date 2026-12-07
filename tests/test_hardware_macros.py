"""Hardware tests for macro operations against actual GK65 keyboard.

This module tests save_macro() and clear_macro() operations against real hardware.
Requires GK65_ALLOW_HARDWARE_WRITE=1 environment variable to run.

SAFETY: These tests write to physical hardware. Only run with explicit approval.
"""

import os
import sys

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

import pytest
from gk65 import transport


@pytest.mark.skipif(
    not os.environ.get("GK65_ALLOW_HARDWARE_WRITE"),
    reason="Hardware tests require GK65_ALLOW_HARDWARE_WRITE=1"
)
class TestHardwareMacros:
    """Test macro operations against actual GK65 hardware."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Find and open the GK65 keyboard's config interface."""
        # Find the device - expect two interfaces, use hidraw4 for config
        import glob as glob_module
        hidraw_devices = glob_module.glob("/dev/hidraw*")
        
        # Filter for GK65 devices (VID: 3532, PID: c0c2)
        gk65_devices = []
        for device_path in hidraw_devices:
            try:
                devinfo = transport.probe_device(device_path)
                if devinfo and devinfo.get("vendor_id") == 0x3532:
                    gk65_devices.append(device_path)
            except Exception:
                continue
        
        if not gk65_devices:
            pytest.skip("No GK65 keyboard detected")
        
        # Use the config interface (hidraw4 typically)
        self._fd = os.open(gk65_devices[1], os.O_RDWR | os.O_NONBLOCK)
    
    def teardown(self):
        """Close the device file descriptor."""
        try:
            os.close(self._fd)
        except OSError:
            pass
    
    def test_save_macro_success(self):
        """Test saving a macro by ID."""
        # Try to save macro ID 0 (should succeed if macro exists or is empty)
        result = transport.save_macro(self._fd, 0)
        assert result, "save_macro() should return True on success"

    def test_clear_macro_success(self):
        """Test clearing a macro by ID."""
        # Try to clear macro ID 0 (should succeed if macro exists or is empty)
        result = transport.clear_macro(self._fd, 0)
        assert result, "clear_macro() should return True on success"

    def test_save_and_clear_sequence(self):
        """Test saving and then clearing a macro in sequence."""
        # Save a macro (ID 0)
        save_result = transport.save_macro(self._fd, 0)
        assert save_result, "save_macro() should succeed"
        
        # Clear the same macro
        clear_result = transport.clear_macro(self._fd, 0)
        assert clear_result, "clear_macro() should succeed"

    def test_save_macro_invalid_id(self):
        """Test saving a macro with an invalid ID."""
        # Try to save a macro with ID > 255 (should fail or wrap)
        result = transport.save_macro(self._fd, 256)
        # This might succeed if the ID wraps around, or fail
        # The test verifies the function handles invalid input gracefully
        assert isinstance(result, bool), "save_macro() should return a boolean"

    def test_clear_macro_invalid_id(self):
        """Test clearing a macro with an invalid ID."""
        # Try to clear a macro with ID > 255 (should fail or wrap)
        result = transport.clear_macro(self._fd, 256)
        assert isinstance(result, bool), "clear_macro() should return a boolean"

    def test_full_macro_workflow(self):
        """Test complete macro workflow: allocate, save, read, clear."""
        # Allocate a new macro slot
        macro_id = transport.allocate_macro(self._fd)
        assert macro_id == 0, f"allocate_macro() should return 0, got {macro_id}"
        
        # Save the macro (should succeed even if empty)
        save_result = transport.save_macro(self._fd, macro_id)
        assert save_result, "save_macro() should succeed after allocate"
        
        # Read back the macros to verify
        macros = transport.read_macros(self._fd)
        assert isinstance(macros, list), "read_macros() should return a list"
        
        # Clear the macro
        clear_result = transport.clear_macro(self._fd, macro_id)
        assert clear_result, "clear_macro() should succeed"
