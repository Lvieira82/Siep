# Generated for QTS restrictive mode and authorized substitutions.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("core", "0012_max_aulas_seguidas")]

    operations = [
        migrations.AddField(
            model_name="periodoqts",
            name="modo",
            field=models.CharField(
                choices=[("LIVRE", "Modo Livre"), ("RESTRITIVO", "Modo Restritivo")],
                default="LIVRE", max_length=15,
            ),
        ),
        migrations.AddField(
            model_name="periodoqts",
            name="min_aulas_semana",
            field=models.PositiveIntegerField(
                default=0,
                help_text="Mínimo de aulas por semana para finalizar o QTS.",
            ),
        ),
        migrations.AddField(
            model_name="periodoqts",
            name="max_aulas_dia",
            field=models.PositiveIntegerField(blank=True, default=None, null=True),
        ),
        migrations.AddField(
            model_name="periodoqts",
            name="max_aulas_semana",
            field=models.PositiveIntegerField(blank=True, default=None, null=True),
        ),
        migrations.AddField(
            model_name="aula",
            name="excedente_autorizado",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="aula",
            name="substituida_de",
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="substituicoes", to="core.aula",
            ),
        ),
    ]
