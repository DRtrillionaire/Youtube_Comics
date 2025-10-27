#!/usr/bin/env bash
# macOS Git + SSH setup helper for GitHub
# - Creates ~/.ssh with sane perms
# - Uses an existing private key OR generates a new ed25519 key with a passphrase
# - Adds key to macOS keychain (ssh-agent integration)
# - Writes a minimal SSH config for GitHub
# - Initializes a local git repo (if needed) and sets the origin remote
# - Prints the public key so you can add it to GitHub
#
# Usage examples:
#   ./scripts/setup_git_ssh_mac.sh \
#     --email "you@example.com" \
#     --repo "your-username/Youtube_comics" \
#     --passphrase "<your-passphrase>" \
#     [--public-key "ssh-ed25519 AAAA... comment"]
#
# Notes:
# - If you already have a private key at ~/.ssh/id_ed25519, this script will reuse it.
# - Providing only a public key is not enough; if no private key exists, a NEW key pair will be generated.
# - Do NOT commit your private key or passphrase anywhere.
set -euo pipefail

EMAIL=""
REPO=""
PUBKEY_INPUT=""
PASSPHRASE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --email)
      EMAIL="$2"; shift 2;;
    --repo)
      REPO="$2"; shift 2;;
    --public-key)
      PUBKEY_INPUT="$2"; shift 2;;
    --passphrase)
      PASSPHRASE="$2"; shift 2;;
    -h|--help)
      sed -n '1,80p' "$0"; exit 0;;
    *) echo "Unknown flag: $1"; exit 2;;
  esac
done

SSH_DIR="$HOME/.ssh"
PRIV_KEY="$SSH_DIR/id_ed25519"
PUB_KEY="$SSH_DIR/id_ed25519.pub"
CONFIG="$SSH_DIR/config"

mkdir -p "$SSH_DIR"
chmod 700 "$SSH_DIR"

# Create SSH config for GitHub if missing
if [[ ! -f "$CONFIG" ]] || ! grep -q "Host github.com" "$CONFIG" 2>/dev/null; then
  cat >> "$CONFIG" <<'EOF'
Host github.com
  HostName github.com
  User git
  AddKeysToAgent yes
  UseKeychain yes
  IdentityFile ~/.ssh/id_ed25519
EOF
  chmod 600 "$CONFIG"
  echo "[setup] Wrote ~/.ssh/config entry for github.com"
fi

# If private key exists, reuse it. Otherwise, generate a new key pair.
if [[ -f "$PRIV_KEY" ]]; then
  echo "[setup] Found existing private key: $PRIV_KEY"
  if [[ ! -f "$PUB_KEY" ]]; then
    ssh-keygen -y -f "$PRIV_KEY" > "$PUB_KEY"
    chmod 600 "$PUB_KEY"
    echo "[setup] Reconstructed public key: $PUB_KEY"
  fi
else
  # No private key available — we must generate a new one.
  if [[ -z "$EMAIL" ]]; then
    echo "[error] --email is required to generate a new key (used as key comment)." >&2
    exit 3
  fi
  if [[ -z "$PASSPHRASE" ]]; then
    # Prompt without echo
    read -s -p "Enter passphrase to protect new SSH key: " PASSPHRASE
    echo
  fi
  echo "[setup] Generating new ed25519 key for $EMAIL"
  ssh-keygen -t ed25519 -C "$EMAIL" -f "$PRIV_KEY" -N "$PASSPHRASE"
  chmod 600 "$PRIV_KEY" "$PUB_KEY"
  # If user provided a public key string, warn that it cannot be used to derive the private key
  if [[ -n "$PUBKEY_INPUT" ]]; then
    echo "[note] Ignoring provided --public-key: a public key cannot recreate a private key. Generated a new pair instead." >&2
  fi
fi

# Add key to macOS keychain
if ssh-add --apple-use-keychain "$PRIV_KEY" 2>/dev/null; then
  echo "[setup] Added key to ssh-agent and stored passphrase in macOS keychain"
else
  echo "[warn] ssh-add failed (maybe old macOS). Trying fallback ssh-add -K"
  ssh-add -K "$PRIV_KEY" || true
fi

# Show public key for GitHub
echo "\n==== Public key: add this to GitHub (Settings → SSH and GPG keys) ===="
cat "$PUB_KEY"
echo "==================================================================\n"

# Test SSH connectivity (will succeed only after key is added on GitHub)
set +e
ssh -o StrictHostKeyChecking=accept-new -T git@github.com
SSH_RC=$?
set -e
if [[ $SSH_RC -ne 1 && $SSH_RC -ne 255 ]]; then
  echo "[setup] SSH test returned code $SSH_RC (expected 1 before access is granted)."
fi

# Initialize git repo if needed
if [[ ! -d .git ]]; then
  echo "[setup] Initializing git repo"
  git init
  git add .
  git commit -m "Initial commit"
fi

git branch -M main || true

if [[ -n "$REPO" ]]; then
  ORIGIN="git@github.com:${REPO}.git"
  if git remote get-url origin >/dev/null 2>&1; then
    git remote set-url origin "$ORIGIN"
  else
    git remote add origin "$ORIGIN"
  fi
  echo "[next] Once GitHub accepts your SSH key, push with: git push -u origin main"
else
  echo "[next] Set your remote when ready: git remote add origin git@github.com:<user>/<repo>.git && git push -u origin main"
fi
