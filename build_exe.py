"""
Build script to package win-services-tui.py into a standalone Windows executable.

Usage:
    python build_exe.py
"""

import os
import shutil
import sys

try:
    import PyInstaller.__main__
except ImportError:
    print("PyInstaller is required. Install it with: pip install pyinstaller", file=sys.stderr)
    sys.exit(1)


def main() -> None:
    root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(root)

    for folder in ("build", "dist"):
        shutil.rmtree(folder, ignore_errors=True)

    args = [
        "--onefile",
        "--console",
        "--uac-admin",
        "--name", "win-services-tui",
        "--specpath", "build",
        "--paths", root,
        "--hidden-import", "psutil",
        "--hidden-import", "service_sorter",
        "--hidden-import", "service_load",
        "--hidden-import", "service_manager",
        "win-services-tui.py",
    ]
    PyInstaller.__main__.run(args)

    exe_path = os.path.join(root, "dist", "win-services-tui.exe")
    if not os.path.exists(exe_path):
        raise FileNotFoundError(f"Build finished but {exe_path} was not found.")
    print(f"Build succeeded: {exe_path}")


if __name__ == "__main__":
    main()
