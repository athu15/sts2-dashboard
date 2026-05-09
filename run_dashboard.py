"""Entry point: ``python run_dashboard.py`` -> ``streamlit run`` the app."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    app = Path(__file__).parent / "sts2_dashboard" / "app.py"
    sys.exit(
        subprocess.call(
            ["streamlit", "run", str(app), "--server.headless", "false", *sys.argv[1:]]
        )
    )
