#!/bin/sh
set -e

echo "Starting backend bootstrap..."

attempt=1
while [ "$attempt" -le 30 ]; do
  echo "Initializing database (attempt $attempt/30)..."

  if python /app/scripts/init_db.py; then
    echo "Database schema ready."
    python /app/scripts/seed_scenarios.py
    echo "Scenario seed complete."
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000
  fi

  attempt=$((attempt + 1))
  sleep 2
done

echo "Backend bootstrap failed after 30 attempts."
exit 1
