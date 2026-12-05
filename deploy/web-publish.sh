#!/bin/sh
# Publish the built web app (/dist in this image) into the volume Caddy serves (/srv/web).
# Nobody is cut off: pages already open keep working, a reload gets the new build.
#   1. every file but the entry files is copied first. Files under /assets carry their content's
#      hash in their name, so the new ones never replace the ones an open page still asks for;
#   2. the entry files (index.html, the service worker, the manifest) are swapped in last, each
#      by a rename, so a browser never reads half a file or a page whose assets are not there yet;
#   3. assets older than KEEP_DAYS that this build does not have are removed.
set -eu

SRC="${SRC:-/dist}"
DST="${DST:-/srv/web}"
KEEP_DAYS="${KEEP_DAYS:-7}"
ENTRY="index.html sw.js manifest.webmanifest"

[ -f "$SRC/index.html" ] || { echo "web-publish: no build in $SRC" >&2; exit 1; }
mkdir -p "$DST"

is_entry() {
  for name in $ENTRY; do [ "$1" = "$name" ] && return 0; done
  return 1
}

# one file: written next to its place, then renamed into it
put() {
  mkdir -p "$(dirname "$DST/$1")" && cp -p "$1" "$DST/$1.publishing" && mv -f "$DST/$1.publishing" "$DST/$1"
}

cd "$SRC"
# the list goes through a file, not a pipe: the loop then runs in this shell, and a copy that
# fails (disk full) ends the publish here, before the page is pointed at files that are not there
list="$(mktemp)"
trap 'rm -f "$list"' EXIT
find . -type f | sed 's|^\./||' >"$list"
while read -r file; do
  is_entry "$file" && continue
  # the same file already there (a hashed asset, a model): left alone
  if [ -f "$DST/$file" ] && cmp -s "$file" "$DST/$file"; then
    continue
  fi
  put "$file" || { echo "web-publish: could not copy $file" >&2; exit 1; }
done <"$list"
for name in $ENTRY; do
  [ -f "$name" ] || continue
  put "$name" || { echo "web-publish: could not copy $name" >&2; exit 1; }
done

if [ -d "$DST/assets" ]; then
  find "$DST/assets" -type f -mtime +"$KEEP_DAYS" | while read -r old; do
    [ -f "$SRC/assets/${old#"$DST"/assets/}" ] || rm -f "$old"
  done
fi
echo "web-publish: $(find . -type f | wc -l | tr -d ' ') files in $DST"
