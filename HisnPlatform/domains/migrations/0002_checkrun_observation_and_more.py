import django.db.models.deletion
import django.utils.timezone
import domains.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('domains', '0001_initial'),
        ('organizations', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='CheckRun',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('status', models.CharField(choices=[('queued', 'Queued'), ('running', 'Running'), ('partial', 'Partial'), ('complete', 'Complete'), ('failed', 'Failed')], default='queued', max_length=10)),
                ('source', models.CharField(choices=[('live', 'Live check'), ('fixture', 'Sample data')], default='live', max_length=10)),
                ('trigger', models.CharField(default='manual', max_length=20)),
                ('score', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('coverage', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('score_version', models.CharField(blank=True, max_length=20)),
                ('error_code', models.CharField(blank=True, max_length=40)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('started_at', models.DateTimeField(blank=True, null=True)),
                ('finished_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='Observation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('control', models.CharField(max_length=60)),
                ('result', models.CharField(choices=[('pass', 'Pass'), ('fail', 'Needs attention'), ('unknown', 'Unknown'), ('not_applicable', 'Not applicable')], max_length=16)),
                ('severity', models.CharField(default='info', max_length=10)),
                ('reason', models.CharField(blank=True, max_length=60)),
                ('observed', models.JSONField(blank=True, default=dict)),
                ('source', models.CharField(default='live', max_length=10)),
                ('checked_at', models.DateTimeField(default=django.utils.timezone.now)),
            ],
            options={
                'ordering': ['control'],
            },
        ),
        migrations.RemoveConstraint(
            model_name='domain',
            name='unique_domain_per_owner',
        ),
        migrations.AddField(
            model_name='domain',
            name='dkim_selector',
            field=models.CharField(blank=True, max_length=63, verbose_name='DKIM selector'),
        ),
        migrations.AddField(
            model_name='domain',
            name='fixture_state',
            field=models.CharField(blank=True, max_length=20),
        ),
        migrations.AddField(
            model_name='domain',
            name='monitoring_enabled',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='domain',
            name='organization',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name='domains', to='organizations.organization'),
        ),
        migrations.AddField(
            model_name='domain',
            name='verification_checked_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='domain',
            name='verification_expires_at',
            field=models.DateTimeField(default=domains.models.challenge_expiry),
        ),
        migrations.AlterField(
            model_name='domain',
            name='owner',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='domains', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AlterField(
            model_name='domain',
            name='status',
            field=models.CharField(choices=[('pending', 'Pending verification'), ('verified', 'Verified'), ('lapsed', 'Verification lapsed')], default='pending', max_length=10),
        ),
        migrations.AddIndex(
            model_name='domain',
            index=models.Index(fields=['organization', 'status'], name='domains_dom_organiz_db666e_idx'),
        ),
        migrations.AddConstraint(
            model_name='domain',
            constraint=models.UniqueConstraint(fields=('organization', 'name'), name='unique_domain_per_organization'),
        ),
        migrations.AddField(
            model_name='checkrun',
            name='domain',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='runs', to='domains.domain'),
        ),
        migrations.AddField(
            model_name='checkrun',
            name='organization',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='check_runs', to='organizations.organization'),
        ),
        migrations.AddField(
            model_name='checkrun',
            name='requested_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL),
        ),
    ]
