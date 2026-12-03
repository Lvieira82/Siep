from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone

class Migration(migrations.Migration):
    dependencies = [("core", "0014_limites_por_turma_disciplina")]
    operations = [
        migrations.AlterField(
            model_name="usuario", name="perfil",
            field=models.CharField(choices=[("PROFESSOR", "Instrutor"), ("ALUNO", "Aluno"), ("GESTAO", "Coordenação")], default="PROFESSOR", max_length=20),
        ),
        migrations.CreateModel(
            name="Nota",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("avaliacao", models.CharField(max_length=120)),
                ("nota", models.DecimalField(max_digits=4, decimal_places=2)),
                ("data", models.DateField(default=django.utils.timezone.localdate)),
                ("observacao", models.TextField(blank=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("aluno", models.ForeignKey(limit_choices_to={"perfil": "ALUNO"}, on_delete=django.db.models.deletion.CASCADE, related_name="notas_recebidas", to="core.usuario")),
                ("professor", models.ForeignKey(limit_choices_to={"perfil": "PROFESSOR"}, on_delete=django.db.models.deletion.PROTECT, related_name="notas_lancadas", to="core.usuario")),
                ("turma", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="notas", to="core.turma")),
                ("disciplina", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="notas", to="core.disciplina")),
            ],
            options={"ordering": ["-data", "disciplina__nome", "avaliacao"]},
        ),
        migrations.AddConstraint(
            model_name="nota",
            constraint=models.UniqueConstraint(fields=("aluno", "turma", "disciplina", "avaliacao"), name="uniq_nota_aluno_turma_disciplina_avaliacao"),
        ),
    ]
