# Generated for the instructor profile feature.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_disponibilidade"),
    ]
    operations = [
        migrations.CreateModel(
            name="PerfilInstrutor",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("foto", models.ImageField(blank=True, null=True, upload_to="perfis_instrutores/")),
                ("telefone", models.CharField(blank=True, max_length=30)),
                ("data_nascimento", models.DateField(blank=True, null=True)),
                ("endereco", models.CharField(blank=True, max_length=250)),
                ("formacao_academica", models.TextField(blank=True, help_text="Graduação, pós-graduação e outras formações.")),
                ("cursos_certificacoes", models.TextField(blank=True)),
                ("experiencia_profissional", models.TextField(blank=True)),
                ("outras_informacoes", models.TextField(blank=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("usuario", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="dados_perfil", to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
