from django.db import migrations


def refresh(apps, schema_editor):
    from apps.recommendation.scoring import compute_scores

    phones = apps.get_model("smartphones", "Smartphone").objects.using(
        schema_editor.connection.alias
    )
    for phone in phones.select_related("chipset").iterator(chunk_size=200):
        phones.filter(pk=phone.pk).update(**compute_scores(phone))


class Migration(migrations.Migration):
    dependencies = [("recommendation", "0001_personalization")]
    operations = [migrations.RunPython(refresh, migrations.RunPython.noop)]
