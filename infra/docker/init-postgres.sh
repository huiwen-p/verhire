#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
  CREATE USER verihire_issuer WITH PASSWORD 'verihire_issuer';
  CREATE DATABASE verihire_issuer OWNER verihire_issuer;
EOSQL
