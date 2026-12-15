import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('domains', '0003_observation_connection_observation_domain_and_more'),
        ('integrations', '0001_initial'),
        ('organizations', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Finding',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('control', models.CharField(max_length=60)),
                ('fingerprint', models.CharField(max_length=160)),
                ('asset', models.CharField(max_length=253)),
                ('title_override', models.CharField(blank=True, max_length=200)),
                ('description_override', models.TextField(blank=True)),
                ('remediation_override', models.TextField(blank=True)),
                ('severity', models.CharField(default='medium', max_length=10)),
                ('status', models.CharField(choices=[('open', 'Open'), ('assigned', 'Assigned'), ('awaiting', 'Awaiting verification'), ('resolved', 'Resolved'), ('accepted', 'Accepted risk')], default='open', max_length=10)),
                ('source', models.CharField(choices=[('check', 'Domain check'), ('provider', 'Connected service'), ('imported', 'Imported')], default='check', max_length=10)),
                ('due_date', models.DateField(blank=True, null=True)),
                ('last_result', models.CharField(blank=True, max_length=16)),
                ('first_seen_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('last_seen_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('last_checked_at', models.DateTimeField(blank=True, null=True)),
                ('resolved_at', models.DateTimeField(blank=True, null=True)),
                ('reopened_count', models.PositiveSmallIntegerField(default=0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('assignee', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='assigned_findings', to=settings.AUTH_USER_MODEL)),
                ('connection', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='findings', to='integrations.providerconnection')),
                ('domain', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='findings', to='domains.domain')),
                ('first_observation', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='domains.observation')),
                ('latest_observation', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='domains.observation')),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='findings', to='organizations.organization')),
            ],
            options={
                'ordering': ['status', '-updated_at'],
            },
        ),
        migrations.CreateModel(
            name='FindingEvent',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('created', 'Detected'), ('assigned', 'Assigned'), ('marked_fixed', 'Marked as fixed'), ('recheck_requested', 'Recheck requested'), ('verified', 'Verified fixed by recheck'), ('recheck_failed', 'Recheck still failing'), ('inconclusive', 'Recheck inconclusive'), ('reopened', 'Reopened after regression'), ('exception_added', 'Risk accepted'), ('exception_ended', 'Risk acceptance ended'), ('closed', 'Closed manually'), ('comment', 'Comment')], max_length=20)),
                ('from_status', models.CharField(blank=True, max_length=10)),
                ('to_status', models.CharField(blank=True, max_length=10)),
                ('note', models.CharField(blank=True, max_length=500)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('actor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('finding', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='events', to='findings.finding')),
                ('observation', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='domains.observation')),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='+', to='organizations.organization')),
            ],
            options={
                'ordering': ['-created_at', '-pk'],
            },
        ),
        migrations.CreateModel(
            name='RiskException',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('reason', models.CharField(max_length=500, verbose_name='reason')),
                ('expires_at', models.DateTimeField(verbose_name='expires on')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('ended_at', models.DateTimeField(blank=True, null=True)),
                ('created_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('finding', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='exceptions', to='findings.finding')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='finding',
            index=models.Index(fields=['organization', 'status'], name='findings_fi_organiz_32eab9_idx'),
        ),
        migrations.AddIndex(
            model_name='finding',
            index=models.Index(fields=['organization', 'assignee'], name='findings_fi_organiz_0eeddd_idx'),
        ),
        migrations.AddConstraint(
            model_name='finding',
            constraint=models.UniqueConstraint(fields=('organization', 'fingerprint'), name='unique_finding_fingerprint'),
        ),
        migrations.AddIndex(
            model_name='findingevent',
            index=models.Index(fields=['organization', '-created_at'], name='findings_fi_organiz_9f785c_idx'),
        ),
    ]
