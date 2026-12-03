from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0009_formacao_academica"),
    ]

    operations = [
        migrations.CreateModel(
            name="ConfirmacaoAgendamento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("confirmado_em", models.DateTimeField(auto_now_add=True)),
                ("periodo", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="confirmacoes_agendamento", to="core.periodoqts")),
                ("professor", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="qts_confirmados", to="core.usuario")),
            ],
            options={"ordering": ["-confirmado_em"]},
        ),
        migrations.AddConstraint(
            model_name="confirmacaoagendamento",
            constraint=models.UniqueConstraint(fields=("professor", "periodo"), name="uniq_confirmacao_qts_professor_periodo"),
        ),
    ]
