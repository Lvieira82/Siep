from django.db import migrations, models
import django.db.models.deletion


def migrar_base_cfap(apps, schema_editor):
    Instituicao = apps.get_model("core", "InstituicaoEnsino")
    Curso = apps.get_model("core", "Curso")
    Usuario = apps.get_model("core", "Usuario")
    Turma = apps.get_model("core", "Turma")
    Disciplina = apps.get_model("core", "Disciplina")
    PeriodoQTS = apps.get_model("core", "PeriodoQTS")

    cfap, _ = Instituicao.objects.get_or_create(
        sigla="CFAP",
        defaults={
            "nome": "Centro de Formação e Aperfeiçoamento de Praças",
            "slug": "cfap",
            "descricao": "Unidade de ensino responsável pelos cursos de formação e aperfeiçoamento de praças.",
        },
    )
    curso, _ = Curso.objects.get_or_create(
        instituicao=cfap,
        nome="Curso atual do CFAP",
        defaults={"descricao": "Curso migrado automaticamente para preservar os dados já existentes."},
    )
    Usuario.objects.filter(instituicao__isnull=True).update(instituicao=cfap)
    Usuario.objects.filter(curso__isnull=True).update(curso=curso)
    Turma.objects.filter(curso__isnull=True).update(curso=curso)
    Disciplina.objects.filter(curso__isnull=True).update(curso=curso)
    PeriodoQTS.objects.filter(curso__isnull=True).update(curso=curso)


class Migration(migrations.Migration):
    # Esta migração inclui atualização de dados legados e criação de índices/FKs.
    # No PostgreSQL, manter tudo em uma única transação pode bloquear DDL com
    # 'pending trigger events'. Cada operação será confirmada separadamente.
    atomic = False

    dependencies = [("core", "0015_aluno_notas")]

    operations = [
        migrations.CreateModel(
            name="InstituicaoEnsino",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nome", models.CharField(max_length=160, unique=True)),
                ("sigla", models.CharField(max_length=20, unique=True)),
                ("slug", models.SlugField(max_length=40, unique=True)),
                ("descricao", models.CharField(blank=True, max_length=250)),
                ("ativa", models.BooleanField(default=True)),
                ("logo", models.ImageField(blank=True, null=True, upload_to="instituicoes/")),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["nome"], "verbose_name": "instituição de ensino", "verbose_name_plural": "instituições de ensino"},
        ),
        migrations.CreateModel(
            name="Curso",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nome", models.CharField(max_length=180)),
                ("descricao", models.TextField(blank=True)),
                ("ativo", models.BooleanField(default=True)),
                ("data_inicio", models.DateField(blank=True, null=True)),
                ("data_fim", models.DateField(blank=True, null=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("instituicao", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cursos", to="core.instituicaoensino")),
            ],
            options={"ordering": ["nome"]},
        ),
        migrations.AddField(model_name="usuario", name="instituicao", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="usuarios", to="core.instituicaoensino")),
        migrations.AddField(model_name="usuario", name="curso", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="usuarios", to="core.curso")),
        migrations.AddField(model_name="turma", name="curso", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="turmas", to="core.curso")),
        migrations.AlterField(model_name="turma", name="nome", field=models.CharField(max_length=100)),
        migrations.AddField(model_name="disciplina", name="curso", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="disciplinas", to="core.curso")),
        migrations.AddField(model_name="periodoqts", name="curso", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="periodos_qts", to="core.curso")),
        migrations.RunPython(migrar_base_cfap, migrations.RunPython.noop),
        migrations.AddConstraint(model_name="curso", constraint=models.UniqueConstraint(fields=("instituicao", "nome"), name="uniq_curso_por_instituicao")),
        migrations.AddConstraint(model_name="turma", constraint=models.UniqueConstraint(fields=("curso", "nome"), name="uniq_turma_nome_curso")),
    ]
