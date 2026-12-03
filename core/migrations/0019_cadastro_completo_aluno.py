import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def migrar_alunos_existentes(apps, schema_editor):
    Usuario = apps.get_model("core", "Usuario")
    PerfilAluno = apps.get_model("core", "PerfilAluno")
    MatriculaAluno = apps.get_model("core", "MatriculaAluno")
    for aluno in Usuario.objects.filter(perfil="ALUNO").select_related("instituicao", "curso"):
        PerfilAluno.objects.get_or_create(usuario_id=aluno.pk)
        if aluno.instituicao_id and aluno.curso_id:
            numero = (aluno.matricula or f"LEGADO-{aluno.pk}")[:40]
            if MatriculaAluno.objects.filter(instituicao_id=aluno.instituicao_id, numero_matricula=numero).exists():
                numero = f"LEGADO-{aluno.pk}"
            MatriculaAluno.objects.get_or_create(
                instituicao_id=aluno.instituicao_id, numero_matricula=numero,
                defaults={"aluno_id": aluno.pk, "curso_id": aluno.curso_id,
                          "turma_id": aluno.turma_id, "modalidade": "REGULAR", "situacao": "ATIVA"},
            )


class Migration(migrations.Migration):
    dependencies = [("core", "0018_usuario_instituicoes_acesso")]
    operations = [
        migrations.CreateModel(
            name="PerfilAluno",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nome_social", models.CharField(blank=True, max_length=150)),
                ("cpf", models.CharField(blank=True, db_index=True, max_length=14)),
                ("rg", models.CharField(blank=True, max_length=30)),
                ("orgao_emissor_rg", models.CharField(blank=True, max_length=20)),
                ("data_nascimento", models.DateField(blank=True, null=True)),
                ("sexo", models.CharField(choices=[("F", "Feminino"), ("M", "Masculino"), ("NI", "Não informado")], default="NI", max_length=2)),
                ("nacionalidade", models.CharField(blank=True, default="Brasileira", max_length=60)),
                ("naturalidade", models.CharField(blank=True, max_length=120)),
                ("telefone", models.CharField(blank=True, max_length=30)),
                ("email_alternativo", models.EmailField(blank=True, max_length=254)),
                ("cep", models.CharField(blank=True, max_length=9)),
                ("logradouro", models.CharField(blank=True, max_length=180)),
                ("numero", models.CharField(blank=True, max_length=20)),
                ("complemento", models.CharField(blank=True, max_length=100)),
                ("bairro", models.CharField(blank=True, max_length=100)),
                ("municipio", models.CharField(blank=True, max_length=100)),
                ("uf", models.CharField(blank=True, max_length=2)),
                ("nome_mae", models.CharField(blank=True, max_length=150)),
                ("nome_pai", models.CharField(blank=True, max_length=150)),
                ("responsavel_nome", models.CharField(blank=True, max_length=150)),
                ("responsavel_parentesco", models.CharField(blank=True, max_length=50)),
                ("responsavel_cpf", models.CharField(blank=True, max_length=14)),
                ("responsavel_telefone", models.CharField(blank=True, max_length=30)),
                ("responsavel_email", models.EmailField(blank=True, max_length=254)),
                ("observacoes", models.TextField(blank=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("usuario", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="perfil_aluno", to="core.usuario")),
            ],
        ),
        migrations.CreateModel(
            name="MatriculaAluno",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("numero_matricula", models.CharField(max_length=40)),
                ("ano_letivo", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("modalidade", models.CharField(choices=[("REGULAR", "Ensino regular"), ("FORMACAO", "Formação militar"), ("APERFEICOAMENTO", "Aperfeiçoamento"), ("ESPECIALIZACAO", "Especialização"), ("CAPACITACAO", "Capacitação"), ("OUTRA", "Outra")], default="REGULAR", max_length=20)),
                ("situacao", models.CharField(choices=[("ATIVA", "Ativa"), ("CONCLUIDA", "Concluída"), ("TRANCADA", "Trancada"), ("TRANSFERIDA", "Transferida"), ("CANCELADA", "Cancelada")], default="ATIVA", max_length=15)),
                ("data_matricula", models.DateField(default=django.utils.timezone.localdate)),
                ("data_encerramento", models.DateField(blank=True, null=True)),
                ("observacoes", models.TextField(blank=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("aluno", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="matriculas_academicas", to="core.usuario")),
                ("curso", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="matriculas_alunos", to="core.curso")),
                ("instituicao", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="matriculas", to="core.instituicaoensino")),
                ("turma", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="matriculas_alunos", to="core.turma")),
            ],
            options={"ordering": ["-data_matricula", "aluno__nome"]},
        ),
        migrations.AddConstraint(
            model_name="matriculaaluno",
            constraint=models.UniqueConstraint(fields=("instituicao", "numero_matricula"), name="uniq_matricula_instituicao"),
        ),
        migrations.AddIndex(
            model_name="matriculaaluno",
            index=models.Index(fields=["instituicao", "curso", "situacao"], name="core_matric_instit_7b0a1c_idx"),
        ),
        migrations.AddIndex(
            model_name="matriculaaluno",
            index=models.Index(fields=["aluno", "situacao"], name="core_matric_aluno_i_49af22_idx"),
        ),
        migrations.RunPython(migrar_alunos_existentes, migrations.RunPython.noop),
    ]
