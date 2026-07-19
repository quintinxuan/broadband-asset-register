#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
exec docker compose exec -T app python -c 'from app.config import get_settings; from app.services.backups import create_backup; print(create_backup(get_settings()))'
