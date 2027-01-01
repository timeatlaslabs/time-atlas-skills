#!/usr/bin/env python3
"""Runs a task the user has commissioned, such as an analysis of their Time
Atlas data, with Codex as the agent, unattended:

    python3 run_task.py --task-name "My month" --out ~/task-runs/first \\
        --code CODE

The task is one saved in the Time Atlas app, by its name, or with --task a
file with its prompt. The result of a saved task is sent to the user's chat in
the app, with report.pdf, if the agent made one, as an attachment. The PDF is
encrypted for that, which needs the Python package cryptography. The agent's
notes for the next runs of a saved task are kept with the task in the app, and
given to it in those runs.

The code, from Make task runner code in the app's settings for employees, is
traded with Time Atlas for a token for the MCP server, which the agent reads
the user's data with, and one for the AI provider, OpenAI through Time Atlas.
With --credentials, the tokens are kept in that file, for later runs to need
no code while they work: only for development, as the commands the agent runs
can read files.

The agent can search the web with Exa if the machine's Codex has it, as the MCP
server exa in ~/.codex/config.toml, with the API key in its http_headers:

    [mcp_servers.exa]
    url = "https://mcp.exa.ai/mcp"
    http_headers = { "x-api-key" = "KEY" }

The output directory gets the agent's files in work/, a trace of what it did
in events.jsonl, and how it went in result.json. The trace has the user's
data in it.
"""

import argparse
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from setup import DEFAULT_SERVER, SERVER_NAME, fail, fetch_setup

MODEL = "gpt-6.2-sol"
PROVIDER = "timeatlas"
INSTRUCTIONS = Path(__file__).resolve().parent / "tasks" / "instructions.md"
# For the top of the PDF. The agent gets a copy in its directory.
LOGO = INSTRUCTIONS.with_name("logo.svg")
# Definitions of health metrics and the like, for the agent not to search the web
# for them. It gets a copy, and tasks/instructions.md tells it to read it.
BACKGROUND = INSTRUCTIONS.with_name("AGENT.md")
# Appended to the prompt of a task saved in the app.
PDF_REQUEST = (
    "Create a PDF of the results, unless the prompt specifically asks for "
    "something different. When creating PDF, include only very short summary "
    "in the summary.md."
)
DEFAULT_TIMEOUT = 15 * 60
# How long Codex may take to stop when interrupted.
STOP_TIMEOUT = 10
# As long as Time Atlas waits for the app to answer a call, and then some.
TOOL_TIMEOUT = 345
# Seconds before each new try to reach the app.
WAKE_WAITS = [10, 30, 60]
MCP_TOKEN_ENV = "TIME_ATLAS_MCP_TOKEN"
LLM_TOKEN_ENV = "TIME_ATLAS_LLM_TOKEN"
EXA_URL = "https://mcp.exa.ai/mcp"
EXA_KEY_HEADER = "x-api-key"
EXA_KEY_ENV = "EXA_API_KEY"
# Left out are Exa's own agents, which cost more.
EXA_TOOLS = ["web_search_exa", "web_fetch_exa"]
# Tools that only read.
TOOLS = [
    "answer_media_question",
    "ask_about_user",
    "get_bars",
    "get_calendar_events",
    "get_hotels",
    "get_places_by_category",
    "get_restaurants",
    "get_trips",
    "get_user_home",
    "get_user_location",
    "get_user_timezone",
    "personal-weather",
    "search_question",
    "structured_data_question",
    "timeline_question",
]
# Told to the user of a run that failed. Why is in result.json.
FAILED_TEXT = "This task could not be completed this time."
# Told to the user when the PDF could not be sent. Why is in result.json.
REPORT_LOST_TEXT = "The PDF of the results could not be sent this time."
REPORT = "report.pdf"
# The file format the app decrypts: this, the salt, the PBKDF2 iterations, the
# nonce, and the AES-256-GCM ciphertext.
ENCRYPTION_MAGIC = b"TAE2"
ENCRYPTION_ITERATIONS = 600_000
# Seconds that sending the file may take, and then the answer.
UPLOAD_TIMEOUT = 120
STATUSES = ["succeeded", "partial", "failed"]
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": STATUSES},
        "reason": {"type": "string"},
        "internal_notes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["status", "reason", "internal_notes"],
    "additionalProperties": False,
}


class AppUnreachableError(RuntimeError):
    """The app is not connected, and did not wake up."""


def get_credentials(server, code, path):
    """The tokens and where they are for: traded for the code, or kept in
    the file from before."""
    if code:
        code = "".join(code.split()).replace("-", "").upper()
        credentials = fetch_setup(server, code, None)
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as file:
                json.dump(credentials, file)
        return credentials
    if not path or not path.exists():
        fail("give a code with --code, or --credentials kept from before")
    return json.loads(path.read_text())


def call_tool(credentials, name, arguments):
    """The text a tool of the MCP server answers with. Raises RuntimeError
    if the call fails. Tries again while the app does not wake up: then the
    call has not got to it. Others may have, so they are not repeated."""
    for wait in WAKE_WAITS:
        try:
            return call_tool_once(credentials, name, arguments)
        except AppUnreachableError:
            time.sleep(wait)
    return call_tool_once(credentials, name, arguments)


def call_tool_once(credentials, name, arguments):
    request = urllib.request.Request(
        credentials["mcp"]["url"],
        data=json.dumps({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }).encode(),
        headers={
            "Authorization": f"Bearer {credentials['mcp']['token']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TOOL_TIMEOUT) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as err:
        if err.code == 401:
            raise RuntimeError(
                "access may have expired or been revoked, make a new code"
            ) from err
        raise RuntimeError(f"Time Atlas answered {err}") from err
    except ValueError as err:
        raise RuntimeError(f"Time Atlas's answer is not JSON: {err}") from err
    except (OSError, http.client.HTTPException) as err:
        raise RuntimeError(f"could not reach Time Atlas: {err!r}") from err
    if "error" in answer:
        message = answer["error"]["message"]
        # The proxy's words are all that tells this error from others.
        if "app could not be reached" in message:
            raise AppUnreachableError(message)
        raise RuntimeError(message)
    return answer["result"]["content"][0]["text"]


def fetch_task(credentials, name):
    """The prompt of the task the user has saved in the app by the name, and
    the agent's notes from its earlier runs. Raises RuntimeError if there is no
    such task."""
    text = call_tool(credentials, "get_ai_task", {"name": name})
    try:
        task = json.loads(text)
    except ValueError:
        # What went wrong before the tool got to answer, in words.
        raise RuntimeError(f"could not get the task: {text}") from None
    if "error" in task:
        names = ", ".join(task.get("names", [])) or "none"
        raise RuntimeError(f"{task['error']}. Saved tasks: {names}")
    # Left out if there are none, and by an app without support for them.
    return task["prompt"], task.get("internal_notes", [])


def notes_section(notes):
    """The part of the prompt with the notes, empty if there are none."""
    if not notes:
        return ""
    # Each on one line, for a note not to look like a part of the prompt.
    lines = "\n".join(
        f"- {note['date']}: {' '.join(note['text'].split())}" for note in notes
    )
    return f"\n\n# Your notes from earlier runs\n\n{lines}"


def encrypt(data, password):
    """The data in the encrypted format of ENCRYPTION_MAGIC. The app needs only
    the password to decrypt it."""
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt, ENCRYPTION_ITERATIONS, 32
    )
    return (
        ENCRYPTION_MAGIC
        + salt
        + ENCRYPTION_ITERATIONS.to_bytes(4, "big")
        + nonce
        + AESGCM(key).encrypt(nonce, data, None)
    )


def upload(credentials, data):
    """Leaves the encrypted file with Time Atlas for the app to download, and
    gives its ID. Raises RuntimeError if it was not taken."""
    request = urllib.request.Request(
        credentials["channel"]["proxyUrl"].rstrip("/")
        + "/agent/submit_task_result",
        data=data,
        headers={
            "Authorization": f"Bearer {credentials['channel']['token']}",
            "Content-Type": "application/octet-stream",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=UPLOAD_TIMEOUT) as response:
            return json.load(response)["id"]
    except (OSError, http.client.HTTPException, ValueError, KeyError) as err:
        raise RuntimeError(f"could not upload the PDF: {err!r}") from err


def attach_report(credentials, report, task_name):
    """Uploads the PDF, encrypted with a new key. Gives the attachment that
    submit_ai_task_result takes. Raises RuntimeError if it cannot."""
    data = report.read_bytes()
    key = secrets.token_urlsafe(32)
    # The user sees this name, and saves the file with it. The app takes no
    # path, no control characters and at most 255 bytes.
    name = re.sub(r"[/\\\x00-\x1f\x7f-\x9f]", " ", task_name)[:60].strip()
    return {
        "id": upload(credentials, encrypt(data, key)),
        "filename": f"{name}.pdf",
        "size": len(data),
        "encryption_key": key,
    }


def submit_result(credentials, name, text, attachment, notes):
    """Adds the result to the user's chat in the app, with the attachment if
    there is one, and the notes to the task. Gives why the notes were not
    saved, None if they were. Raises RuntimeError if the app did not take the
    result."""
    arguments = {"name": name, "text": text}
    if notes:
        arguments["internal_notes"] = notes
    if attachment:
        arguments["attachment"] = attachment
    answer = call_tool(credentials, "submit_ai_task_result", arguments)
    try:
        parsed = json.loads(answer)
        submitted = parsed["submitted"]
    except (ValueError, KeyError, TypeError):
        submitted = False
    if submitted is not True:
        # What went wrong, in words.
        raise RuntimeError(f"could not submit the result: {answer}")
    return parsed.get("internal_notes_error")


def get_exa_key():
    """The Exa API key in the Codex config of the machine's user, None if
    there is none."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        config = tomllib.loads((home / "config.toml").read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as err:
        fail(f"cannot read the Codex config: {err}")
    exa = config.get("mcp_servers", {}).get("exa", {})
    if not exa.get("enabled", True):
        return None
    return exa.get("http_headers", {}).get(EXA_KEY_HEADER)


def codex_command(credentials, work, schema, reply, exa_key):
    config = {
        "approval_policy": "never",
        "model_reasoning_effort": "medium",
        # Codex searches the web at the provider's /v1/alpha/search, which
        # Time Atlas does not have. Exa is used instead, if there is a key.
        "web_search": "disabled",
        "sandbox_workspace_write.network_access": False,
        # The commands the agent runs get no tokens.
        "shell_environment_policy.inherit": "core",
        "model_provider": PROVIDER,
        f"model_providers.{PROVIDER}.name": "Time Atlas",
        f"model_providers.{PROVIDER}.base_url": (
            credentials["channel"]["proxyUrl"].rstrip("/") + "/v1"
        ),
        f"model_providers.{PROVIDER}.env_key": LLM_TOKEN_ENV,
        f"model_providers.{PROVIDER}.wire_api": "responses",
        f"mcp_servers.{SERVER_NAME}.url": credentials["mcp"]["url"],
        f"mcp_servers.{SERVER_NAME}.bearer_token_env_var": MCP_TOKEN_ENV,
        f"mcp_servers.{SERVER_NAME}.required": True,
        f"mcp_servers.{SERVER_NAME}.tool_timeout_sec": TOOL_TIMEOUT,
        f"mcp_servers.{SERVER_NAME}.enabled_tools": TOOLS,
    }
    if exa_key:
        # Not required: most tasks can do without the web if Exa is down.
        config |= {
            "mcp_servers.exa.url": EXA_URL,
            f"mcp_servers.exa.env_http_headers.{EXA_KEY_HEADER}": EXA_KEY_ENV,
            "mcp_servers.exa.enabled_tools": EXA_TOOLS,
        }
    command = [
        "codex", "exec", "--json", "--ephemeral", "--strict-config",
        "--skip-git-repo-check", "--no-subagents", "--model", MODEL,
        "--sandbox", "workspace-write", "--cd", str(work),
        "--output-schema", str(schema), "--output-last-message", str(reply),
    ]
    for key, value in config.items():
        # These JSON values are TOML as well.
        command += ["--config", f"{key}={json.dumps(value)}"]
    return command + ["-"]


def stop_codex(process):
    """Interrupts Codex, for it to stop the commands it runs, which are in
    sessions of their own, and kills it if it does not end."""
    process.send_signal(signal.SIGINT)
    try:
        process.wait(STOP_TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def run_codex(credentials, prompt, out, work, timeout, exa_key):
    """Runs the agent. Gives its reply, or raises RuntimeError with why
    there is none."""
    # A home of its own, for no sign-in, settings, skills or shell profile of
    # the machine's user to be used.
    with tempfile.TemporaryDirectory(prefix="run-task-") as home:
        schema = Path(home) / "reply-schema.json"
        schema.write_text(json.dumps(REPLY_SCHEMA))
        reply = Path(home) / "reply.json"
        env = {
            **os.environ,
            "HOME": home,
            "CODEX_HOME": home,
            MCP_TOKEN_ENV: credentials["mcp"]["token"],
            LLM_TOKEN_ENV: credentials["channel"]["token"],
        }
        if exa_key:
            env[EXA_KEY_ENV] = exa_key
        with (
            open(out / "events.jsonl", "w") as events,
            open(out / "codex.log", "w") as log,
        ):
            process = subprocess.Popen(
                codex_command(credentials, work, schema, reply, exa_key),
                stdin=subprocess.PIPE,
                stdout=events,
                stderr=log,
                env=env,
                text=True,
                start_new_session=True,
            )
            try:
                process.communicate(prompt, timeout=timeout)
            except subprocess.TimeoutExpired:
                stop_codex(process)
                raise RuntimeError(f"not done in {timeout} s") from None
            except BaseException:
                # Interrupted: Codex would go on without this script.
                stop_codex(process)
                raise
        if process.returncode != 0:
            raise RuntimeError(
                f"codex exited with {process.returncode}, see codex.log"
            )
        try:
            return json.loads(reply.read_text())
        except (OSError, ValueError) as err:
            raise RuntimeError(f"no valid reply from the agent: {err}") from err


def check_output(work):
    """Gives the files to send to the user. Raises RuntimeError for ones
    that cannot be sent."""
    summary = work / "summary.md"
    report = work / REPORT
    for file in (summary, report):
        # It could lead to any file of the machine.
        if file.is_symlink():
            raise RuntimeError(f"{file.name} is a link")
    try:
        if not summary.read_text(encoding="utf-8").strip():
            raise RuntimeError("summary.md is empty")
        files = [summary.name]
        if report.exists():
            data = report.read_bytes()
            if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
                raise RuntimeError(f"{REPORT} is not a whole PDF")
            files.append(report.name)
    except (OSError, UnicodeDecodeError) as err:
        raise RuntimeError(f"cannot read the output: {err}") from err
    return files


def token_usage(events):
    """The tokens used by a run that got to its end, None if Codex did not
    say."""
    with open(events) as file:
        lines = file.readlines()
    for line in reversed(lines):
        event = json.loads(line)
        if event["type"] == "turn.completed":
            return event["usage"]
    return None


def main():
    parser = argparse.ArgumentParser(
        description="Run a task on the user's Time Atlas data."
    )
    task_source = parser.add_mutually_exclusive_group(required=True)
    task_source.add_argument(
        "--task-name", help="name of a task saved in the Time Atlas app"
    )
    task_source.add_argument(
        "--task", type=Path, help="file with the task's prompt"
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="new directory for the output"
    )
    parser.add_argument(
        "--code",
        help="the code from Make task runner code in the Time Atlas app",
    )
    parser.add_argument(
        "--credentials",
        type=Path,
        help="file to keep the tokens in, for development",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"seconds the agent may take (default {DEFAULT_TIMEOUT})",
    )
    parser.add_argument(
        "--server", default=DEFAULT_SERVER, help=argparse.SUPPRESS
    )
    args = parser.parse_args()

    task = None
    if args.task:
        task = args.task.read_text().strip()
        if not task:
            fail("the task is empty")
    out = args.out.expanduser().resolve()
    if out.exists():
        fail(f"{out} exists already")
    if not shutil.which("codex"):
        fail("codex is not installed, or not on PATH")
    exa_key = get_exa_key()
    # For a stop of this script to stop Codex too.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))
    credentials = get_credentials(
        args.server.rstrip("/"), args.code, args.credentials
    )
    work = out / "work"
    out.mkdir(mode=0o700, parents=True)
    work.mkdir()
    for file in (LOGO, BACKGROUND):
        shutil.copyfile(file, work / file.name)

    started = time.monotonic()
    result = {"files": []}
    notes = []
    try:
        if task is None:
            saved_prompt, earlier_notes = fetch_task(
                credentials, args.task_name
            )
            task = (
                f"{saved_prompt}\n\n{PDF_REQUEST}"
                f"{notes_section(earlier_notes)}"
            )
        now = time.strftime("%A %Y-%m-%d %H:%M %Z")
        prompt = f"{INSTRUCTIONS.read_text()}{task}\n\nNow: {now}\n"
        result |= run_codex(
            credentials, prompt, out, work, args.timeout, exa_key
        )
        # Not for result.json, which is printed: they are about the user.
        notes = result.pop("internal_notes")
        result["usage"] = token_usage(out / "events.jsonl")
        if result["status"] != "failed":
            result["files"] = check_output(work)
    except RuntimeError as err:
        result |= {"status": "failed", "reason": str(err)}
    # Not of a task that could not be fetched: there is nothing to tell of.
    if args.task_name and task:
        text = FAILED_TEXT
        attachment = None
        if result["status"] == "failed":
            # The notes tell of a result that the user does not get.
            notes = []
        else:
            text = (work / "summary.md").read_text(encoding="utf-8")
            if REPORT in result["files"]:
                try:
                    attachment = attach_report(
                        credentials, work / REPORT, args.task_name
                    )
                except RuntimeError as err:
                    # The user still gets the summary, but not all that the
                    # notes tell of.
                    notes = []
                    text = f"{REPORT_LOST_TEXT}\n\n{text}"
                    result |= {
                        "status": "partial",
                        "reason": f"{err}. The agent said: {result['reason']}",
                    }
        try:
            notes_error = submit_result(
                credentials, args.task_name, text, attachment, notes
            )
            result["submitted"] = True
            if notes_error:
                result["internal_notes_error"] = notes_error
        except RuntimeError as err:
            # The reason of a failed run is kept, as it came first.
            if result["status"] != "failed":
                result |= {"status": "failed", "reason": str(err)}
            result["submitted"] = False
    result["seconds"] = round(time.monotonic() - started)
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    sys.exit(result["status"] == "failed")


if __name__ == "__main__":
    main()
