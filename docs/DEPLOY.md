# Hosting

Nothing in this repository is deployed. No host account is configured.

The app that runs today is SQLite, haversine, and OR-Tools, started with `./dev.sh` or `docker compose up`. Ports are 4317 (web) and 8421 (API). See `docs/ADMIN_SETTINGS.md`.

Postgres, PostGIS, and pgvector are a pilot design. They are not built, and this prototype does not connect to them.
