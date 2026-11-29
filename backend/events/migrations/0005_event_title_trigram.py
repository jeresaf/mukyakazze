from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import migrations
from django.db.models.functions import Upper


class Migration(migrations.Migration):
    dependencies = [('events', '0004_occurrence_read_indexes')]
    operations = [
        # Do not drop the extension on reversal: other applications may use it.
        migrations.RunSQL('CREATE EXTENSION IF NOT EXISTS pg_trgm', migrations.RunSQL.noop),
        # The operator class belongs outside the expression parentheses.
        # Explicit DDL avoids Django's invalid ((UPPER(title) gin_trgm_ops)) SQL.
        # Keep the model/migration state identical to the intended index.
        migrations.RunSQL(
            'CREATE INDEX "events_title_trgm_idx" ON "events_event" '
            'USING gin ((UPPER("title")) gin_trgm_ops)',
            'DROP INDEX "events_title_trgm_idx"',
            state_operations=[migrations.AddIndex(
                model_name='event',
                index=GinIndex(OpClass(Upper('title'), name='gin_trgm_ops'), name='events_title_trgm_idx'),
            )],
        ),
    ]
