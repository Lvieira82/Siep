from django.db import migrations, models


def copiar_vinculos_legados(apps, schema_editor):
    Usuario = apps.get_model("core", "Usuario")
    for usuario in Usuario.objects.exclude(instituicao__isnull=True).iterator():
        usuario.instituicoes_acesso.add(usuario.instituicao_id)


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("core", "0017_unidades_iniciais")]
    operations = [
        migrations.AddField(
            model_name="usuario",
            name="instituicoes_acesso",
            field=models.ManyToManyField(blank=True, help_text="Instituições nas quais este usuário pode entrar. A instituição principal acima é mantida para compatibilidade.", related_name="usuarios_autorizados", to="core.instituicaoensino"),
        ),
        migrations.RunPython(copiar_vinculos_legados, migrations.RunPython.noop),
    ]
