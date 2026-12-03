from django.db import migrations, models
import django.db.models.deletion
import re


def preencher_codigos(apps, schema_editor):
    Instituicao = apps.get_model('core', 'InstituicaoEnsino')
    Curso = apps.get_model('core', 'Curso')

    def base(texto):
        texto = re.sub(r'[^A-Z0-9]', '', (texto or '').upper())
        return (texto[:2] or 'XX').ljust(2, 'X')

    usados_inst = set()
    for inst in Instituicao.objects.all().order_by('id'):
        candidato = base(inst.sigla)
        if candidato in usados_inst:
            candidato = f'{(inst.id // 36) % 36:X}{inst.id % 36:X}'
        while candidato in usados_inst:
            candidato = f'{(inst.id + len(usados_inst)) % 36:X}{inst.id % 36:X}'
        inst.codigo = candidato
        inst.save(update_fields=['codigo'])
        usados_inst.add(candidato)

    for inst in Instituicao.objects.all():
        usados = set()
        for curso in Curso.objects.filter(instituicao_id=inst.id).order_by('id'):
            palavras = re.findall(r'[A-Z0-9]+', (curso.nome or '').upper())
            candidato = ''.join(p[0] for p in palavras[:2]) if len(palavras) > 1 else base(curso.nome)
            candidato = (candidato[:2] or 'CU').ljust(2, 'X')
            if candidato in usados:
                candidato = f'{(curso.id // 36) % 36:X}{curso.id % 36:X}'
            while candidato in usados:
                candidato = f'{(curso.id + len(usados)) % 36:X}{curso.id % 36:X}'
            curso.codigo = candidato
            curso.save(update_fields=['codigo'])
            usados.add(candidato)


class Migration(migrations.Migration):
    dependencies = [('core', '0019_cadastro_completo_aluno')]
    operations = [
        migrations.AddField(
            model_name='instituicaoensino', name='codigo',
            field=models.CharField(blank=True, help_text='Código alfanumérico de 2 caracteres usado na matrícula do aluno.', max_length=2),
        ),
        migrations.AddField(
            model_name='curso', name='codigo',
            field=models.CharField(blank=True, help_text='Código alfanumérico de 2 caracteres para identificar o curso/série na matrícula.', max_length=2),
        ),
        migrations.AddField(
            model_name='matriculaaluno', name='ano_ingresso',
            field=models.PositiveSmallIntegerField(blank=True, help_text='Ano em que o estudante ingressou na rede/instituição.', null=True),
        ),
        migrations.RunPython(preencher_codigos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='instituicaoensino', name='codigo',
            field=models.CharField(blank=True, help_text='Código alfanumérico de 2 caracteres usado na matrícula do aluno.', max_length=2, unique=True),
        ),
        migrations.AddConstraint(
            model_name='curso',
            constraint=models.UniqueConstraint(condition=~models.Q(codigo=''), fields=('instituicao', 'codigo'), name='uniq_codigo_curso_instituicao'),
        ),
    ]
