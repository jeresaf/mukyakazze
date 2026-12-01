-- Dedicated database only. Run after runtime-grants.sql as database owner.
\set ON_ERROR_STOP on
BEGIN;
SELECT current_database() = :'database_name'
 AND EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname = :'backup_role'
   AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
   AND r.rolname <> current_user AND r.rolname <> :'runtime_role' AND r.rolname <> :'dispatcher_role'
   AND NOT EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member=r.oid)
   AND NOT EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
                   WHERE n.nspname='public' AND c.relowner=r.oid)
   AND NOT EXISTS (SELECT 1 FROM pg_namespace n WHERE n.nspname='public' AND n.nspowner=r.oid)
   AND NOT EXISTS (SELECT 1 FROM pg_database d WHERE d.datname=current_database() AND d.datdba=r.oid)) AS valid \gset
\if :valid
\else
  SELECT 1/0;
\endif
REVOKE ALL ON DATABASE :"database_name" FROM :"backup_role";
GRANT CONNECT ON DATABASE :"database_name" TO :"backup_role";
REVOKE ALL ON SCHEMA public FROM :"backup_role";
GRANT USAGE ON SCHEMA public TO :"backup_role";
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM :"backup_role";
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM :"backup_role";
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"backup_role";
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO :"backup_role";
COMMIT;
