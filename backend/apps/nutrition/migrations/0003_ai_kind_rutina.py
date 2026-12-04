from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("nutrition", "0002_agua"),
    ]

    operations = [
        migrations.AlterField(
            model_name="airequest",
            name="kind",
            field=models.CharField(choices=[("photo", "Foto"), ("text", "Texto / voz"),
                                            ("rutina", "Rutina por voz (entrenador)")], max_length=6),
        ),
    ]
