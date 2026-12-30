# Time Atlas skills

Skills for AI assistants to use the [Time Atlas](https://timeatlas.app)
MCP server: ask about your life as Time Atlas recorded it — places, trips,
activity, sleep, notes, photos, books, weather — and add notes to your
journal.

Time Atlas is an iPhone app:
[download it on the App Store](https://apps.apple.com/us/app/time-atlas-life-tracker/id6738783076).
Version 1.6.2 or newer is required.
Your data stays on your phone; the MCP server relays each question to the
app.

## What is here

```
skills/time-atlas/        The skill: SKILL.md and a reference of the tools
.mcp.json                 The MCP server, https://ai.timeatlas.app/mcp
.claude-plugin/           Claude Code plugin and marketplace manifests
setup.py                  Sets up OpenClaw with Time Atlas
resume.py                 Restarts OpenClaw when its boat.dev sandbox resumes
setup_zeroclaw.py         Sets up ZeroClaw with Time Atlas
resume_zeroclaw.py        Starts ZeroClaw when its boat.dev sandbox resumes
stop_zeroclaw.py          Stops ZeroClaw cleanly before its sandbox stops
run_task.py               Runs a task on the user's data with Codex, unattended
setup_task_computer.sh    Sets up a boat.dev computer for run_task.py
tasks/                    The instructions, background (AGENT.md) and logo run_task.py gives the agent
```

## Install

### Claude Code

```
/plugin marketplace add timeatlaslabs/time-atlas-skills
/plugin install time-atlas@time-atlas
```

This adds the skill and the MCP server. Run `/mcp` and sign in to
Time Atlas.

### OpenClaw

In the Time Atlas app, open Chat › Make Pat an Agent for a code, and run
this where OpenClaw runs:

```
git clone https://github.com/timeatlaslabs/time-atlas-skills.git
python3 time-atlas-skills/setup.py CODE --install
```

This installs the skill, adds the Time Atlas MCP server, and installs the
Time Atlas channel, which lets your agent answer your Time Atlas chat. No
signing in with a browser is needed. Without `--install`, the skill is not
copied, for an OpenClaw that has it already. The Time Atlas chat is made an owner
of your OpenClaw (`commands.ownerAllowFrom`), so that the agent can set up
automations and the like when you ask it there.

To add only the skill and the MCP server, signing in with a browser
instead, copy `skills/time-atlas` to `~/.openclaw/skills/` (or to your
workspace's `skills/`), add the server and sign in:

```
openclaw mcp set time-atlas '{"url":"https://ai.timeatlas.app/mcp","transport":"streamable-http","auth":"oauth"}'
openclaw mcp login time-atlas
```

### ZeroClaw

ZeroClaw built from [timeatlaslabs/zeroclaw](https://github.com/timeatlaslabs/zeroclaw)
has the Time Atlas channel. Get a code in the Time Atlas app (Connect AI
Assistant › OpenClaw), and run this where ZeroClaw runs:

```
git clone https://github.com/timeatlaslabs/time-atlas-skills.git
python3 time-atlas-skills/setup_zeroclaw.py CODE
```

This adds the Time Atlas MCP server, the Time Atlas channel and the Time
Atlas AI provider, gives them to your agent (name it with `--agent` if you
have several), and restarts the ZeroClaw service. No signing in with a
browser is needed. The AI provider is OpenAI through Time Atlas, so your
agent needs no OpenAI key; choose the model with `--model` (default
`gpt-6.2-sol`). It replaces the model provider the agent had.

### Claude (claude.ai, Desktop, mobile)

Add Time Atlas from Settings › Connectors. The skill is optional there;
to add it, upload `skills/time-atlas` as a zip in Settings › Capabilities.

### ChatGPT

ChatGPT connects to MCP servers as custom connectors, in Developer Mode
(a beta on the web, on some plans only):

1. In Settings › Apps & Connectors › Advanced, turn on Developer Mode.
2. In Apps & Connectors, choose Create and enter:
   - Name: Time Atlas
   - MCP Server URL: `https://ai.timeatlas.app/mcp`
   - Authentication: OAuth
3. Sign in with the code from the app (see below).
4. In a chat, choose Time Atlas from the tools (+) menu.

The menus have moved between ChatGPT versions; if they differ, see
OpenAI's help on connectors in Developer Mode. Where your ChatGPT cannot
load skills, you can give it the guidance in the skill by pasting the
"Using the tools" section of [SKILL.md](skills/time-atlas/SKILL.md) into a
project's instructions or your custom instructions.

### Other agents

Copy `skills/time-atlas` to wherever your agent loads
[Agent Skills](https://agentskills.io) from, and add
`https://ai.timeatlas.app/mcp` as a remote MCP server with OAuth.

## Signing in

Signing in opens a Time Atlas page that asks for a code. Get it in the
app: **Chat › menu (⋯) › Connect to Claude**. You can see and disconnect
the assistants you have connected on the same screen.

## Privacy

See the [Time Atlas privacy notice](https://www.timeatlaslabs.com/legal/privacynotice.html).

## License

MIT
