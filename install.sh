#!/usr/bin/env bash
# claude-skool installer.
# Usage: curl -fsSL https://raw.githubusercontent.com/EveryThingAI-Hub/claude-skool/main/install.sh | bash

set -e

REPO="${CLAUDE_SKOOL_REPO:-https://github.com/EveryThingAI-Hub/claude-skool.git}"
REF="${CLAUDE_SKOOL_REF:-main}"
INSTALL_DIR="${CLAUDE_SKOOL_INSTALL_DIR:-$HOME/.claude-skool}"
SKILL_DIR="$HOME/.claude/skills/claude-skool"
BIN_DIR="$HOME/.local/bin"

red()   { printf "\033[31m%s\033[0m\n" "$*"; }
green() { printf "\033[32m%s\033[0m\n" "$*"; }
blue()  { printf "\033[34m%s\033[0m\n" "$*"; }

blue "==> claude-skool installer"

# 1. python3
if ! command -v python3 >/dev/null 2>&1; then
  red "ERROR: python3 not found. Install Python 3.9+ then re-run."
  exit 1
fi
PY_VER=$(python3 -c "import sys;print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "  python3 $PY_VER ok"

# 2. git
if ! command -v git >/dev/null 2>&1; then
  red "ERROR: git not found. Install git then re-run."
  exit 1
fi
echo "  git ok"

# 3. fetch repo
if [ -d "$INSTALL_DIR/.git" ]; then
  echo "  updating existing install at $INSTALL_DIR"
  git -C "$INSTALL_DIR" fetch -q origin "$REF"
  git -C "$INSTALL_DIR" reset -q --hard "origin/$REF"
else
  echo "  cloning $REPO -> $INSTALL_DIR"
  rm -rf "$INSTALL_DIR"
  git clone -q --depth 1 --branch "$REF" "$REPO" "$INSTALL_DIR"
fi

# 4. link skill into Claude Code
mkdir -p "$HOME/.claude/skills"
if [ -L "$SKILL_DIR" ] || [ -d "$SKILL_DIR" ]; then
  rm -rf "$SKILL_DIR"
fi
ln -s "$INSTALL_DIR/skill" "$SKILL_DIR"
echo "  skill symlinked: $SKILL_DIR"

# 5. install the skool command
mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/skool" <<EOF
#!/usr/bin/env bash
exec python3 "$INSTALL_DIR/skill/skool.py" "\$@"
EOF
chmod +x "$BIN_DIR/skool"
echo "  command installed: $BIN_DIR/skool"

# 6. PATH advice
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    SHELL_RC="$HOME/.zshrc"
    [ -n "${BASH_VERSION:-}" ] && SHELL_RC="$HOME/.bashrc"
    echo
    blue "==> Add this to your $SHELL_RC and reopen your terminal:"
    echo "    export PATH=\"$BIN_DIR:\$PATH\""
    ;;
esac

green "==> Done. Verify:"
echo "    skool --help"
echo
echo "  Then set your auth token (one-time):"
echo "    https://github.com/EveryThingAI-Hub/claude-skool#one-time-auth"
