from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('checkout', '0002_auto_20230212_1610')]

    operations = [
        migrations.AddField(
            model_name='order', name='payment_status',
            field=models.CharField(max_length=12, choices=[('legacy', 'Historical — not verified by new flow'),
                ('pending', 'Awaiting payment'), ('paid', 'Payment verified'),
                ('review', 'Manual review required')], default='legacy', db_index=True),
        ),
        migrations.AddField(model_name='order', name='payment_currency',
            field=models.CharField(max_length=3, blank=True, default='')),
        migrations.AddField(model_name='order', name='payment_review_reason',
            field=models.CharField(max_length=180, blank=True, default='')),
        migrations.AddField(model_name='order', name='save_delivery_info',
            field=models.BooleanField(default=False)),
        migrations.AddConstraint(model_name='order', constraint=models.UniqueConstraint(
            fields=['stripe_pid'], condition=~models.Q(stripe_pid='') & ~models.Q(payment_status='legacy'),
            name='checkout_unique_active_stripe_pid')),
        migrations.AlterField(model_name='orderlineitem', name='product',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='products.product')),
    ]
