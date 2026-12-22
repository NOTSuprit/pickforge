#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -d .git ]; then
  echo "Updating PickForge from Git..."
  git pull --ff-only
else
  echo "This copy is not a Git clone, so it cannot auto-update."
  echo "Clone the GitHub repo once, then use this script for every update."
fi

echo "Building and starting PickForge..."
docker compose up --build
