"""Start the dashboard, API, or a one-time import of the configured RSS feeds."""

import argparse
from pathlib import Path
import subprocess
import sys

PROJECT_DIR = Path(__file__).resolve().parent
API_COMMAND = [sys.executable, "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
FRONTEND_COMMAND = [
    sys.executable, "-m", "streamlit", "run", "frontend/streamlit_app.py",
    "--server.port", "8501", "--server.address", "0.0.0.0", "--server.headless", "true",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ingest", action="store_true", help="Import RSS articles and build the index.")
    mode.add_argument("--api", action="store_true", help="Start only FastAPI on port 8000.")
    mode.add_argument("--frontend", action="store_true", help="Start only Streamlit on port 8501.")
    args = parser.parse_args()

    if args.ingest:
        from scheduler.update_news import run_ingestion_pipeline

        result = run_ingestion_pipeline()
        print(f"New articles: {result['new_articles']}, indexed: {result['embedded']}")
        return 0
    if args.api:
        return subprocess.call([*API_COMMAND, "--reload"], cwd=PROJECT_DIR)
    if args.frontend:
        return subprocess.call(FRONTEND_COMMAND, cwd=PROJECT_DIR)

    print("Dashboard: http://localhost:8501 | API docs: http://localhost:8000/docs", flush=True)
    # Run the API alongside Streamlit and stop it when the dashboard exits.
    api = subprocess.Popen(API_COMMAND, cwd=PROJECT_DIR)
    try:
        return subprocess.call(FRONTEND_COMMAND, cwd=PROJECT_DIR)
    finally:
        api.terminate()
        api.wait()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
