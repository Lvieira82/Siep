from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0013_modo_restritivo_substituicoes"),
    ]

    operations = [
        migrations.AddField(
            model_name="cargaturmadisciplina",
            name="limite_aulas_dia",
            field=models.PositiveIntegerField(blank=True, default=2, null=True),
        ),
        migrations.AddField(
            model_name="cargaturmadisciplina",
            name="limite_aulas_semana",
            field=models.PositiveIntegerField(blank=True, default=4, null=True),
        ),
    ]
