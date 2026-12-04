#!/usr/bin/env python3
"""Stops the ZeroClaw daemon cleanly before its boat.dev sandbox stops.

boat runs ~/.boat/pre-stop, as the user and in the home folder, at every
stop but a forced one, before the last disk snapshot. Have it run this:

    mkdir -p ~/.boat
    printf '#!/bin/bash\\nexec python3 ~/time-atlas-skills/stop_zeroclaw.py\\n' > ~/.boat/pre-stop
    chmod +x ~/.boat/pre-stop

SIGTERM makes the daemon finish: it closes its databases and removes its
socket, which takes about a second, so the snapshot holds them whole.
resume_zeroclaw.py starts it again. boat gives the pre-stop 60 seconds, so
a daemon still running after STOP_TIMEOUT is killed, before boat gives up.
"""

import os
import signal
import subprocess
import time

STOP_TIMEOUT = 40


def daemon_pids():
    """The running ZeroClaw daemons, not other zeroclaw commands."""
    result = subprocess.run(
        ["pgrep", "-u", str(os.getuid()), "-f", r"(^|/)zeroclaw daemon( |$)"],
        capture_output=True,
        text=True,
    )
    return [int(pid) for pid in result.stdout.split()]


def signal_all(pids, sig):
    for pid in pids:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass


def main():
    pids = daemon_pids()
    if not pids:
        print("The ZeroClaw daemon is not running.")
        return
    print(f"Stopping the ZeroClaw daemon (pid {', '.join(map(str, pids))})...")
    signal_all(pids, signal.SIGTERM)
    deadline = time.monotonic() + STOP_TIMEOUT
    while time.monotonic() < deadline:
        if not daemon_pids():
            print("Done.")
            return
        time.sleep(0.5)
    left = daemon_pids()
    print(f"Still running after {STOP_TIMEOUT}s: killing pid {', '.join(map(str, left))}.")
    signal_all(left, signal.SIGKILL)


if __name__ == "__main__":
    main()
