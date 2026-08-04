"""PyInstaller entry point.

``gui.py`` uses package-relative imports, so the frozen exe cannot use it as the
top-level script directly. This thin launcher imports the package normally and
calls into it.
"""

from lan_speed_checker.gui import main

if __name__ == "__main__":
    main()
