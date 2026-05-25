from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tracker", "0003_file_change_event_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="technologies",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
