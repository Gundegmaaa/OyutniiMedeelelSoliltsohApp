from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("add_post", "0005_lessonschedule")]

    operations = [
        migrations.AddField(
            model_name="lessonschedule",
            name="course",
            field=models.PositiveSmallIntegerField(db_index=True, default=1),
        ),
    ]
