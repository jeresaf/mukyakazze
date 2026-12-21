from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False
    dependencies = [('events', '0005_event_title_trigram')]
    operations = [
        AddIndexConcurrently(
            model_name='occurrence',
            index=models.Index(fields=['editorial_date', '-created_at', 'id'], name='events_day_page_idx'),
        ),
    ]
