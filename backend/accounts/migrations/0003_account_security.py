import django.db.models.deletion
from django.db import migrations, models
import uuid


class Migration(migrations.Migration):
    dependencies = [('accounts', '0002_audit_guard')]

    operations = [
        migrations.CreateModel(
            name='AccountSecurity',
            fields=[
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True,
                                              related_name='security', serialize=False, to='accounts.user')),
                ('factor', models.BinaryField(blank=True, default=bytes)),
                ('pending_factor', models.BinaryField(blank=True, default=bytes)),
                ('pending_digest', models.CharField(blank=True, max_length=64)),
                ('pending_until', models.DateTimeField(null=True)),
                ('last_step', models.BigIntegerField(default=-1)),
                ('recovery_digests', models.JSONField(default=list)),
                ('challenge_digest', models.CharField(blank=True, max_length=64)),
                ('challenge_until', models.DateTimeField(null=True)),
                ('enrollment_digest', models.CharField(blank=True, max_length=64)),
                ('enrollment_until', models.DateTimeField(null=True)),
                ('restore_pending', models.BooleanField(default=False)),
            ],
        ),
        migrations.CreateModel(
            name='AccountRecovery',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('version', models.PositiveIntegerField()),
                ('claimant_digest', models.CharField(max_length=64)),
                ('status', models.CharField(choices=[('PENDING', 'Pending'), ('APPROVED', 'Approved'), ('CLOSED', 'Closed')],
                                            default='PENDING', max_length=8)),
                ('reviewer_version', models.PositiveIntegerField(null=True)),
                ('expires_at', models.DateTimeField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('reviewer', models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                                related_name='+', to='accounts.user')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                            related_name='recovery_requests', to='accounts.user')),
            ],
            options={
                'indexes': [models.Index(fields=['status', 'expires_at'], name='accounts_recovery_open_idx')],
                'constraints': [
                    models.UniqueConstraint(fields=('user',), condition=models.Q(status__in=('PENDING', 'APPROVED')),
                                            name='accounts_one_open_recovery'),
                    models.CheckConstraint(condition=~models.Q(user=models.F('reviewer')),
                                           name='accounts_independent_recovery'),
                ],
            },
        ),
    ]
