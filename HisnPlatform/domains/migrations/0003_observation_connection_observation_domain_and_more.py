import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('domains', '0002_checkrun_observation_and_more'),
        ('integrations', '0001_initial'),
        ('organizations', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='observation',
            name='connection',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='observations', to='integrations.providerconnection'),
        ),
        migrations.AddField(
            model_name='observation',
            name='domain',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='observations', to='domains.domain'),
        ),
        migrations.AddField(
            model_name='observation',
            name='organization',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='observations', to='organizations.organization'),
        ),
        migrations.AddField(
            model_name='observation',
            name='run',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='observations', to='domains.checkrun'),
        ),
        migrations.AddIndex(
            model_name='checkrun',
            index=models.Index(fields=['organization', 'domain', '-created_at'], name='domains_che_organiz_9ff7e7_idx'),
        ),
        migrations.AddConstraint(
            model_name='checkrun',
            constraint=models.UniqueConstraint(condition=models.Q(('status__in', ['queued', 'running'])), fields=('domain',), name='one_active_run_per_domain'),
        ),
        migrations.AddIndex(
            model_name='observation',
            index=models.Index(fields=['organization', 'domain', 'control', '-checked_at'], name='domains_obs_organiz_2d2a80_idx'),
        ),
    ]
