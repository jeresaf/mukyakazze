from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False
    dependencies = [('events', '0006_editorial_day_page')]
    operations = [
        AddIndexConcurrently(
            model_name='occurrence',
            index=models.Index(fields=['status', 'is_cancelled'], name='events_status_cancel_idx'),
        ),
    ]
