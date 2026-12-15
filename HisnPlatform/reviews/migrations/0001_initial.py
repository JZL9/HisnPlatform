import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('organizations', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ReviewCase',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('reference', models.CharField(blank=True, max_length=20)),
                ('kind', models.CharField(choices=[('email', 'Email'), ('invoice', 'Invoice or payment instruction')], default='email', max_length=10)),
                ('verdict', models.CharField(max_length=15)),
                ('score', models.PositiveSmallIntegerField(default=0)),
                ('signals', models.JSONField(default=list)),
                ('unknowns', models.JSONField(default=list)),
                ('payment_related', models.BooleanField(default=False)),
                ('vendor_domain', models.CharField(blank=True, max_length=253)),
                ('input_size_bytes', models.PositiveIntegerField(default=0)),
                ('status', models.CharField(choices=[('open', 'Open'), ('assigned', 'Assigned'), ('verifying', 'Being verified'), ('closed', 'Closed'), ('escalated', 'Escalated')], default='open', max_length=10)),
                ('verification_method', models.CharField(blank=True, choices=[('known_phone', 'Called a phone number we already had on file'), ('known_email', 'Emailed a known contact in a new message'), ('in_person', 'Confirmed in person'), ('portal', "Checked the supplier's official portal")], max_length=15)),
                ('outcome', models.CharField(blank=True, choices=[('legitimate', 'Confirmed legitimate through a known contact'), ('fraud', 'Confirmed fraudulent'), ('unable', 'Could not be confirmed')], max_length=12)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('closed_at', models.DateTimeField(blank=True, null=True)),
                ('assignee', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='assigned_reviews', to=settings.AUTH_USER_MODEL)),
                ('created_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='review_cases', to='organizations.organization')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='ReviewEvent',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(max_length=20)),
                ('note', models.CharField(blank=True, max_length=500)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('actor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('case', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='events', to='reviews.reviewcase')),
            ],
            options={
                'ordering': ['-created_at', '-pk'],
            },
        ),
        migrations.AddIndex(
            model_name='reviewcase',
            index=models.Index(fields=['organization', 'status'], name='reviews_rev_organiz_00fc90_idx'),
        ),
        migrations.AddIndex(
            model_name='reviewcase',
            index=models.Index(fields=['organization', 'created_at'], name='reviews_rev_organiz_98069e_idx'),
        ),
    ]
