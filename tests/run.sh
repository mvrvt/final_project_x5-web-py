#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
compose=(docker compose --project-name "booking-tests-$$" --env-file .env.example
    -f compose.yaml -f compose.test.yaml)

cleanup() {
    "${compose[@]}" down --remove-orphans --rmi local
}
trap cleanup EXIT

"${compose[@]}" up --build --abort-on-container-exit --exit-code-from tests --attach tests
