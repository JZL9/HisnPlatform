import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('domains', '0002_checkrun_observation_and_more'),
        ('organizations', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ProviderConnection',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('provider', models.CharField(choices=[('microsoft365', 'Microsoft 365'), ('cloudflare', 'Cloudflare')], max_length=20)),
                ('mode', models.CharField(choices=[('live', 'Live'), ('fixture', 'Sample data')], default='live', max_length=10)),
                ('status', models.CharField(choices=[('pending', 'Waiting for consent'), ('connected', 'Connected'), ('consent_denied', 'Consent denied'), ('unavailable', 'Unavailable'), ('revoked', 'Disconnected')], default='pending', max_length=20)),
                ('external_id', models.CharField(blank=True, max_length=64)),
                ('external_name', models.CharField(blank=True, max_length=253)),
                ('encrypted_credentials', models.TextField(blank=True)),
                ('fixture_state', models.CharField(blank=True, max_length=20)),
                ('last_attempt_at', models.DateTimeField(blank=True, null=True)),
                ('last_success_at', models.DateTimeField(blank=True, null=True)),
                ('last_error_code', models.CharField(blank=True, max_length=40)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('revoked_at', models.DateTimeField(blank=True, null=True)),
                ('created_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('domain', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='connections', to='domains.domain')),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='connections', to='organizations.organization')),
            ],
            options={
                'ordering': ['provider'],
            },
        ),
        migrations.CreateModel(
            name='ProviderSnapshot',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('source', models.CharField(max_length=10)),
                ('settings_data', models.JSONField(default=dict)),
                ('score', models.JSONField(blank=True, default=dict)),
                ('fetched_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('connection', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='snapshots', to='integrations.providerconnection')),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='+', to='organizations.organization')),
            ],
            options={
                'ordering': ['-fetched_at'],
            },
        ),
        migrations.AddConstraint(
            model_name='providerconnection',
            constraint=models.UniqueConstraint(condition=models.Q(('status', 'revoked'), _negated=True), fields=('organization', 'provider'), name='one_active_connection_per_provider'),
        ),
    ]
