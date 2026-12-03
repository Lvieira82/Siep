from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_usuario_turma_disciplinas"),
    ]

    operations = [
        migrations.CreateModel(
            name="Disponibilidade",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("data", models.DateField()),
                ("observacao", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("PENDENTE", "Pendente"), ("ATENDIDA", "Atendida"), ("CANCELADA", "Cancelada")], default="PENDENTE", max_length=12)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atendido_em", models.DateTimeField(blank=True, null=True)),
                ("atendido_por", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="disponibilidades_atendidas", to="core.usuario")),
                ("disciplina", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.disciplina")),
                ("horario", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.horario")),
                ("professor", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="disponibilidades", to="core.usuario")),
                ("turma", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.turma")),
            ],
            options={"ordering": ["data", "horario__hora_inicio", "-criado_em"]},
        ),
    ]
