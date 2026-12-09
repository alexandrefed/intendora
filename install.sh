#!/bin/sh
# Intendora installer for macOS and Linux.
#
#   curl -LsSf https://raw.githubusercontent.com/alexandrefed/intendora/main/install.sh | sh
#
# It installs uv (Astral's own installer, pinned to one version) when uv is missing, installs
# Intendora with `uv tool install`, and starts it (the few questions on a terminal, `intendora start` otherwise). It never asks for administrator rights.
#
# Options (or the variables beside them):
#   --version <x>    INTENDORA_VERSION=<x>   install exactly that release
#   INTENDORA_SOURCE=<s>   install from a git address or a local folder instead of the package
#                          index (it wins over the version)
#   --no-browser     start without opening the page in the browser
#   -h, --help       say this and stop

set -eu

INTENDORA_RELEASE="0.3.10"
INTENDORA_ARCHIVE="https://github.com/alexandrefed/intendora/archive/refs/tags"
# renovate: datasource=github-releases depName=astral-sh/uv
UV_VERSION="0.12.23"
UV_INSTALLER_URL="https://astral.sh/uv/0.12.23/install.sh"
# The SHA-256 of that exact script. The hash changes with the version: update both together.
UV_INSTALLER_SHA256="b8e6c43099ee9f9a550984d3ad56948457c689e7a99c090b35377234ac241491"

say() { printf '%s\n' "$*"; }
fail() { printf 'intendora install: %s\n' "$*" >&2; exit 1; }

manual_route() {
  say "You can still install it by hand: install uv (https://docs.astral.sh/uv/), then run: uv tool install \"intendora @ $INTENDORA_ARCHIVE/v$INTENDORA_RELEASE.tar.gz\"" >&2
}

usage() {
  sed -n '2,16p' "$0" 2>/dev/null | sed 's/^# \{0,1\}//' || true
}

fetch() {
  # fetch <url>: print the page, fail on any HTTP error
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$1"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO- "$1"
  else
    fail "neither curl nor wget is installed, so nothing can be downloaded. Install curl (for example: apt-get install curl), then run this again."
  fi
}

sha256_of() {
  # sha256_of <file>: print the file's SHA-256, or nothing when this machine has no tool for it
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

check_platform() {
  system=$(uname -s)
  machine=$(uname -m)
  case "$system" in
    Darwin)
      case "$machine" in
        arm64 | x86_64) ;;
        *) say "Intendora does not support $system on $machine." >&2; manual_route; exit 1 ;;
      esac
      ;;
    Linux)
      case "$machine" in
        x86_64 | aarch64 | arm64) ;;
        armv7l | armv6l | armhf | arm)
          # 32-bit ARM: the database Intendora is built on ships no build for it, so a hand install fails the same way; no manual route.
          say "Intendora does not run on 32-bit ARM ($machine), such as an older Raspberry Pi. Use a 64-bit system on the same machine (on a Raspberry Pi 3 or newer, the 64-bit Raspberry Pi OS), or another computer." >&2
          exit 1 ;;
        *) say "Intendora does not support $system on $machine." >&2; manual_route; exit 1 ;;
      esac
      musl=0
      if ldd --version 2>&1 | grep -qi musl; then musl=1; fi
      for f in /lib/ld-musl-*; do
        [ -e "$f" ] && musl=1
      done
      if [ "$musl" = 1 ]; then
        say "Intendora does not support $system on $machine with musl libc (Alpine and similar); it needs glibc." >&2
        manual_route
        exit 1
      fi
      ;;
    *)
      say "Intendora does not support $system on $machine." >&2
      manual_route
      exit 1
      ;;
  esac
}

main() {
  version="${INTENDORA_VERSION:-}"
  source_spec="${INTENDORA_SOURCE:-}"
  no_browser=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --version)
        [ $# -ge 2 ] || fail "--version needs a value"
        version="$2"; shift 2 ;;
      --version=*) version="${1#--version=}"; shift ;;
      --no-browser) no_browser="--no-browser"; shift ;;
      -h | --help) usage; exit 0 ;;
      *) fail "unknown option: $1" ;;
    esac
  done

  check_platform

  if [ -n "$source_spec" ]; then
    package="$source_spec"
  elif [ -n "$version" ]; then
    package="intendora @ $INTENDORA_ARCHIVE/v$version.tar.gz"
  else
    package="intendora @ $INTENDORA_ARCHIVE/v$INTENDORA_RELEASE.tar.gz"
  fi

  if command -v uv >/dev/null 2>&1; then
    uv_cmd=$(command -v uv)
  else
    say "Installing uv $UV_VERSION (the tool that runs Intendora) ..."
    tmp=$(mktemp)
    trap 'rm -f "$tmp"' EXIT
    fetch "$UV_INSTALLER_URL" > "$tmp"
    got=$(sha256_of "$tmp")
    if [ -z "$got" ]; then
      say "This machine has no tool to check the download (neither sha256sum nor shasum), so uv's installer was not run and nothing was installed." >&2
      manual_route
      exit 1
    fi
    if [ "$got" != "$UV_INSTALLER_SHA256" ]; then
      say "The uv installer that was downloaded did not match the one this script expects, so it was not run and nothing was installed." >&2
      manual_route
      exit 1
    fi
    UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 INSTALLER_NO_MODIFY_PATH=1 sh "$tmp"
    uv_cmd="$HOME/.local/bin/uv"
    [ -x "$uv_cmd" ] || fail "uv did not install where expected ($uv_cmd)."
  fi

  say "Installing Intendora ($package) ..."
  "$uv_cmd" tool install --upgrade "$package"
  "$uv_cmd" tool update-shell || say "Could not update your shell's PATH; open a new terminal or add \$HOME/.local/bin to PATH."

  say "The intendora command works in a new terminal, or in this one after you reload your shell's profile (for example: . ~/.profile)."
  say "Starting Intendora. Next time, run: intendora"
  if [ -x "$HOME/.local/bin/intendora" ]; then
    intendora_cmd="$HOME/.local/bin/intendora"
  else
    intendora_cmd=""
  fi
  # On a terminal (this script's own input is the pipe, so the terminal is named), run the guide; otherwise, or with --no-browser, start.
  if [ -z "$no_browser" ] && [ -t 1 ] && [ -r /dev/tty ]; then
    if [ -n "$intendora_cmd" ]; then
      exec "$intendora_cmd" </dev/tty
    fi
    exec "$uv_cmd" tool run intendora </dev/tty
  fi
  # shellcheck disable=SC2086
  if [ -n "$intendora_cmd" ]; then
    exec "$intendora_cmd" start $no_browser
  fi
  # shellcheck disable=SC2086
  exec "$uv_cmd" tool run intendora start $no_browser
}

main "$@"
