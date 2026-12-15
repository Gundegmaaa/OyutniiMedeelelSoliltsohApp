from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("add_post", "0006_lesson_course")]

    operations = [
        migrations.AddField(
            model_name="post",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.CreateModel(
            name="PrivateMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("sender_code", models.CharField(db_index=True, max_length=50)),
                ("recipient_code", models.CharField(db_index=True, max_length=50)),
                ("body", models.TextField(max_length=2000)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
            options={"ordering": ("created_at",)},
        ),
    ]
