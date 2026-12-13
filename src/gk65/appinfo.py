"""Application identity shared by the CLI and the GTK layer.

This module keeps the application metadata independent from
``gk65.__init__`` so the new application code can be used and tested without
relying on unrelated working-tree changes.
"""

from __future__ import annotations

APP_ID = "io.github.irunatbullets.gk65"
APP_NAME = "GK65"
__version__ = "1.0.0"
