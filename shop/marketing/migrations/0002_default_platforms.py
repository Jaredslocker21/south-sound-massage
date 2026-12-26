from django.db import migrations


def add_defaults(apps, schema_editor):
    Platform = apps.get_model('marketing', 'Platform')
    for name, kind in [('Facebook', 'social'), ('Instagram', 'social'), ('Email', 'email')]:
        Platform.objects.get_or_create(name=name, defaults={'kind': kind})


class Migration(migrations.Migration):
    dependencies = [('marketing', '0001_initial')]
    operations = [migrations.RunPython(add_defaults, reverse_code=migrations.RunPython.noop)]
