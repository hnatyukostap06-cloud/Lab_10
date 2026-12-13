# Database migrations

The application uses SQLAlchemy models and creates its schema at startup.
The `migrations/` directory is retained for deployment migration tooling.
For a new migration in the database team workflow, add a versioned Alembic
revision and deploy it before starting a new application container.
