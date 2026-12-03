from django.db import migrations


def criar_unidades_e_cursos(apps, schema_editor):
    Instituicao = apps.get_model("core", "InstituicaoEnsino")
    Curso = apps.get_model("core", "Curso")

    unidades = [
        ("IEP", "Instituto de Ensino e Pesquisa", "iep", [
            "Curso de Gestão", "Curso de Logística", "Curso Tático",
        ]),
        ("APM", "Academia de Polícia Militar", "apm", [
            "Curso de Formação de Oficiais", "Curso de Formação de Oficiais Auxiliares",
            "Curso de Aperfeiçoamento de Oficiais",
        ]),
        ("CPM", "Colégio da Polícia Militar", "cpm", [
            "8º Ano", "5º Ano", "1º Ano",
        ]),
        ("CFAP", "Centro de Formação e Aperfeiçoamento de Praças", "cfap", [
            "Curso de Formação de Soldados", "Curso de Formação de Sargentos",
        ]),
    ]
    for sigla, nome, slug, cursos in unidades:
        unidade, _ = Instituicao.objects.get_or_create(
            sigla=sigla,
            defaults={"nome": nome, "slug": slug},
        )
        for nome_curso in cursos:
            Curso.objects.get_or_create(instituicao=unidade, nome=nome_curso)


class Migration(migrations.Migration):
    dependencies = [("core", "0016_estrutura_multi_institucional")]
    operations = [migrations.RunPython(criar_unidades_e_cursos, migrations.RunPython.noop)]
