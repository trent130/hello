from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ('payment', '0006_paymentintent_one_active_payment_intent_per_offer'),
    ]

    operations = [
        migrations.AddField(
            model_name='paymentintent',
            name='callback_expires_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name='paymentintent',
            constraint=models.UniqueConstraint(
                condition=~Q(('provider_reference', '')),
                fields=('provider_reference',),
                name='unique_payment_provider_reference',
            ),
        ),
    ]
