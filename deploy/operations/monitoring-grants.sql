\set ON_ERROR_STOP on
-- Run as the database operator for a dedicated non-owner login.
SELECT set_config('muk.monitor_role', :'monitor_role', false);
DO $$
DECLARE principal name := current_setting('muk.monitor_role');
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname=principal AND rolcanlogin AND NOT rolsuper
                 AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolreplication AND NOT rolbypassrls) THEN
    RAISE EXCEPTION 'Use a dedicated unprivileged monitoring login';
  END IF;
  IF EXISTS (SELECT FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=principal)
             AND roleid<>(SELECT oid FROM pg_roles WHERE rolname='pg_read_all_stats')) THEN
    RAISE EXCEPTION 'Monitoring login has unrelated role membership';
  END IF;
  EXECUTE format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), principal);
  EXECUTE format('GRANT pg_read_all_stats TO %I', principal);
  EXECUTE format('ALTER ROLE %I IN DATABASE %I SET default_transaction_read_only TO on', principal, current_database());
END $$;
