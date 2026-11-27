#!/usr/bin/env python3
"""Starts the OpenClaw gateway after its boat.dev sandbox resumes.

The gateway the sandbox was stopped with leaves the locks of its state
behind, and a gateway started with them hangs. So the gateway is not
started when the machine starts: Time Atlas runs this in the sandbox, next
to setup.py, when it resumes it, and it removes the locks first:

    python3 resume.py
"""

import shutil
import subprocess

from setup import fail, openclaw, remove_gateway_lock

GATEWAY_UNIT = "openclaw-gateway.service"


def systemctl(*args):
    print(f"  systemctl --user {' '.join(args)}")
    return subprocess.run(["systemctl", "--user", *args]).returncode == 0


def gateway_running():
    """Whether systemd runs the gateway, as it does when it starts it with
    the machine. Without systemd, nothing does."""
    if not shutil.which("systemctl"):
        return False
    return subprocess.run(
        ["systemctl", "--user", "is-active", "--quiet", GATEWAY_UNIT]
    ).returncode == 0


def kill_gateway():
    """Kills the gateway, which hangs or has nothing to finish just after a
    resume: stopping it lets it finish, which takes half a minute. The stop
    is asked first, for systemd not to start it again when killed, and then
    waited for. Failing that, it is stopped by openclaw."""
    if systemctl("stop", "--no-block", GATEWAY_UNIT):
        # Its main process only: systemd cannot signal all of them in a
        # sandbox. The stop ends the others, if it has not already. Not
        # killed, the stop is just slower.
        systemctl(
            "kill", "--kill-whom=main", "--signal=SIGKILL", GATEWAY_UNIT
        )
        if systemctl("stop", GATEWAY_UNIT):
            return
    openclaw("gateway", "stop", "--force", check=False)


def main():
    if not shutil.which("openclaw"):
        fail("openclaw is not installed, or not on PATH")
    if shutil.which("systemctl"):
        # Set up to start with the machine, by setup.py or before.
        print("Keeping the OpenClaw gateway from starting with the machine...")
        systemctl("disable", GATEWAY_UNIT)
    if gateway_running():
        print("Killing the OpenClaw gateway started with the machine...")
        kill_gateway()
    print("Removing the OpenClaw gateway lock files...")
    remove_gateway_lock()
    print("Starting the OpenClaw gateway...")
    openclaw("gateway", "start")
    print("Done.")


if __name__ == "__main__":
    main()
