from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('events', '0003_assignments_attachments')]
    operations = [
        migrations.AddIndex(
            model_name='occurrence',
            index=models.Index(fields=['-created_at', 'id'], name='events_occ_created_id_idx'),
        ),
        migrations.AddIndex(
            model_name='occurrence',
            index=models.Index(fields=['editorial_date'], name='events_occ_editorial_idx'),
        ),
    ]
