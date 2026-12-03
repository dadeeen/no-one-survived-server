#!/usr/bin/env bash
set -euo pipefail

image=${1:?expected registry image name}
tag=${2:?expected release tag}
stable_pattern='(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)'
if [[ ! "$tag" =~ ^v${stable_pattern}(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$ ]]; then
  echo "Release tags must use valid vMAJOR.MINOR.PATCH SemVer with an optional pre-release suffix" >&2
  exit 1
fi
version=${tag#v}
if [[ "$version" == *-* ]]; then
  IFS='.' read -r -a identifiers <<<"${version#*-}"
  for identifier in "${identifiers[@]}"; do
    if [[ "$identifier" =~ ^0[0-9]+$ ]]; then
      echo "Numeric pre-release identifiers must not contain leading zeroes" >&2
      exit 1
    fi
  done
fi

# An empty result means that this exact manifest is absent. Registry, network
# and authentication errors must not authorize creating or moving a tag.
inspect_image() {
  local ref="$image:$1" result
  if result=$(docker buildx imagetools inspect "$ref" --format '{{json .Image}}' 2>&1); then
    [[ -n "$result" ]] || { echo "Empty inspection for $ref" >&2; return 1; }
    printf '%s\n' "$result"
  elif [[ "$result" != "ERROR: $ref: not found" ]]; then
    printf 'Unable to inspect %s: %s\n' "$ref" "$result" >&2
    return 1
  fi
}

existing=$(inspect_image "$version")
if [[ -n "$existing" ]]; then
  echo "Refusing to overwrite existing release tag: $image:$version" >&2
  exit 1
fi

if [[ "$version" == *-* ]]; then
  printf '%s\n' publish_latest=false publish_minor=false
  exit 0
fi

for output in latest minor; do
  alias=latest
  if [[ "$output" == minor ]]; then
    alias=${version%.*}
  fi
  existing=$(inspect_image "$alias")
  promote=true
  if [[ -n "$existing" ]]; then
    published=$(jq -er '(.config // .["linux/amd64"].config).Labels["org.opencontainers.image.version"]' <<<"$existing")
    if [[ ! "$published" =~ ^${stable_pattern}$ ]]; then
      echo "Unrecognized published version for $image:$alias: $published" >&2
      exit 1
    fi
    newest=$(printf '%s\n' "$published" "$version" | LC_ALL=C sort -V | tail -n 1)
    if [[ "$newest" != "$version" ]]; then
      promote=false
    fi
  fi
  echo "publish_$output=$promote"
done
