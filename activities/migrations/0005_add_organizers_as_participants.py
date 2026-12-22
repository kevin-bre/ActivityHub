from django.db import migrations


def add_organizers(apps, schema_editor):
    for activity in apps.get_model("activities", "Activity").objects.all():
        activity.participants.add(activity.organizer_id)


class Migration(migrations.Migration):

    dependencies = [
        ("activities", "0004_activity_participants"),
    ]

    operations = [
        migrations.RunPython(add_organizers, migrations.RunPython.noop),
    ]
