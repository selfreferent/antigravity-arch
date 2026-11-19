#!/bin/sh
# SPDX-License-Identifier: 0BSD
exec python3 "$(dirname "$0")/../upstream.py" update "$@"
