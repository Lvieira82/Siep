import logging

from django.conf import settings
from django.core.mail import send_mail
from .models import Notificacao

logger = logging.getLogger(__name__)


def notificar(usuario, assunto, mensagem):
    # A notificação interna é salva mesmo se o SMTP estiver indisponível.
    Notificacao.objects.create(usuario=usuario, assunto=assunto, mensagem=mensagem)
    try:
        enviados = send_mail(
            assunto,
            mensagem,
            settings.DEFAULT_FROM_EMAIL,
            [usuario.email],
            fail_silently=False,
        )
        if enviados != 1:
            logger.error(
                "O SMTP não confirmou o envio. usuario_id=%s assunto=%r enviados=%s",
                usuario.pk,
                assunto,
                enviados,
            )
        return enviados == 1
    except Exception:
        # Não esconder falhas de SMTP: elas ficam disponíveis nos logs do Render.
        logger.exception(
            "Falha no envio de e-mail. usuario_id=%s assunto=%r destinatario=%s",
            usuario.pk,
            assunto,
            usuario.email,
        )
        return False


def horas_confirmadas(professor, turma=None, disciplina=None):
    from .models import Aula
    qs = Aula.objects.filter(professor=professor, status="CONFIRMADA")
    if turma:
        qs = qs.filter(turma=turma)
    if disciplina:
        qs = qs.filter(disciplina=disciplina)
    return sum(a.minutos for a in qs) / 60


def horas_confirmadas_turma_disciplina(turma, disciplina):
    from .models import Aula
    qs = Aula.objects.filter(turma=turma, disciplina=disciplina, status="CONFIRMADA")
    return sum(a.minutos for a in qs) / 60
