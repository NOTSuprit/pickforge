#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
rm -f your_files/pickforge-fullstack-ml.zip
mkdir -p your_files
zip -r your_files/pickforge-fullstack-ml.zip pickforge \
  -x 'pickforge/.git/*' \
     'pickforge/.venv/*' \
     'pickforge/frontend/node_modules/*' \
     'pickforge/frontend/.next/*' \
     'pickforge/**/__pycache__/*' \
     'pickforge/backend/pickforge.db' \
     'pickforge/frontend/tsconfig.tsbuildinfo' \
     'pickforge/frontend/next-env.d.ts' \
     'pickforge/backend/.pytest_cache/*'
