#!/usr/bin/env bash
# Downloads mcp-publisher, the CLI of the official MCP Registry, for a Linux x86-64 runner
# into the directory $1. The version and the archive's SHA-256 are pinned: the release job
# gives this program an identity token. To update, change both (the release page of
# modelcontextprotocol/registry shows the digest); ci.yml runs it on every pull request.
set -euo pipefail

version="1.8.1"
sha256="a06c9096dcb9727c13555b6be26c7effa707b01f06a4c561ba7a3635443cf2cc"
target="${1:?usage: install_mcp_publisher.sh <directory>}"

archive="$(mktemp)"
trap 'rm -f "$archive"' EXIT
curl --fail --silent --show-error --location --retry 3 --output "$archive" \
  "https://github.com/modelcontextprotocol/registry/releases/download/v$version/mcp-publisher_linux_amd64.tar.gz"
echo "$sha256  $archive" | sha256sum --check --quiet
mkdir -p "$target"
tar -xzf "$archive" -C "$target" mcp-publisher
