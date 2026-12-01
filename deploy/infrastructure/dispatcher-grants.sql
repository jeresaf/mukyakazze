-- Run as dedicated DB owner after migrations and runtime-grants.sql.
-- Match the web script's nonowner role guards. Remove legacy grants first.
\set ON_ERROR_STOP on
BEGIN;
SELECT current_database() = :'database_name'
 AND EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname = :'dispatcher_role'
   AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
   AND r.rolname <> current_user AND r.rolname <> :'runtime_role'
   AND NOT EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member=r.oid)
   AND NOT EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
                   WHERE n.nspname='public' AND c.relowner=r.oid)
   AND NOT EXISTS (SELECT 1 FROM pg_namespace n WHERE n.nspname='public' AND n.nspowner=r.oid)
   AND NOT EXISTS (SELECT 1 FROM pg_database d WHERE d.datname=current_database() AND d.datdba=r.oid)) AS valid \gset
\if :valid
\else
  SELECT 1/0;
\endif
REVOKE ALL ON DATABASE :"database_name" FROM :"dispatcher_role";
GRANT CONNECT ON DATABASE :"database_name" TO :"dispatcher_role";
REVOKE ALL ON SCHEMA public FROM :"dispatcher_role";
GRANT USAGE ON SCHEMA public TO :"dispatcher_role";
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM :"dispatcher_role";
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM :"dispatcher_role";
GRANT SELECT ON
 public.django_migrations, public.auth_group, public.auth_group_permissions, public.auth_permission,
 public.django_content_type, public.accounts_user, public.accounts_user_groups,
 public.accounts_user_user_permissions, public.editorial_issue, public.editorial_issueevent, public.editorial_comingup,
 public.editorial_renderjob, public.editorial_renderartifact, public.editorial_artifactversion, public.editorial_artifactreference,
 public.catalog_category, public.catalog_country, public.catalog_city, public.catalog_area, public.catalog_venue,
 public.catalog_promoter, public.catalog_sponsor, public.catalog_mediaasset, public.events_event,
 public.events_occurrence, public.events_price, public.events_verification, public.events_eventattachment
 TO :"dispatcher_role";
GRANT UPDATE ON public.editorial_renderjob, public.editorial_artifactversion TO :"dispatcher_role";
-- PostgreSQL SELECT FOR UPDATE requires UPDATE on at least one column.
GRANT UPDATE (last_login) ON public.accounts_user TO :"dispatcher_role";
GRANT INSERT ON public.editorial_renderartifact, public.editorial_artifactversion, public.accounts_auditevent TO :"dispatcher_role";
COMMIT;
