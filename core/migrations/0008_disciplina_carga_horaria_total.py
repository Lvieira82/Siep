# Generated for the total workload of each discipline.
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_periodo_flexivel"),
    ]

    operations = [
        migrations.AddField(
            model_name="disciplina",
            name="carga_horaria_total_minutos",
            field=models.PositiveIntegerField(
                default=0,
                verbose_name="Carga horária total (minutos)",
            ),
        ),
    ]
