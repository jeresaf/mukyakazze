from django.db import migrations

SOURCE_TABLES = (
    'accounts_auditevent', 'catalog_area', 'catalog_category', 'catalog_city', 'catalog_country',
    'catalog_mediaasset', 'catalog_promoter', 'catalog_venue', 'events_event',
    'events_eventattachment', 'events_occurrence', 'events_price', 'events_verification',
)
PERMISSION_TABLES = ('accounts_user_groups', 'accounts_user_user_permissions', 'auth_group',
                     'auth_group_permissions', 'auth_permission')
IMMUTABLE = ('publishing_revision', 'publishing_dependency', 'publishing_decision', 'publishing_outbox')


def install(apps, schema_editor):
    apps.get_model('publishing', 'Stream').objects.using(schema_editor.connection.alias).create(pk=1)
    schema_editor.execute("""
        CREATE FUNCTION publishing_dirty() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE publishing_stream SET source_epoch = source_epoch + 1,
                permission_epoch = permission_epoch + TG_ARGV[0]::integer WHERE id = 1;
            RETURN NULL;
        END $$;
    """)
    for table in (*SOURCE_TABLES, *PERMISSION_TABLES):
        epoch = int(table in PERMISSION_TABLES)
        schema_editor.execute(f"""
            CREATE TRIGGER publishing_dirty AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {table}
            FOR EACH STATEMENT EXECUTE FUNCTION publishing_dirty('{epoch}')
        """)
    schema_editor.execute("""
        CREATE TRIGGER publishing_dirty
        AFTER UPDATE OF session_version, is_active, is_superuser OR DELETE OR TRUNCATE ON accounts_user
        FOR EACH STATEMENT EXECUTE FUNCTION publishing_dirty('0')
    """)
    schema_editor.execute("""
        CREATE FUNCTION publishing_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Publication evidence is append-only';
        END $$;
    """)
    for table in IMMUTABLE:
        schema_editor.execute(f"""
            CREATE TRIGGER publishing_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON {table}
            FOR EACH STATEMENT EXECUTE FUNCTION publishing_immutable()
        """)


def remove(apps, schema_editor):
    for table in (*SOURCE_TABLES, *PERMISSION_TABLES, 'accounts_user'):
        schema_editor.execute(f'DROP TRIGGER publishing_dirty ON {table}')
    for table in IMMUTABLE:
        schema_editor.execute(f'DROP TRIGGER publishing_immutable ON {table}')
    schema_editor.execute('DROP FUNCTION publishing_dirty()')
    schema_editor.execute('DROP FUNCTION publishing_immutable()')


class Migration(migrations.Migration):
    dependencies = [('publishing', '0001_initial')]
    operations = [migrations.RunPython(install, remove)]
