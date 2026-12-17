import os
import sys
import subprocess
from pathlib import Path
import logging
from logging.handlers import RotatingFileHandler
import threading
import traceback
import socket
import time
import urllib.request
import urllib.error


def _configure_logging() -> Path:
    """Configure rotating local logs for the launcher and child services."""
    root = Path(__file__).resolve().parents[2]
    log_dir = root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    launcher_log = (log_dir / "launcher.log").resolve()
    if not any(
        isinstance(handler, RotatingFileHandler)
        and Path(handler.baseFilename) == launcher_log
        for handler in root_logger.handlers
    ):
        handler = RotatingFileHandler(
            launcher_log,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(formatter)
        root_logger.addHandler(handler)

    for service in ("streamlit", "fastapi"):
        service_logger = logging.getLogger(f"control_de_cultivos.{service}")
        service_logger.setLevel(logging.INFO)
        service_logger.propagate = False
        service_log = (log_dir / f"{service}.log").resolve()
        if not any(
            isinstance(handler, RotatingFileHandler)
            and Path(handler.baseFilename) == service_log
            for handler in service_logger.handlers
        ):
            handler = RotatingFileHandler(
                service_log,
                maxBytes=10 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
            handler.setFormatter(formatter)
            service_logger.addHandler(handler)

    return log_dir


def _capture_process_output(process: subprocess.Popen, service: str) -> None:
    """Drain a child process pipe into its rotating service log."""
    if process.stdout is None:
        return

    logger = logging.getLogger(f"control_de_cultivos.{service}")

    def consume_output():
        for line in process.stdout:
            logger.info(line.rstrip())

    threading.Thread(
        target=consume_output,
        name=f"{service}-log-reader",
        daemon=True,
    ).start()


def port_is_open(port: int) -> bool:
    """Return whether a TCP listener is available on localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def launch_streamlit_gui(port: int = 8000):
    """Launch Streamlit GUI in a separate process."""
    _configure_logging()
    root = Path(__file__).resolve().parents[2]
    app_file = root / "src" / "control_de_cultivos" / "main.py"
    
    cmd = [
        sys.executable, "-m", "streamlit", "run", 
        str(app_file),
        "--server.port", str(port),
        "--server.headless", "true",
        "--server.enableXsrfProtection", "false"
    ]
    
    if port_is_open(port):
        print(f"   ✓ Streamlit already running on http://localhost:{port}")
        return None

    print(f"▶ Starting Streamlit GUI on http://localhost:{port}")
    
    streamlit_process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        encoding="utf-8",
        errors="replace",
    )
    _capture_process_output(streamlit_process, "streamlit")

    print(f"   Process PID: {streamlit_process.pid}")
    logging.info("Started Streamlit process (pid=%s, port=%s)", streamlit_process.pid, port)
    return streamlit_process

def launch_fastapi_backend(port: int = 8001):
    """Launch FastAPI backend with better error handling."""
    _configure_logging()
    print(f"\n▶ Starting FastAPI Backend on http://localhost:{port}")

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
            if response.status == 200:
                print(f"   ✓ FastAPI already running on http://localhost:{port}")
                return None
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        pass

    # Check if uvicorn is available first
    try:
        from importlib.util import find_spec
        if not find_spec("uvicorn"):
            print("   ❌ ERROR: uvicorn not installed in virtual environment")
            print("   Install with: pip install uvicorn[standard]")
            return None
        
        # Check api.py exists
        api_path = Path(__file__).resolve().parents[2] / "src" / "control_de_cultivos" / "api.py"
        if not api_path.exists():
            print(f"   ❌ ERROR: api.py not found at {api_path}")
            return None
        
        root = Path(__file__).resolve().parents[2]
        src_root = root / "src"

        env = os.environ.copy()
        env["PYTHONPATH"] = str(src_root) + os.pathsep + env.get("PYTHONPATH", "")

        uvicorn_command = [
            sys.executable,
            "-m",
            "uvicorn",
            "control_de_cultivos.api:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--reload",
            "--reload-dir",
            str(src_root / "control_de_cultivos"),
            "--log-level",
            "info",
            "--no-access-log"
        ]
        
        print(f"   Command: {' '.join(uvicorn_command)}")
        print("   Request query parameters are omitted from access logs.")
        
        # Start FastAPI with better logging
        fastapi_process = subprocess.Popen(
            uvicorn_command,
            cwd=str(root),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            encoding="utf-8",
            errors="replace",
        )
        _capture_process_output(fastapi_process, "fastapi")
        
        print(f"   Process PID: {fastapi_process.pid}")
        logging.info("Started FastAPI process (pid=%s, port=%s)", fastapi_process.pid, port)
        
        # Give process time to start properly (increase timeout)
        time.sleep(2)  # Longer startup time
        
        # Check if process is still running
        if fastapi_process.poll() is None:  # Still running
            print("   ✓ FastAPI server started successfully")
            
            # Try to connect briefly to verify
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
                print("   ✓ Verified: Server responds to health check")
            except Exception as e:
                print(f"   ⚠ Warning: Health check failed: {e}")
            
            return fastapi_process
        
        else:
            print(f"   ❌ PROCESS DIED with exit code {fastapi_process.returncode}")
            logging.error(
                "FastAPI process exited during startup (exit_code=%s); see logs/fastapi.log",
                fastapi_process.returncode,
            )
            return None
    
    except ImportError as e:
        print(f"   ❌ ERROR: Cannot import uvicorn: {e}")
        return None
    except Exception as e:
        print(f"   ❌ ERROR: Failed to start FastAPI: {e}")
        traceback.print_exc()
        return None

def main():
    """Main entry point for the application."""
    log_dir = _configure_logging()
    logging.info("Starting services; logs are stored in %s", log_dir)
    streamlit_port = int(os.getenv("STREAMLIT_PORT", 8000))
    fastapi_port = int(os.getenv("FASTAPI_PORT", 8001))
    
    print("=" * 60)
    print("   CAP Management System")
    print("=" * 60)
    print(f"Starting services...")
    print(f"  • Streamlit GUI: http://localhost:{streamlit_port}")
    print(f"  • FastAPI API:   http://localhost:{fastapi_port}/docs")
    print("=" * 60)
    
    # Start both services
    streamlit_process = launch_streamlit_gui(port=streamlit_port)
    if int(os.getenv('SIMPLIFY_ARCHITECTURE', 0)) > 0:
        print('\n=> Simplifying system architecture...\n=> Blocking FastAPI proxi service.')
        fastapi_process = None
    else:
        fastapi_process = launch_fastapi_backend(port=fastapi_port)
    
    print("=" * 60)
    print(f"Services status:")
    if streamlit_process:
        print(f"  ✓ Streamlit PID: {streamlit_process.pid}")
    else:
        print(f"  ✗ Streamlit failed to start")
    
    if fastapi_process is None:
        print(f"  ⚠ FastAPI not started (errors above)")
    else:
        print(f"  ✓ FastAPI PID:   {fastapi_process.pid}")
    print("=" * 60)
    
    # Wait for processes
    try:
        if streamlit_process:
            streamlit_process.wait()
        if fastapi_process:
            fastapi_process.wait()
    except KeyboardInterrupt:
        print("\n\nShutting down CAP Management System...")
        if streamlit_process:
            streamlit_process.terminate()
        if fastapi_process and hasattr(fastapi_process, 'terminate'):
            fastapi_process.terminate()
        
        try:
            for process in [p for p in [streamlit_process, fastapi_process] if p]:
                process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            print("\nForce killing processes...")
            for process in [p for p in [streamlit_process, fastapi_process] if p]:
                process.kill()
    
    print("All services stopped.")
    logging.info("All services stopped")

if __name__ == "__main__":
    main()