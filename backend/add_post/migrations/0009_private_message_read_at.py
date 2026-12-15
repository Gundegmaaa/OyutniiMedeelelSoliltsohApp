from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("add_post", "0008_calendar_task_type")]

    operations = [
        migrations.AddField(
            model_name="privatemessage",
            name="read_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
    ]
