#!/usr/bin/env python
"""
SmartRoad Launcher — runs Dashboard, API Server, or both.
Usage:
    python run.py              # Dashboard only (default)
    python run.py --api        # API server only
    python run.py --all        # Both Dashboard + API
    python run.py --init-db    # Initialize database only
    python run.py --cli        # Run CLI (interactive)
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path


def ensure_uv() -> None:
    """Check uv is available."""
    try:
        subprocess.run(["uv", "--version"], check=True, capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("[ERROR] uv not found. Install: pip install uv")
        sys.exit(1)


def ensure_deps() -> None:
    """Install dependencies via uv."""
    print("[INFO] Installing dependencies with uv...")
    subprocess.run(["uv", "pip", "install", "-q", "-r", "requirements.txt"], check=True)


def init_database() -> None:
    """Initialize SQLite database with schema and seed data."""
    print("[INFO] Initializing database...")
    subprocess.run([
        "uv", "run", "python", "-c",
        "from app.repositories.sqlite_repository import SQLiteRepository; "
        "from app.core.config import get_settings; "
        "SQLiteRepository(get_settings().database_url).initialize(); "
        "print('Database ready')"
    ], check=True, env={**os.environ, "PYTHONPATH": "."})


def run_dashboard() -> None:
    """Launch Streamlit dashboard via uv."""
    print("[INFO] Starting Dashboard at http://localhost:8501")
    print("   Press Ctrl+C to stop")
    # Use python -m streamlit to ensure PYTHONPATH propagates to child process
    env = {**os.environ, "PYTHONPATH": "."}
    subprocess.run([
        "uv", "run", "python", "-m", "streamlit", "run", "app/dashboard/app.py",
        "--server.port", "8501", "--server.headless", "true"
    ], env=env)


def run_api() -> None:
    """Launch FastAPI server via uv."""
    print("[INFO] Starting API at http://localhost:8000/docs")
    print("   Press Ctrl+C to stop")
    subprocess.run([
        "uv", "run", "uvicorn", "app.main:app",
        "--host", "0.0.0.0", "--port", "8000", "--reload"
    ], env={**os.environ, "PYTHONPATH": "."})


def run_cli() -> None:
    """Run CLI interactively via uv."""
    print("[INFO] Starting CLI (type 'smartroad --help' for commands)")
    subprocess.run(["uv", "run", "python", "-m", "app.cli.commands"], env={**os.environ, "PYTHONPATH": "."})


def main():
    parser = argparse.ArgumentParser(description="SmartRoad Launcher")
    parser.add_argument("--api", action="store_true", help="Run API server only")
    parser.add_argument("--all", action="store_true", help="Run both Dashboard and API")
    parser.add_argument("--init-db", action="store_true", help="Initialize database only")
    parser.add_argument("--cli", action="store_true", help="Run CLI")
    parser.add_argument("--no-deps", action="store_true", help="Skip dependency sync")
    args = parser.parse_args()

    # Change to script directory (project root)
    os.chdir(Path(__file__).parent)

    ensure_uv()

    if not args.no_deps:
        ensure_deps()

    if args.init_db:
        init_database()
        return

    init_database()  # Always ensure DB exists

    if args.cli:
        run_cli()
    elif args.api:
        run_api()
    elif args.all:
        print("[INFO] Starting both Dashboard and API...")
        print("   Dashboard: http://localhost:8501")
        print("   API:       http://localhost:8000/docs")
        print("   Press Ctrl+C to stop both")
        import threading
        t1 = threading.Thread(target=run_dashboard, daemon=True)
        t2 = threading.Thread(target=run_api, daemon=True)
        t1.start()
        t2.start()
        try:
            t1.join()
            t2.join()
        except KeyboardInterrupt:
            print("\n[INFO] Shutting down...")
    else:
        # Default: Dashboard only
        run_dashboard()


if __name__ == "__main__":
    main()