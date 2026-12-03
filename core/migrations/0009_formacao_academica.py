from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0008_disciplina_carga_horaria_total"),
    ]

    operations = [
        migrations.CreateModel(
            name="FormacaoAcademica",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nivel", models.CharField(choices=[
                    ("ENSINO_MEDIO", "Ensino Médio"),
                    ("GRADUACAO", "Graduação"),
                    ("ESPECIALIZACAO", "Especialização"),
                    ("POS_GRADUACAO", "Pós-graduação"),
                    ("MESTRADO", "Mestrado"),
                    ("DOUTORADO", "Doutorado"),
                    ("POS_DOUTORADO", "Pós-doutorado"),
                ], max_length=30)),
                ("instituicao", models.CharField(max_length=200)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("perfil", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="formacoes", to="core.perfilinstrutor")),
            ],
            options={"ordering": ["id"]},
        ),
    ]
