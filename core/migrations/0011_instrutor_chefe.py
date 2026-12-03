from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0010_confirmacao_agendamento"),
    ]

    operations = [
        migrations.CreateModel(
            name="InstrutorChefe",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nome", models.CharField(max_length=150)),
                ("email", models.EmailField(max_length=254)),
                ("matricula", models.CharField(blank=True, max_length=50)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
            ],
        ),
    ]
