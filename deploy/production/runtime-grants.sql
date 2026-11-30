-- Dedicated application database only. Run as database/schema/object owner
-- (or authorized DBA) after migrations, with the application stopped.
-- psql -X -v ON_ERROR_STOP=1 -v database_name=... -v runtime_role=... -f this-file
\set ON_ERROR_STOP on
BEGIN;
SELECT current_database() = :'database_name'
  AND EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname = :'runtime_role'
    AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
    AND r.rolname <> current_user
    AND NOT EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member=r.oid)
    AND NOT EXISTS (SELECT 1 FROM pg_database d WHERE d.datdba=r.oid AND d.datname=current_database())
    AND NOT EXISTS (SELECT 1 FROM pg_namespace n WHERE n.nspowner=r.oid AND n.nspname='public')
    AND NOT EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relowner=r.oid AND n.nspname='public')) AS valid \gset
\if :valid
\else
  \echo Refusing grants: wrong database or unsafe runtime identity
  SELECT 1/0;
\endif
-- This is intentionally not a shared database policy. Explicitly grant CONNECT
-- to the separate backup and migration principals as part of provisioning.
REVOKE ALL ON DATABASE :"database_name" FROM PUBLIC, :"runtime_role";
GRANT CONNECT ON DATABASE :"database_name" TO :"runtime_role";
REVOKE ALL ON SCHEMA public FROM PUBLIC, :"runtime_role";
GRANT USAGE ON SCHEMA public TO :"runtime_role";
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, :"runtime_role";
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, :"runtime_role";

-- Read permission includes framework metadata needed by Django authorization.
GRANT SELECT ON
 public.accounts_user, public.accounts_user_groups, public.accounts_user_user_permissions,
 public.accounts_auditevent, public.accounts_loginbucket, public.accounts_accountsecurity, public.accounts_accountrecovery,
 public.auth_group, public.auth_group_permissions, public.auth_permission,
 public.django_content_type, public.django_migrations, public.django_session,
 public.catalog_category, public.catalog_country, public.catalog_city, public.catalog_area,
 public.catalog_venue, public.catalog_promoter, public.catalog_sponsor, public.catalog_mediaasset,
 public.events_event, public.events_occurrence, public.events_price, public.events_verification,
 public.events_eventattachment, public.editorial_issue, public.editorial_issueevent,
 public.editorial_comingup, public.editorial_renderjob, public.editorial_renderartifact,
 public.editorial_artifactversion, public.editorial_artifactreference, public.editorial_magazinepublication,
 public.editorial_publicationversion, public.editorial_publicationdecision, public.editorial_publicationrecipient,
 public.editorial_distributionevent TO :"runtime_role";

-- Mutable business records are archived rather than deleted.
GRANT INSERT, UPDATE ON public.accounts_user, public.accounts_loginbucket,
 public.accounts_accountsecurity, public.accounts_accountrecovery,
 public.catalog_category, public.catalog_country, public.catalog_city, public.catalog_area,
 public.catalog_venue, public.catalog_promoter, public.catalog_sponsor, public.catalog_mediaasset,
 public.events_event, public.events_occurrence, public.editorial_issue, public.editorial_renderjob,
 public.editorial_artifactversion, public.editorial_publicationversion, public.editorial_publicationrecipient TO :"runtime_role";
-- Replaced child collections and sessions need deletion; keep parent rows protected.
GRANT INSERT, UPDATE, DELETE ON public.django_session, public.events_price,
 public.editorial_issueevent TO :"runtime_role";
GRANT INSERT, DELETE ON public.accounts_user_groups, public.events_eventattachment,
 public.editorial_comingup TO :"runtime_role";
-- Append-only tables have no UPDATE, DELETE, TRUNCATE or DDL authority.
GRANT INSERT ON public.accounts_auditevent, public.events_verification, public.editorial_renderartifact,
 public.editorial_magazinepublication, public.editorial_publicationdecision, public.editorial_distributionevent,
 public.editorial_artifactreference TO :"runtime_role";
GRANT USAGE ON SEQUENCE public.accounts_user_groups_id_seq, public.events_eventattachment_id_seq,
 public.editorial_artifactreference_id_seq TO :"runtime_role";
COMMIT;
