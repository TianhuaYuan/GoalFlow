# Deployment modes

## Desktop

Use `CORTEX_APP_ENV=desktop`. Data is stored under `CORTEX_DATA_DIR` (or the platform default), the service binds to loopback by default, and the local owner is bootstrapped automatically.

## Private web

Use `docker compose -f docker-compose.yml -f docker-compose.postgres.yml up --build`. Set a real `CORTEX_AUTH_SECRET`, a non-default database password, and a TLS reverse proxy. The first user is created once through `/login`; subsequent requests require a workspace-bound access token.

The runtime does not trust the frontend for workspace selection. Workspace identity comes from the verified token and is applied to ORM reads and writes.
