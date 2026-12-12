#!/bin/bash
# Publish one release of Intendora to the public repository.
#
#   scripts/release-public.sh <version> [--dry-run]
#
# Run from inside the source repository. It reads only the commit tagged v<version> (which must be on main),
# never the working tree. What leaves is decided by `export-ignore` in .gitattributes. The exported tree is
# scanned for secrets (gitleaks), personal data and private build names; any hit refuses the release, naming the file and the
# rule, never the text found. The public repository (INTENDORA_PUBLIC_REMOTE) then gets ONE new commit,
# "Intendora <version>", on top of its main, by a plain (never forced) push. --dry-run does all but the push.

set -eu

say() { printf '%s\n' "$*"; }
fail() { printf 'release-public: %s\n' "$*" >&2; exit 1; }

version=""
dry=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) dry=1 ;;
    -h | --help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) fail "unknown option: $arg" ;;
    *) [ -z "$version" ] || fail "one version only"; version="$arg" ;;
  esac
done
[ -n "$version" ] || fail "usage: scripts/release-public.sh <version> [--dry-run]"

remote="${INTENDORA_PUBLIC_REMOTE:-}"
[ -n "$remote" ] || fail "INTENDORA_PUBLIC_REMOTE is not set; set it to the public repository (a path or a URL)."

tag="v$version"
git rev-parse -q --verify "refs/tags/$tag^{commit}" >/dev/null || fail "the tag $tag does not exist in this repository."
git rev-parse -q --verify "refs/heads/main^{commit}" >/dev/null || fail "this repository has no main branch."
git merge-base --is-ancestor "$tag" main || fail "the tag $tag is not on main; a release is cut from main only."
# The installers carry the release they install; a stale constant would send people to the wrong archive.
for installer in install.sh install.ps1; do
  if git cat-file -e "$tag:$installer" 2>/dev/null; then
    case "$installer" in
      install.sh) pattern='^INTENDORA_RELEASE="\([^"]*\)"' ;;
      *) pattern='^\$IntendoraRelease = "\([^"]*\)"' ;;
    esac
    held=$(git show "$tag:$installer" | sed -n "s/$pattern.*/\1/p" | head -n 1)
    [ "$held" = "$version" ] || fail "$installer says release \"${held:-none}\", not $version; fix it and cut the tag again."
  fi
done
command -v gitleaks >/dev/null 2>&1 || fail "gitleaks is not installed; it is needed to scan the export."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export_dir="$work/export"
mkdir "$export_dir"

# 1. The export: the tagged commit only; .gitattributes export-ignore decides what stays home.
git archive --format=tar "$tag" | tar -x -C "$export_dir"

# 2. The scan of the exported tree. The patterns are built from pieces so this script can ship itself.
problems=0
refuse() { printf 'release-public: refused: %s  [%s]\n' "$1" "$2" >&2; problems=1; }

report="$work/gitleaks.json"
set +e
gitleaks dir "$export_dir" --no-banner --redact --ignore-gitleaks-allow --report-format json --report-path "$report" >/dev/null 2>&1
leaks=$?
set -e
if [ "$leaks" -ne 0 ]; then
  if [ -s "$report" ] && grep -q '"File"' "$report"; then
    grep -o '"File": *"[^"]*"' "$report" | sed 's/^"File": *"//; s/"$//' | sort -u | while IFS= read -r f; do
      printf 'release-public: refused: %s  [secret found by gitleaks]\n' "${f#"$export_dir"/}" >&2
    done
    problems=1
  else
    fail "gitleaks failed to scan the export (exit $leaks)."
  fi
fi

scan() { # scan <label> <extended regex> [i]: name every exported file that matches (i: ignoring case), never the match
  flag=""; [ "${3:-}" = i ] && flag="-i"
  grep -rIlE $flag -e "$2" "$export_dir" 2>/dev/null | sort | while IFS= read -r f; do
    printf 'release-public: refused: %s  [%s]\n' "${f#"$export_dir"/}" "$1" >&2
  done || true
  if grep -rIqE $flag -e "$2" "$export_dir" 2>/dev/null; then problems=1; fi
}

inventedaddr="100.64.0.9"
find "$export_dir" -type f | sort | while IFS= read -r f; do
  if LC_ALL=C grep -IoE '(^|[^0-9.])100\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}' "$f" 2>/dev/null \
      | sed -E 's/^[^0-9]//' | grep -vxF "$inventedaddr" >/dev/null 2>&1; then
    printf 'release-public: refused: %s  [private-address]\n' "${f#"$export_dir"/}" >&2
    : > "$work/hit"
  fi
done
[ ! -e "$work/hit" ] || problems=1

scan home-path '/(home/alex|Users/alex)'
scan goal-text "Mu""tora serving 1 million users"
scan task-id 'task [0-9a-f]{8}' i
scan secrets-tool "infisical""-run"
# The private build setup stays home: the agent that plans the build, and the paths into the private planning repository.
scan internal-agent-name "ji""mmy" i
scan private-planning-path '\.plan''ning/'
scan private-spec-path '_bm''ad'
scan private-user-data "user""-one"
scan private-prompt-file "NEXT""-PROMPT"
scan private-review-path "docs/revi""ews/"

[ "$problems" -eq 0 ] || fail "nothing was pushed; fix the files named above (or mark their folder export-ignore) and cut the tag again."
say "Scan clean: no secret and no personal data in the export of $tag."

# 3. One commit on top of the public main, the whole tree replaced by the export.
pub="$work/public"
mkdir "$pub"
git -C "$pub" init -q -b main
git -C "$pub" remote add origin "$remote"
if git -C "$pub" ls-remote --exit-code --heads origin main >/dev/null 2>&1; then
  git -C "$pub" fetch -q origin main
  git -C "$pub" checkout -q -b main FETCH_HEAD
  find "$pub" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
fi
cp -R "$export_dir"/. "$pub"/
git -C "$pub" add -A
if git -C "$pub" rev-parse -q --verify HEAD >/dev/null && git -C "$pub" diff --cached --quiet; then
  fail "the export of $tag is identical to the public main; there is nothing to release."
fi
# The public commit carries the account's no-reply address, never a personal one.
git -C "$pub" -c commit.gpgsign=false -c user.name="${INTENDORA_PUBLIC_AUTHOR_NAME:-alexandrefed}" -c user.email="${INTENDORA_PUBLIC_AUTHOR_EMAIL:-15311826+alexandrefed@users.noreply.github.com}" commit -q -m "Intendora $version"

say "Commit to push:"
git -C "$pub" log -1 --format='%h %s' main
git -C "$pub" show --stat --format= HEAD | tail -n 1

if [ "$dry" -eq 1 ]; then
  say "Dry run: nothing was pushed."
  exit 0
fi

# 4. A plain push: it only ever moves main forward.
git -C "$pub" push -q origin main
git -C "$pub" tag "$tag" HEAD
git -C "$pub" push -q origin "refs/tags/$tag"
say "Released Intendora $version."
