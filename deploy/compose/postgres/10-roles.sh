#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v core_password="$CORE_DB_PASSWORD" \
  -v owner_password="$AHANROBA_DB_PASSWORD" \
  -v app_password="$AHANROBA_APP_DB_PASSWORD" <<'SQL'
CREATE ROLE resana_core LOGIN CREATEDB PASSWORD :'core_password';
CREATE ROLE ahanroba LOGIN PASSWORD :'owner_password';
CREATE ROLE ahanroba_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
CREATE DATABASE resana_core OWNER resana_core;
CREATE DATABASE ahanroba OWNER ahanroba;
SQL
