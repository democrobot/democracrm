#!/bin/bash
# Creates the two database roles described in docs/development/security.md:
# one that owns the tables and runs migrations, and one for the running app
# that can read and write rows but not change the schema.
#
# The database container runs this once, when its volume is first created.
set -euo pipefail

psql --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set db="$POSTGRES_DB" --set owner_password="$DB_OWNER_PASSWORD" --set app_password="$DB_APP_PASSWORD" <<'SQL'
CREATE ROLE democracrm_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE democracrm_app LOGIN PASSWORD :'app_password';
ALTER DATABASE :"db" OWNER TO democracrm_owner;
CREATE EXTENSION IF NOT EXISTS postgis;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO democracrm_owner;
GRANT USAGE ON SCHEMA public TO democracrm_app;
ALTER DEFAULT PRIVILEGES FOR ROLE democracrm_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO democracrm_app;
ALTER DEFAULT PRIVILEGES FOR ROLE democracrm_owner IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO democracrm_app;
SQL
