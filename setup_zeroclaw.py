#!/usr/bin/env python3
"""Sets up ZeroClaw with Time Atlas: the Time Atlas MCP server, the Time
Atlas channel, which makes the agent answer the Time Atlas chat, and the
Time Atlas AI provider, OpenAI through Time Atlas, which the agent thinks
with.

Get a code from the Time Atlas app (Connect AI Assistant › OpenClaw), and
run this where ZeroClaw runs:

    python3 setup_zeroclaw.py CODE

The code is traded with Time Atlas for a token for the MCP server and one
for the channel, so there is no signing in with a browser. Both are granted
to the agent: the only one there is, or the one named with --agent. The
channel's token is also the AI provider's key: Time Atlas passes the
agent's model calls on to OpenAI, so the agent needs no key of its own.
Disconnecting the agent in the app revokes the token, and with it the
agent's model as well as its channel.

The channel is built into ZeroClaw from timeatlaslabs/zeroclaw, and missing
from other builds.
"""

import argparse
import json
import os
import shutil
import signal
import subprocess
import time

from resume_zeroclaw import LOG_FILE, daemon_pids, find_zeroclaw, run_daemon
from setup import DEFAULT_SERVER, SERVER_NAME, fail, fetch_setup

# Bundle aliases are lowercase letters, digits and underscores.
BUNDLE_NAME = "time_atlas"
CHANNEL = "timeatlas"
CHANNEL_ALIAS = "default"
# The AI provider: OpenAI's chat completions, through Time Atlas.
PROVIDER_TYPE = "openai"
PROVIDER_ALIAS = "time_atlas"
DEFAULT_MODEL = "gpt-6.2-sol"
# How long a model call may take: the provider does not stream, and a model
# that reasons can take minutes. As long as Time Atlas waits for OpenAI.
PROVIDER_TIMEOUT_SECS = 600


def zeroclaw(*args, stdin=None):
    """Runs a zeroclaw command and gives its output. Its arguments hold no
    tokens: those go through stdin."""
    result = subprocess.run(
        ["zeroclaw", *args], input=stdin, capture_output=True, text=True
    )
    if result.returncode != 0:
        fail(f"zeroclaw {' '.join(args[:2])} failed: {result.stderr.strip()}")
    return result.stdout


def check_channel():
    """Fails unless this ZeroClaw has the Time Atlas channel, before the
    code is used up."""
    schema = json.loads(zeroclaw("config", "schema"))
    channels = schema["properties"]["channels"]
    if "$ref" in channels:
        channels = schema["$defs"][channels["$ref"].rsplit("/", 1)[-1]]
    if CHANNEL not in channels.get("properties", {}):
        fail(
            "this ZeroClaw has no Time Atlas channel: install ZeroClaw from "
            "https://github.com/timeatlaslabs/zeroclaw"
        )


def pick_agent(agent):
    agents = zeroclaw("agents", "list").split()
    if agent:
        if agent not in agents:
            fail(f"there is no agent {agent}, only: {', '.join(agents)}")
        return agent
    if not agents:
        fail("ZeroClaw has no agent yet: run zeroclaw quickstart first")
    if len(agents) > 1:
        fail(f"name the agent with --agent: {', '.join(agents)}")
    return agents[0]


def agent_list(agent, field):
    """The agent's list, such as its channels, to add to."""
    answer = json.loads(zeroclaw("config", "get", f"agents.{agent}.{field}", "--json"))
    value = answer.get("value") or "[]"
    return json.loads(value) if isinstance(value, str) else value


def with_item(items, item):
    return items if item in items else items + [item]


def stop_daemons(timeout=10):
    """Stops daemons that run outside the service, which still hold the
    old config."""
    for pid in daemon_pids():
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + timeout
    while daemon_pids():
        if time.monotonic() > deadline:
            fail("the running ZeroClaw daemon did not stop: stop it and run resume_zeroclaw.py")
        time.sleep(0.5)


def start_detached():
    """Starts the daemon detached, as resume_zeroclaw.py does, when the
    service cannot be restarted, such as where none is installed."""
    if daemon_pids():
        print("Stopping the running ZeroClaw daemon...")
        stop_daemons()
    print(f"Starting the ZeroClaw daemon, logging to {LOG_FILE}...")
    run_daemon(find_zeroclaw(), "setup")


def main():
    parser = argparse.ArgumentParser(
        description="Set up ZeroClaw with Time Atlas."
    )
    parser.add_argument(
        "code", help="the code from Connect AI Assistant in the Time Atlas app"
    )
    parser.add_argument(
        "--agent", help="the agent to give Time Atlas to, if there are several"
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"the OpenAI model the agent thinks with (default {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--server", default=DEFAULT_SERVER, help=argparse.SUPPRESS
    )
    parser.add_argument(
        "--no-restart",
        action="store_true",
        help="do not restart the ZeroClaw service after setting up",
    )
    args = parser.parse_args()

    if not shutil.which("zeroclaw"):
        fail("zeroclaw is not installed, or not on PATH")
    server = args.server.rstrip("/")
    code = "".join(args.code.split()).replace("-", "").upper()
    check_channel()
    agent = pick_agent(args.agent)

    print("Trading the code with Time Atlas...")
    setup = fetch_setup(server, code, None)

    channel_ref = f"{CHANNEL}.{CHANNEL_ALIAS}"
    channel_path = f"/channels/{CHANNEL}/{CHANNEL_ALIAS}"
    server_path = f"/mcp/servers/{SERVER_NAME}"
    provider_path = f"/providers/models/{PROVIDER_TYPE}/{PROVIDER_ALIAS}"
    # Where the channel reaches Time Atlas, as Time Atlas says.
    proxy_url = (setup["channel"].get("proxyUrl") or server).rstrip("/")
    patch = [
        {"op": "add", "path": f"{server_path}/transport", "value": "http"},
        {"op": "add", "path": f"{server_path}/url", "value": setup["mcp"]["url"]},
        {
            "op": "add",
            "path": f"{server_path}/headers/Authorization",
            "value": f"Bearer {setup['mcp']['token']}",
        },
        {
            "op": "add",
            "path": f"/mcp_bundles/{BUNDLE_NAME}/servers",
            "value": [SERVER_NAME],
        },
        {"op": "add", "path": f"{channel_path}/enabled", "value": True},
        {
            "op": "add",
            "path": f"{channel_path}/token",
            "value": setup["channel"]["token"],
        },
        {
            "op": "add",
            "path": f"/agents/{agent}/mcp_bundles",
            "value": with_item(agent_list(agent, "mcp_bundles"), BUNDLE_NAME),
        },
        {
            "op": "add",
            "path": f"/agents/{agent}/channels",
            "value": with_item(agent_list(agent, "channels"), channel_ref),
        },
        # OpenAI-compatible, at Time Atlas, with the channel's token.
        {"op": "add", "path": f"{provider_path}/uri", "value": f"{proxy_url}/v1"},
        {
            "op": "add",
            "path": f"{provider_path}/api_key",
            "value": setup["channel"]["token"],
        },
        {"op": "add", "path": f"{provider_path}/model", "value": args.model},
        {
            "op": "add",
            "path": f"{provider_path}/timeout_secs",
            "value": PROVIDER_TIMEOUT_SECS,
        },
        # Time Atlas serves chat completions, not OpenAI's Responses API,
        # which new OpenAI providers use otherwise.
        {
            "op": "add",
            "path": f"{provider_path}/wire_api",
            "value": "chat_completions",
        },
        {
            "op": "add",
            "path": f"/agents/{agent}/model_provider",
            "value": f"{PROVIDER_TYPE}.{PROVIDER_ALIAS}",
        },
    ]
    if server != DEFAULT_SERVER:
        patch.append(
            {
                "op": "add",
                "path": f"{channel_path}/proxy_url",
                "value": proxy_url,
            }
        )

    print(
        f"Adding the Time Atlas MCP server, channel and AI provider "
        f"({args.model}) to the agent {agent}..."
    )
    zeroclaw("config", "patch", "-", stdin=json.dumps(patch))

    if args.no_restart:
        print("Done. Restart the ZeroClaw daemon to start the channel.")
        return
    print("Restarting the ZeroClaw service...")
    result = subprocess.run(
        ["zeroclaw", "service", "restart"], capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"Could not restart it: {result.stderr.strip() or 'no service'}")
        start_detached()
        print("The Time Atlas app shows when your agent has connected.")
        return
    print("Done. The Time Atlas app shows when your agent has connected.")


if __name__ == "__main__":
    main()
