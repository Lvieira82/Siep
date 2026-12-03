from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0006_alter_usuario_perfil"),
    ]

    operations = [
        migrations.AddField(
            model_name="periodoqts",
            name="tipo_periodo",
            field=models.CharField(
                choices=[
                    ("SEMANA", "Uma semana"),
                    ("QUINZENA", "Duas semanas"),
                    ("MES", "Um mês"),
                    ("PERSONALIZADO", "Datas personalizadas"),
                ],
                default="MES",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="periodoqts",
            name="abertura_preenchimento",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="periodoqts",
            name="fechamento_preenchimento",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
