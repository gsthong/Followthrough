"""Start both local services; Ctrl-C terminates both, never publishes externally."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    children = []
    env = {**os.environ, "BACKEND_URL": os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")}
    commands = [
        (["uv", "run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-access-log", "--no-proxy-headers"], ROOT / "backend"),
        (["npm", "run", "dev", "--", "--hostname", "127.0.0.1", "--port", "3000"], ROOT / "frontend"),
    ]
    try:
        for command, cwd in commands:
            children.append(subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True))
        print("BEFORE local: http://127.0.0.1:3000 | API: http://127.0.0.1:8000", flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(.4)
        return next((child.returncode for child in children if child.returncode is not None), 1)
    except KeyboardInterrupt:
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        for child in children:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
