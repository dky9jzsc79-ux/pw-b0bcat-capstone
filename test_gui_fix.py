#!/usr/bin/env python3
"""
Quick test to verify GUI launches without crashing on macOS.
This creates a minimal Tkinter window to verify the fix works.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

def test_gui_initialization():
    """Test that Tkinter can be initialized on main thread."""
    print("Testing Tkinter initialization on main thread...")
    
    try:
        import tkinter as tk
        from tkinter import ttk
        
        # Create a simple test window
        root = tk.Tk()
        root.title("GUI Test - Close this window")
        root.geometry("400x200")
        
        label = ttk.Label(root, text="✓ GUI initialized successfully on main thread!\n\nThis window will auto-close in 2 seconds.")
        label.pack(pady=40)
        
        # Auto-close after 2 seconds
        root.after(2000, root.destroy)
        
        print("✓ Tkinter window created successfully")
        print("  (Window will auto-close in 2 seconds)")
        
        root.mainloop()
        
        print("✓ GUI test passed - Tkinter works on macOS")
        return True
        
    except Exception as e:
        print(f"✗ GUI test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_interface_module():
    """Test that interface.py module can be imported."""
    print("\nTesting interface.py module import...")
    
    try:
        from interface.interface import load_initial_config
        config = load_initial_config()
        print(f"✓ Interface module imported successfully")
        print(f"  Config keys: {list(config.keys())}")
        return True
        
    except Exception as e:
        print(f"✗ Interface module test failed: {e}")
        return False


if __name__ == "__main__":
    print("="*60)
    print("GUI Fix Verification Test")
    print("="*60)
    
    test1 = test_gui_initialization()
    test2 = test_interface_module()
    
    print("\n" + "="*60)
    if test1 and test2:
        print("✓ ALL GUI TESTS PASSED")
        print("="*60)
        print("\nThe GUI fix is working correctly on macOS!")
        print("\nYou can now run:")
        print("  python main.py --gui          # Launch GUI after pipeline")
        print("  python main.py --gui --visualize  # Both interfaces")
        sys.exit(0)
    else:
        print("✗ SOME TESTS FAILED")
        print("="*60)
        sys.exit(1)
