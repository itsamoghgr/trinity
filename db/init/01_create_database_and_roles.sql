-- Runs once, when the Postgres data volume is empty.
-- Executed by psql as the postgres superuser, connected to the default "postgres" database.
-- Passwords come from environment variables of the postgres container (see deploy/docker-compose.yml).

\getenv trinity_backend_password TRINITY_BACKEND_DATABASE_PASSWORD
\getenv supabase_auth_admin_password SUPABASE_AUTH_DATABASE_PASSWORD

-- Role used by the FastAPI backend and the Celery worker.
CREATE ROLE trinity_backend
    LOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    PASSWORD :'trinity_backend_password';

-- Role used by Supabase Auth. It owns the auth schema and runs its own migrations there.
CREATE ROLE supabase_auth_admin
    LOGIN
    NOINHERIT
    CREATEROLE
    NOREPLICATION
    PASSWORD :'supabase_auth_admin_password';

-- The application database. The backend role owns it, so it owns the public schema too.
CREATE DATABASE trinity OWNER trinity_backend;
