import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Cria ou redefine a conta da Coordenação quando explicitamente habilitado no deploy."

    def handle(self, *args, **options):
        if os.getenv("QTS_BOOTSTRAP_GESTAO", "").lower() != "true":
            raise CommandError("Rotina desabilitada. Defina QTS_BOOTSTRAP_GESTAO=true apenas para um deploy controlado.")

        email = os.getenv("QTS_BOOTSTRAP_GESTAO_EMAIL", "gestao@qts.local").strip().lower()
        password = os.getenv("QTS_BOOTSTRAP_GESTAO_PASSWORD", "")
        if not email or not password:
            raise CommandError("Defina QTS_BOOTSTRAP_GESTAO_EMAIL e QTS_BOOTSTRAP_GESTAO_PASSWORD nas variáveis de ambiente.")

        User = get_user_model()
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "nome": "Coordenação QTS",
                "perfil": "GESTAO",
                "ativo": True,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        user.nome = user.nome or "Coordenação QTS"
        user.perfil = "GESTAO"
        user.ativo = True
        user.is_staff = True
        user.is_superuser = True
        user.set_password(password)
        user.save()

        acao = "criada" if created else "atualizada"
        self.stdout.write(self.style.SUCCESS(f"Conta de Coordenação {acao}. A senha não foi exibida."))
