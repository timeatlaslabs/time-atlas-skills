#!/usr/bin/env python3
"""Restarts the OpenClaw gateway after its boat.dev sandbox resumes.

The gateway the sandbox was stopped with can be left holding the locks of
its state, and never start again by itself. Time Atlas runs this in the
sandbox, next to setup.py, when it resumes it:

    python3 resume.py
"""

import shutil

from setup import fail, openclaw, remove_gateway_lock


def main():
    if not shutil.which("openclaw"):
        fail("openclaw is not installed, or not on PATH")
    print("Stopping the OpenClaw gateway...")
    openclaw("gateway", "stop", "--force", check=False)
    print("Removing the OpenClaw gateway lock files...")
    remove_gateway_lock()
    print("Starting the OpenClaw gateway...")
    openclaw("gateway", "start")
    print("Done.")


if __name__ == "__main__":
    main()
