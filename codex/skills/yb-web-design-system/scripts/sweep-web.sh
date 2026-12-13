#!/bin/sh
# Static sweep for design review. Every hit is a candidate to confirm, not a finding.
# Usage: sh sweep-web.sh <path>... [--only NAME] [--all]
# Shows 3 hits per pattern; --all shows every hit, --only filters by pattern name.
# Matches one line at a time: an attribute split across lines is missed.
# Exit 0: sweep ran. Exit 2: bad input, or the search cannot run.

usage() {
  echo "usage: sweep-web.sh <path>... [--only NAME] [--all]" >&2
  exit 2
}

only=
limit=3
count=$#
while [ "$count" -gt 0 ]; do
  argument=$1
  shift
  count=$((count - 1))
  case $argument in
    --all) limit=0 ;;
    --only)
      [ "$count" -gt 0 ] || usage
      only=$1
      shift
      count=$((count - 1))
      ;;
    -*) usage ;;
    *)
      [ -e "$argument" ] || { echo "no such path: $argument" >&2; exit 2; }
      set -- "$@" "$argument"
      ;;
  esac
done
[ $# -gt 0 ] || usage

search() {
  grep -rnHE \
    --include='*.css' --include='*.scss' --include='*.sass' --include='*.less' \
    --include='*.html' --include='*.js' --include='*.jsx' --include='*.ts' --include='*.tsx' \
    --include='*.vue' --include='*.svelte' --include='*.astro' --exclude='*.min.*' \
    --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=dist --exclude-dir=build \
    --exclude-dir=out --exclude-dir=coverage --exclude-dir=vendor --exclude-dir=.next \
    --exclude-dir=.nuxt --exclude-dir=.svelte-kit --exclude-dir='dist-*' \
    --exclude-dir=.venv --exclude-dir=venv --exclude-dir=site-packages --exclude-dir=target \
    "$@"
}

# A grep without these options (BusyBox, for example) must fail loudly, not report zero hits.
grep -q --include='*.html' --exclude-dir=node_modules -e . -- /dev/null
probe=$?
[ "$probe" -le 1 ] || { echo "sweep-web.sh: the installed grep cannot run this sweep (exit $probe); run the checks by hand or use GNU grep" >&2; exit 2; }

# check NAME PATTERN PATH...: count line, then the hits; a grep error stops the sweep.
check() {
  name=$1
  pattern=$2
  shift 2
  if [ -n "$only" ]; then
    printf '%s' "$name" | grep -qiF -e "$only" || return 0
  fi
  hits=$(search -e "$pattern" -- "$@")
  status=$?
  [ "$status" -le 1 ] || { echo "sweep-web.sh: search failed for \"$name\" (grep exit $status)" >&2; exit 2; }
  total=$(printf '%s\n' "$hits" | grep -c .)
  echo "== $name: $total"
  [ "$total" -eq 0 ] && return 0
  if [ "$limit" -gt 0 ]; then
    printf '%s\n' "$hits" | head -n "$limit" | cut -c1-200
  else
    printf '%s\n' "$hits" | cut -c1-200
  fi
  [ "$total" -gt 20 ] && echo "   (over 20: report one systemic token or component finding)"
  return 0
}

check "Raw color" "#([0-9A-Fa-f]{3,4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})([^0-9A-Za-z_-]|$)" "$@"
check "Pixel type size" "font-size:[[:space:]]*[0-9.]+px|fontSize:[[:space:]]*([0-9]|['\"][0-9.]+px)|text-\[[0-9.]+px\]" "$@"
check "Removed outline" "outline:[[:space:]]*['\"]?(none|0(px)?)([^.0-9A-Za-z]|$)|outline-none" "$@"
check "Full viewport height" "100vh|(^|[^A-Za-z])h-screen" "$@"
check "Disabled zoom" "user-scalable[[:space:]]*=[[:space:]]*(no|0)|maximum-scale[[:space:]]*=[[:space:]]*1(\.0+)?([^0-9.]|$)|userScalable:[[:space:]]*false|maximumScale:[[:space:]]*1(\.0+)?([^0-9.]|$)" "$@"
check "Click on div or span" "<(div|span)([[:space:]][^>]*)?[[:space:]](onClick|@click|v-on:click|on:click|\(click\))" "$@"
check "Important override" "!important" "$@"
check "Menu role" "role=\{?['\"]menu['\"]" "$@"
exit 0
