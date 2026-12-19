-- One database per service (database-per-service pattern).
-- Each service connects only to its own database, so no service
-- can read another service's tables directly.
CREATE DATABASE auth_db;
CREATE DATABASE inventory_db;
CREATE DATABASE forecast_db;
CREATE DATABASE donation_db;
CREATE DATABASE matching_db;
CREATE DATABASE routing_db;
