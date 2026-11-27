#!/usr/bin/env python3
"""Sets up OpenClaw with Time Atlas: the skill, the MCP server and the
Time Atlas channel, which makes the agent answer the Time Atlas chat.

Get a code from Make Pat an Agent in the Time Atlas app, and run this
where OpenClaw runs:

    python3 setup.py CODE

The code is traded with Time Atlas for a token for the MCP server and one
for the channel, so there is no signing in with a browser.

If OpenClaw runs in a boat.dev sandbox, name it with --sandbox. Time Atlas
then resumes the sandbox for messages, and every two hours for a while,
and it stops when it has been idle for five minutes.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_SERVER = "https://ai.timeatlas.app"
SERVER_NAME = "time-atlas"
SKILL_NAME = "time-atlas"
PLUGIN_PACKAGE = "npm:@timeatlas/openclaw-timeatlas"
CHANNEL = "channels.timeatlas"
OWNERS = "commands.ownerAllowFrom"
# Who the channel says every message is from: the user who set it up.
CHANNEL_OWNER = "timeatlas:timeatlas-user"
# What openclaw says when its state is not free to change yet: the gateway
# has not let go of it, or maintenance holds it. Tried again for this long.
STATE_BUSY = ("Cannot admit", "offline maintenance", "ownership")
STATE_WAIT = 300
STATE_RETRY = 5


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def fetch_setup(server, code, sandbox):
    """Trades the code for the tokens. A code works for 15 minutes, and
    trading it again revokes the tokens it was traded for before."""
    body = {"code": code}
    if sandbox:
        body["sandbox"] = sandbox
    request = urllib.request.Request(
        f"{server}/agent/setup",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as err:
        try:
            message = json.load(err).get("error", err.reason)
        except ValueError:
            message = err.reason
        fail(f"Time Atlas did not take the code: {message}")
    except urllib.error.URLError as err:
        fail(f"could not reach Time Atlas at {server}: {err.reason}")


def openclaw(*args, check=True):
    """Runs an openclaw command, again while its state is busy. Its
    arguments may hold tokens, so they are not printed."""
    print(f"  openclaw {args[0]} {args[1]} ...")
    deadline = time.monotonic() + STATE_WAIT
    while True:
        result = subprocess.run(
            ["openclaw", *args], capture_output=True, text=True
        )
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        busy = any(text in result.stderr + result.stdout for text in STATE_BUSY)
        if result.returncode == 0 or not busy or time.monotonic() > deadline:
            break
        print(f"  OpenClaw is busy, trying again in {STATE_RETRY} s...")
        time.sleep(STATE_RETRY)
    if check and result.returncode != 0:
        fail(f"openclaw {args[0]} {args[1]} failed")
    return result.returncode == 0


def remove_gateway_lock():
    """Removes the lock files a gateway leaves when it does not stop
    cleanly, such as in a sandbox forked or stopped while it ran: OpenClaw
    says how, as the "command" of recover-lock."""
    result = subprocess.run(
        ["openclaw", "gateway", "recover-lock", "--json"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        fail(f"openclaw gateway recover-lock failed: {result.stderr.strip()}")
    try:
        command = json.loads(result.stdout).get("command")
    except (ValueError, AttributeError):
        fail("could not read what openclaw gateway recover-lock said")
    if not command:
        print("  No lock files.")
        return
    print(f"  {command if isinstance(command, str) else ' '.join(command)}")
    if subprocess.run(command, shell=isinstance(command, str)).returncode != 0:
        fail("could not remove the gateway lock files")


def add_channel_owner():
    """Makes the Time Atlas user an owner, so that the agent does for them
    what it does for its owner only, such as automations. The owners there
    are kept."""
    result = subprocess.run(
        ["openclaw", "config", "get", OWNERS, "--json"],
        capture_output=True,
        text=True,
    )
    owners = []
    # Fails for a list never set.
    if result.returncode == 0:
        try:
            owners = json.loads(result.stdout)
        except ValueError:
            fail(f"could not read {OWNERS}")
        if not isinstance(owners, list):
            fail(f"{OWNERS} is not a list")
    if CHANNEL_OWNER in owners:
        print("  Already an owner.")
        return
    openclaw(
        "config", "set", OWNERS, json.dumps(owners + [CHANNEL_OWNER]),
        "--strict-json",
    )


def install_skill():
    source = Path(__file__).resolve().parent / "skills" / SKILL_NAME
    if not source.is_dir():
        print("  The skill is not next to this script, skipped.")
        return
    state_dir = Path(
        os.environ.get("OPENCLAW_STATE_DIR", Path.home() / ".openclaw")
    )
    target = state_dir / "skills" / SKILL_NAME
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)
    print(f"  Copied to {target}")


def main():
    parser = argparse.ArgumentParser(
        description="Set up OpenClaw with Time Atlas."
    )
    parser.add_argument(
        "code", help="the code from Make Pat an Agent in the Time Atlas app"
    )
    parser.add_argument(
        "--sandbox",
        metavar="NAME",
        help="the boat.dev sandbox OpenClaw runs in, for Time Atlas to "
        "resume it for messages and stop it when idle",
    )
    parser.add_argument(
        "--install",
        action="store_true",
        help="also copy the Time Atlas skill to OpenClaw's skills",
    )
    parser.add_argument(
        "--server", default=DEFAULT_SERVER, help=argparse.SUPPRESS
    )
    parser.add_argument(
        "--no-start",
        action="store_true",
        help="do not start the OpenClaw gateway after setting up",
    )
    args = parser.parse_args()

    if not shutil.which("openclaw"):
        fail("openclaw is not installed, or not on PATH")
    server = args.server.rstrip("/")
    code = "".join(args.code.split()).replace("-", "").upper()

    print("Trading the code with Time Atlas...")
    setup = fetch_setup(server, code, args.sandbox)

    # Plugins cannot be installed while it runs. Not running is fine. It
    # asks first unless forced, as setup.py is not run in a terminal by Time
    # Atlas.
    print("Stopping the OpenClaw gateway...")
    openclaw("gateway", "stop", "--force", check=False)
    print("Removing the OpenClaw gateway lock files...")
    remove_gateway_lock()

    if args.install:
        print("Installing the Time Atlas skill...")
        install_skill()

    print("Adding the Time Atlas MCP server...")
    openclaw(
        "mcp",
        "set",
        SERVER_NAME,
        json.dumps(
            {
                "url": setup["mcp"]["url"],
                "transport": "streamable-http",
                "headers": {"Authorization": f"Bearer {setup['mcp']['token']}"},
            }
        ),
    )

    print("Installing the Time Atlas channel...")
    openclaw("plugins", "install", PLUGIN_PACKAGE, "--force")
    openclaw("config", "set", f"{CHANNEL}.token", setup["channel"]["token"])
    # Paired already: a code left from pairing by hand is not needed.
    openclaw("config", "unset", f"{CHANNEL}.pairingCode", check=False)
    if server != DEFAULT_SERVER:
        openclaw(
            "config", "set", f"{CHANNEL}.proxyUrl", setup["channel"]["proxyUrl"]
        )

    print("Making the Time Atlas chat an owner...")
    add_channel_owner()

    if args.no_start:
        print("Done. Start the OpenClaw gateway to start the channel.")
        return
    print("Starting the OpenClaw gateway...")
    if not openclaw("gateway", "start", check=False):
        print("Could not start it: start the gateway to start the channel.")
        return
    print("Done. The Time Atlas app shows when your agent has connected.")


if __name__ == "__main__":
    main()
