"""Start the local Streamlit server and open both pages once per launch."""

from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
import webbrowser


def open_pages(server, base):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("Streamlit exited before startup completed.")
        try:
            with urlopen(base + "/_stcore/health", timeout=1) as response:
                if response.read().strip() == b"ok":
                    break
        except OSError:
            pass
        time.sleep(.2)
    else:
        raise TimeoutError("Streamlit did not become ready within 30 seconds.")

    for path in ("/", "/checkout"):
        if not webbrowser.open_new_tab(base + path):
            print("Could not open the browser automatically.", base + path)


def main():
    # A free local port lets this launch coexist with another project or preview.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [
        sys.executable, "-m", "streamlit", "run", "app.py",
        "--server.address=127.0.0.1", f"--server.port={port}",
        "--server.headless=true", "--browser.gatherUsageStats=false",
    ]
    with subprocess.Popen(command, cwd=Path(__file__).resolve().parent) as server:
        try:
            open_pages(server, f"http://127.0.0.1:{port}")
            server.wait()
        except KeyboardInterrupt:
            pass
        finally:
            if server.poll() is None:
                server.terminate()


if __name__ == "__main__":
    main()
