#!/bin/sh -e

# luxos-mcp: Build the .deb package for luxos-mcp.
# Copyright (C) 2024-2026 The LuxOS authors
#
# This file is part of `luxos-mcp`.
#
# `luxos-mcp` is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# `luxos-mcp` is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with `luxos-mcp`; if not, write to the Free Software Foundation, Inc.,
# 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.

# Build the luxos-mcp .deb package.
#
# Usage: ./build-deb.sh [output-dir]
#
# The resulting .deb is placed in the parent directory (or $1 if given),
# matching how other LuxOS packages are built and picked up by the ISO
# build pipeline.

set -e

cd "$(dirname "$0")"

OUT_DIR="${1:-..}"

# Clean any previous build artifacts so we don't ship stale files.
if [ -d "debian/luxos-mcp" ]; then
    rm -rf debian/luxos-mcp
fi

# Build a binary-only package (no source .changes needed for the ISO).
dpkg-buildpackage --build=binary -us -uc -b

# Move the built .deb to the output directory.
DEB="$(ls ../*.deb 2>/dev/null | head -n1)"
if [ -z "$DEB" ]; then
    echo "ERROR: no .deb produced by dpkg-buildpackage" >&2
    exit 1
fi

mkdir -p "$OUT_DIR"
mv "$DEB" "$OUT_DIR/"
echo "Built: $OUT_DIR/$(basename "$DEB")"
