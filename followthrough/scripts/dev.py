"""Run local FOLLOWTHROUGH API/worker/web; Ctrl-C stops all children.

Postgres must already be healthy (`docker compose up -d --wait db`).
Uses loopback8100/3100 and persisted durable worker, never public exposure.
"""
import os
from pathlib import Path
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    children = []
    env = {**os.environ, "BACKEND_URL": os.environ.get("BACKEND_URL", "http://127.0.0.1:8100"), "NEXT_TELEMETRY_DISABLED": "1"}
    commands = [
        (["uv", "run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8100", "--no-access-log", "--no-proxy-headers"], ROOT / "apps/api"),
        (["uv", "run", "python", "-m", "app.worker"], ROOT / "apps/api"),
        (["npm", "run", "dev", "--", "--hostname", "127.0.0.1", "--port", "3100"], ROOT / "apps/web"),
    ]
    try:
        subprocess.run(["uv", "run", "python", "-m", "app.migrate"], cwd=ROOT/"apps/api", env=env, check=True)
        for command, cwd in commands:
            children.append(subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True))
        print("FOLLOWTHROUGH: http://127.0.0.1:3100 | API8100 | durable worker running", flush=True)
        while all(p.poll() is None for p in children):
            time.sleep(.4)
        return next((p.returncode for p in children if p.returncode is not None), 1)
    except KeyboardInterrupt:
        return 0
    finally:
        for p in children:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
        for p in children:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()


if __name__ == "__main__":
    raise SystemExit(main())
