-- Runs once on first initialization of the postgres_data volume.
-- Creates the Evolution API database and its user alongside the app DB (velox_ai).
CREATE USER evolution WITH PASSWORD 'evolutionpass2026';
CREATE DATABASE evolution OWNER evolution;
