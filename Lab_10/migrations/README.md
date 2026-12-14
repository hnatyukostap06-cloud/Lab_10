# Database migrations

The application uses SQLAlchemy models and creates any missing tables at startup
for local development. For a clean deployment database, run `alembic upgrade head`
before starting the application. Alembic reads the same `DATABASE_URL` setting as
the API (from the environment or `.env`) and adapts the project's async SQLite URL
for its synchronous migration runner.

For a schema change, add a versioned Alembic revision and deploy it before starting
the new application container. Do not edit an already-applied migration in a
deployed database; add a new revision instead.
