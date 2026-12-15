from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("add_post", "0007_private_messages_post_updated")]

    operations = [
        migrations.AlterField(
            model_name="calendarevent",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("exam", "Шалгалт"),
                    ("assignment", "Бие даалт"),
                    ("seminar", "Семинар"),
                    ("other", "Бусад"),
                    ("task", "Миний хийх зүйл"),
                ],
                max_length=16,
            ),
        ),
    ]
