#!/usr/bin/env bash
# Sets up a fresh boat.dev computer (Ubuntu 24.04, with Codex) for
# run_task.py, for copies of it to run tasks on. It needs no code, and puts
# no user's data on the computer. Create the computer with --no-env, for the
# agent not to be able to read the sign-ins of the boat.dev account:
#
#     bash setup_task_computer.sh
set -euo pipefail

sudo apt-get update
# Codex isolates the agent's commands with bubblewrap, which Ubuntu lets do so
# only with this AppArmor profile.
sudo apt-get install -y bubblewrap apparmor-profiles
sudo install -m 0644 \
    /usr/share/apparmor/extra-profiles/bwrap-userns-restrict /etc/apparmor.d/
sudo apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict

# For run_task.py to encrypt the report it sends to the user.
sudo apt-get install -y python3-cryptography

# For analyses and reports, as the agent cannot download anything: data, charts,
# PDF to image, what WeasyPrint needs, and fonts, with ones for names in any
# language.
sudo apt-get install -y python3-pandas python3-scipy python3-matplotlib \
    python3-pip poppler-utils \
    libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
    fonts-inter fonts-space-grotesk fonts-ibm-plex fonts-ebgaramond \
    fonts-bebas-neue fonts-noto-core fonts-noto-cjk fonts-noto-color-emoji
# HTML to PDF. Ubuntu's own version has no CSS grid.
sudo pip install --break-system-packages weasyprint==70.0

fail() {
    echo "$1" >&2
    exit 1
}

# Runs a command as Codex runs the agent's.
isolated() {
    codex sandbox -c 'sandbox_mode="workspace-write"' -- "$@"
}

check=$(mktemp -d -p "$HOME")
trap 'rm -rf "$check"' EXIT
cd "$check"
echo '<h1>Test</h1>' > test.html
isolated weasyprint test.html test.pdf || fail "cannot make a PDF"
isolated python3 -c 'import pandas, scipy, matplotlib.pyplot' ||
    fail "cannot use the Python packages"
echo "Checking the isolation: two errors should follow"
if isolated touch "$HOME/.isolation-check"; then
    fail "the agent's commands can write outside their directory"
fi
if isolated curl -sS -m 10 https://example.com; then
    fail "the agent's commands have network access"
fi
echo "Ready"
