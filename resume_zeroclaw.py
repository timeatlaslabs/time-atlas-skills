#!/usr/bin/env python3
"""Starts the ZeroClaw daemon after its boat.dev sandbox resumes.

The daemon runs the agent's channels, the Time Atlas channel among them, so
the agent answers the Time Atlas chat only while it runs. Nothing starts it
with the machine: Time Atlas runs this in the sandbox, next to
setup_zeroclaw.py, when it resumes it:

    python3 resume_zeroclaw.py

The daemon is started detached, in a session of its own, so it outlives
this script, and its output goes to ~/.zeroclaw/daemon.log. A daemon that
was killed rather than stopped leaves its socket behind, which the next
one replaces, so there is nothing to clean up first.
"""

import os
import shutil
import socket
import subprocess
import sys
import time

from setup import fail

LOG_FILE = os.path.expanduser("~/.zeroclaw/daemon.log")
CONTROL_SOCKET = os.path.expanduser("~/.zeroclaw/data/daemon.sock")
# Where cargo install puts it, for a resume whose PATH lacks it.
FALLBACK_DIRS = ["~/.local/bin", "~/.cargo/bin"]
STARTUP_TIMEOUT = 30


def find_zeroclaw():
    found = shutil.which("zeroclaw")
    if found:
        return found
    for directory in FALLBACK_DIRS:
        path = os.path.join(os.path.expanduser(directory), "zeroclaw")
        if os.access(path, os.X_OK):
            return path
    fail("zeroclaw is not installed, or not on PATH")


def daemon_pids():
    """The running ZeroClaw daemons, not other zeroclaw commands."""
    result = subprocess.run(
        ["pgrep", "-u", str(os.getuid()), "-f", r"(^|/)zeroclaw daemon( |$)"],
        capture_output=True,
        text=True,
    )
    return [int(pid) for pid in result.stdout.split()]


def socket_answers():
    """Whether a daemon listens on the control socket. One that was killed
    leaves the socket file behind, but nothing answers on it."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        try:
            sock.connect(CONTROL_SOCKET)
        except OSError:
            return False
    return True


def start_daemon(zeroclaw, reason="resume"):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "ab") as log:
        log.write(f"\n--- {reason} {time.strftime('%Y-%m-%dT%H:%M:%S%z')} ---\n".encode())
        log.flush()
        process = subprocess.Popen(
            [zeroclaw, "daemon"],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            cwd=os.path.expanduser("~"),
        )
    return process


def run_daemon(zeroclaw, reason="resume"):
    """Starts the daemon detached and waits until it answers."""
    process = start_daemon(zeroclaw, reason)
    # Up once it answers on its control socket; gone if it exits first.
    deadline = time.monotonic() + STARTUP_TIMEOUT
    while time.monotonic() < deadline:
        if process.poll() is not None:
            fail(f"the ZeroClaw daemon exited with {process.returncode}: see {LOG_FILE}")
        if socket_answers():
            print(f"Done. The daemon runs as pid {process.pid}, logging to {LOG_FILE}.")
            return
        time.sleep(1)
    print(
        f"The daemon (pid {process.pid}) has not come up in {STARTUP_TIMEOUT}s: "
        f"see {LOG_FILE}",
        file=sys.stderr,
    )


def main():
    zeroclaw = find_zeroclaw()
    running = daemon_pids()
    if running:
        print(f"The ZeroClaw daemon is already running (pid {running[0]}).")
        return
    print("Starting the ZeroClaw daemon...")
    run_daemon(zeroclaw)


if __name__ == "__main__":
    main()
