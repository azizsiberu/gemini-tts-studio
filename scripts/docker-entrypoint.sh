#!/bin/sh
set -e
mkdir -p /app/data
chown appuser:appuser /app/data
exec runuser -u appuser -- "$@"
