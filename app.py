"""Simple launcher for the Navigation Assistance System.

Run from the project root:

    python app.py

Then open:

    http://127.0.0.1:8000/navigation
"""

from __future__ import annotations

from pathlib import Path
import sys


def main() -> None:
    project_root = Path(__file__).resolve().parent
    venv_site_packages = project_root / ".venv" / "Lib" / "site-packages"
    if venv_site_packages.exists():
        sys.path.insert(0, str(venv_site_packages))

    try:
        import uvicorn
    except ModuleNotFoundError:
        print("Missing dependency: uvicorn")
        print("First install dependencies with:")
        print(r"  .\setup_demo_windows.bat")
        print("or:")
        print("  python -m pip install -r requirements-demo.txt")
        sys.exit(1)

    uvicorn.run(
        "backend.app:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )


if __name__ == "__main__":
    main()
