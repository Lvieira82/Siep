from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_perfil_instrutor"),
    ]

    operations = [
        migrations.AddField(
            model_name="usuario",
            name="turmas",
            field=models.ManyToManyField(
                blank=True,
                related_name="instrutores_vinculados",
                to="core.turma",
            ),
        ),
    ]
