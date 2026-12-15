import django.db.models.deletion
import uuid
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
            name='Subscription',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('plan_code', models.CharField(max_length=20)),
                ('provider_id', models.CharField(max_length=64, unique=True)),
                ('status', models.CharField(choices=[('initiated', 'Waiting for payment'), ('trialing', 'Trial'), ('active', 'Active'), ('past_due', 'Payment overdue'), ('paused', 'Paused'), ('canceled', 'Canceled'), ('expired', 'Expired')], default='initiated', max_length=12)),
                ('synthetic', models.BooleanField(default=False)),
                ('live', models.BooleanField(default=False)),
                ('current_period_end', models.DateTimeField(blank=True, null=True)),
                ('cancel_at_period_end', models.BooleanField(default=False)),
                ('last_synced_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='subscriptions', to='organizations.organization')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='PaymentRecord',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('provider_id', models.CharField(max_length=64, unique=True)),
                ('status', models.CharField(max_length=20)),
                ('amount_halalas', models.PositiveIntegerField(default=0)),
                ('currency', models.CharField(default='SAR', max_length=3)),
                ('synthetic', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('organization', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='payments', to='organizations.organization')),
                ('subscription', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='payments', to='billing.subscription')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='CheckoutOrder',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('plan_code', models.CharField(max_length=20)),
                ('given_id', models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ('checkout_url', models.URLField(blank=True)),
                ('status', models.CharField(choices=[('created', 'Created'), ('redirected', 'Sent to payment page'), ('completed', 'Completed'), ('abandoned', 'Not completed'), ('failed', 'Failed')], default='created', max_length=12)),
                ('amount_halalas', models.PositiveIntegerField()),
                ('terms_version', models.CharField(max_length=40)),
                ('consented_at', models.DateTimeField()),
                ('error_code', models.CharField(blank=True, max_length=40)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('consented_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='checkout_orders', to='organizations.organization')),
                ('subscription', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='orders', to='billing.subscription')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='WebhookEvent',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('event_id', models.CharField(max_length=64, unique=True)),
                ('event_type', models.CharField(max_length=60)),
                ('live', models.BooleanField(default=False)),
                ('payload', models.JSONField(default=dict)),
                ('result', models.CharField(blank=True, choices=[('processed', 'Processed'), ('ignored', 'Ignored'), ('failed', 'Failed')], max_length=10)),
                ('detail', models.CharField(blank=True, max_length=200)),
                ('received_at', models.DateTimeField(auto_now_add=True)),
                ('processed_at', models.DateTimeField(blank=True, null=True)),
                ('organization', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='organizations.organization')),
            ],
            options={
                'ordering': ['-received_at'],
            },
        ),
        migrations.AddConstraint(
            model_name='subscription',
            constraint=models.UniqueConstraint(condition=models.Q(('status__in', ['initiated', 'trialing', 'active', 'past_due', 'paused'])), fields=('organization',), name='one_open_subscription_per_organization'),
        ),
    ]
