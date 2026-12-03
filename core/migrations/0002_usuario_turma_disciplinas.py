from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="usuario",
            name="turma",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="professores",
                to="core.turma",
            ),
        ),
        migrations.AddField(
            model_name="usuario",
            name="disciplinas",
            field=models.ManyToManyField(
                blank=True,
                related_name="professores",
                to="core.disciplina",
            ),
        ),
    ]
