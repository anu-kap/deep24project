#!/usr/bin/env bash
# Build images without attestation/provenance (faster). Then start with compose.
set -e
cd "$(dirname "$0")/.."
docker build --provenance=false -f backend/Dockerfile -t deep24project-backend ./backend
docker build --provenance=false -f frontend/Dockerfile -t deep24project-frontend ./frontend
docker compose up
