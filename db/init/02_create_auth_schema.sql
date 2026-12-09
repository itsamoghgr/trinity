-- Runs once, after 01_create_database_and_roles.sql.
-- Creates the auth schema inside the trinity database for Supabase Auth.

\connect trinity

-- Supabase Auth keeps all of its tables (users, sessions, multi-factor factors) here.
CREATE SCHEMA IF NOT EXISTS auth AUTHORIZATION supabase_auth_admin;

-- Supabase Auth connects with search_path=auth, so its tables never land in public.
ALTER ROLE supabase_auth_admin SET search_path = auth;

-- Allows Supabase Auth to connect and to create the trusted extensions its migrations need.
GRANT CONNECT, CREATE ON DATABASE trinity TO supabase_auth_admin;

-- The backend does not read the auth schema directly.
-- It talks to Supabase Auth through its HTTP admin api (service to service).
