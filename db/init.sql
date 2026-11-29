-- Se ejecuta una sola vez, al crear el volumen de PostgreSQL.
-- Requiere psql 16+ (\getenv). La contraseña del rol app_ia llega desde APP_DB_PASSWORD.

\getenv app_ia_password APP_DB_PASSWORD

-- Rol de aplicación con privilegios mínimos
CREATE ROLE app_ia LOGIN PASSWORD :'app_ia_password';

-- Conexión: se retira a PUBLIC y solo se concede a app_ia
DO $$
BEGIN
    EXECUTE format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO app_ia', current_database());
END $$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Esquema de datos
CREATE TABLE IF NOT EXISTS clasificaciones (
    id           BIGSERIAL PRIMARY KEY,
    mensaje      TEXT        NOT NULL,
    categoria    VARCHAR(20) NOT NULL,
    confianza    REAL        NOT NULL CHECK (confianza BETWEEN 0 AND 1),
    motor        VARCHAR(10) NOT NULL,
    modelo       VARCHAR(40),
    latencia_ms  REAL        NOT NULL,
    creado_en    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_clasificaciones_creado_en
    ON clasificaciones (creado_en);

-- Privilegios mínimos: USAGE en la secuencia es obligatorio para que INSERT funcione con BIGSERIAL
GRANT USAGE ON SCHEMA public TO app_ia;
GRANT SELECT, INSERT ON TABLE clasificaciones TO app_ia;
GRANT USAGE ON SEQUENCE clasificaciones_id_seq TO app_ia;