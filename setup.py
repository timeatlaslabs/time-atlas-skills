#!/usr/bin/env python3
"""Sets up OpenClaw with Time Atlas: the skill, the MCP server and the
Time Atlas channel, which makes the agent answer the Time Atlas chat.

Get a code from Make Pat an Agent in the Time Atlas app, and run this
where OpenClaw runs:

    python3 setup.py CODE

The code is traded with Time Atlas for a token for the MCP server and one
for the channel, so there is no signing in with a browser.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_SERVER = "https://ai.timeatlas.app"
SERVER_NAME = "time-atlas"
SKILL_NAME = "time-atlas"
PLUGIN_PACKAGE = "npm:@timeatlas/openclaw-timeatlas"
CHANNEL = "channels.timeatlas"


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def fetch_setup(server, code):
    """Trades the code for the tokens. A code works once."""
    request = urllib.request.Request(
        f"{server}/agent/setup",
        data=json.dumps({"code": code}).encode(),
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
    """Runs an openclaw command. Its arguments may hold tokens, so they
    are not printed."""
    print(f"  openclaw {args[0]} {args[1]} ...")
    result = subprocess.run(["openclaw", *args])
    if check and result.returncode != 0:
        fail(f"openclaw {args[0]} {args[1]} failed")
    return result.returncode == 0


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
        "--server", default=DEFAULT_SERVER, help=argparse.SUPPRESS
    )
    parser.add_argument(
        "--no-restart",
        action="store_true",
        help="do not restart the OpenClaw gateway",
    )
    args = parser.parse_args()

    if not shutil.which("openclaw"):
        fail("openclaw is not installed, or not on PATH")
    server = args.server.rstrip("/")
    code = "".join(args.code.split()).replace("-", "").upper()

    print("Trading the code with Time Atlas...")
    setup = fetch_setup(server, code)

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

    if args.no_restart:
        print("Done. Restart the OpenClaw gateway to start the channel.")
        return
    print("Restarting the OpenClaw gateway...")
    if not openclaw("gateway", "restart", check=False):
        print("Could not restart it: start the gateway to start the channel.")
        return
    print("Done. The Time Atlas app shows when your agent has connected.")


if __name__ == "__main__":
    main()
