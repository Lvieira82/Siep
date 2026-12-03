import secrets
import string
import logging
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.conf import settings
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import LoginForm, ProfessorForm, TurmaForm, DisciplinaForm, CargaTurmaDisciplinaForm, DisponibilidadeForm, CadastroAlunoForm
from .models import *
from .services import notificar, horas_confirmadas, horas_confirmadas_turma_disciplina

logger = logging.getLogger(__name__)


def _curso_ativo(request):
    """Retorna somente o curso selecionado dentro da instituição ativa na sessão."""
    instituicao_id = request.session.get("qts_instituicao_id") or request.user.instituicao_id
    curso_id = request.session.get("qts_curso_id")
    if not instituicao_id:
        return None
    cursos = Curso.objects.filter(instituicao_id=instituicao_id, ativo=True)
    if curso_id:
        cursos = cursos.filter(id=curso_id)
    if request.user.perfil == "GESTAO":
        return cursos.first()
    cursos_permitidos = set(request.user.turmas.filter(ativa=True).values_list("curso_id", flat=True))
    if request.user.curso_id:
        cursos_permitidos.add(request.user.curso_id)
    return cursos.filter(id__in=cursos_permitidos).first()


def _nome_feriado(data_feriado):
    """Retorna feriados nacionais e estaduais da Bahia para a data informada."""
    try:
        import holidays
        calendario = holidays.country_holidays("BR", subdiv="BA", years=[data_feriado.year])
        return calendario.get(data_feriado)
    except Exception:
        logger.exception("Não foi possível consultar o calendário de feriados.")
        return None



def _validar_limites_restritivos(professor, periodo, data_aula, turma, disciplina, excluir_aula_id=None):
    """
    Aplica os limites à associação TURMA + DISCIPLINA.
    O total considera todos os instrutores, nunca apenas o professor que está marcando.
    Os horários servem somente para identificar a vaga; não interferem na contagem.
    """
    if not periodo or periodo.modo != "RESTRITIVO":
        return None

    aulas = Aula.objects.filter(
        turma=turma,
        disciplina=disciplina,
        data__range=(periodo.inicio, periodo.fim),
        status__in=["MARCADA", "CONFIRMADA"],
    )
    if excluir_aula_id:
        aulas = aulas.exclude(id=excluir_aula_id)

    do_dia = aulas.filter(data=data_aula).count()
    inicio_semana = data_aula - timedelta(days=data_aula.weekday())
    fim_semana = inicio_semana + timedelta(days=6)
    da_semana = aulas.filter(data__range=(inicio_semana, fim_semana)).count()

    # Cada associação turma/disciplina possui limites próprios definidos pela Gestão.
    carga = CargaTurmaDisciplina.objects.filter(turma=turma, disciplina=disciplina).first()
    if not carga:
        return None
    limite_dia = carga.limite_aulas_dia
    limite_semana = carga.limite_aulas_semana
    if limite_dia is not None and do_dia >= limite_dia:
        return (
            f"Limite de {limite_dia} aulas por dia atingido para "
            f"{disciplina.nome} na turma {turma.nome}. A Coordenação pode autorizar excedente."
        )
    if limite_semana is not None and da_semana >= limite_semana:
        return (
            f"Limite de {limite_semana} aulas por semana atingido para "
            f"{disciplina.nome} na turma {turma.nome}. A Coordenação pode autorizar excedente."
        )
    return None


def _validar_minimo_qts(professor, periodo):
    """
    Confere o mínimo semanal separadamente para cada combinação de turma e disciplina
    atribuída ao instrutor. Não soma disciplinas ou turmas diferentes.
    """
    if not periodo or periodo.modo != "RESTRITIVO" or not periodo.min_aulas_semana:
        return None

    turmas = Turma.objects.filter(
        ativa=True
    ).filter(
        Q(instrutores_vinculados=professor) | Q(professores=professor)
    ).distinct()
    disciplinas = professor.disciplinas.filter(ativa=True)
    associacoes = CargaTurmaDisciplina.objects.filter(
        turma__in=turmas, disciplina__in=disciplinas
    ).select_related("turma", "disciplina")

    semana = periodo.inicio - timedelta(days=periodo.inicio.weekday())
    while semana <= periodo.fim:
        inicio = max(semana, periodo.inicio)
        fim = min(semana + timedelta(days=6), periodo.fim)
        for carga in associacoes:
            quantidade = Aula.objects.filter(
                turma=carga.turma, disciplina=carga.disciplina,
                data__range=(inicio, fim),
                status__in=["MARCADA", "CONFIRMADA"],
            ).count()
            if quantidade < periodo.min_aulas_semana:
                return (
                    f"Faltam aulas de {carga.disciplina.nome} na turma {carga.turma.nome}: "
                    f"mínimo de {periodo.min_aulas_semana} por semana; foram registradas {quantidade} "
                    f"na semana iniciada em {inicio:%d/%m/%Y}."
                )
        semana += timedelta(days=7)
    return None


def entrada(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    instituicoes = InstituicaoEnsino.objects.filter(ativa=True).prefetch_related("cursos")
    return render(request, "entrada.html", {"instituicoes": instituicoes})


def cursos_instituicao(request, slug):
    """Após autenticação, mostra somente os cursos aos quais o usuário tem acesso."""
    if not request.user.is_authenticated:
        return redirect("entrada")
    instituicao = get_object_or_404(InstituicaoEnsino, slug=slug, ativa=True)
    tem_acesso = request.user.is_superuser or request.user.instituicoes_acesso.filter(pk=instituicao.pk).exists() or request.user.instituicao_id == instituicao.id
    if not tem_acesso:
        messages.error(request, "Você não possui acesso a esta unidade de ensino.")
        return redirect("entrada")

    # Mantém a instituição escolhida como contexto para o cadastro de cursos.
    request.session["qts_instituicao_id"] = instituicao.id

    if request.user.perfil == "GESTAO":
        cursos = instituicao.cursos.filter(ativo=True)
    else:
        # Além do curso principal, considera cursos das turmas vinculadas ao usuário.
        cursos_ids = request.user.turmas.filter(ativa=True).values_list("curso_id", flat=True)
        cursos = Curso.objects.filter(
            Q(id=request.user.curso_id) | Q(id__in=cursos_ids),
            instituicao=instituicao, ativo=True,
        ).distinct()

    logo_estatica = {
        "CFAP": "logos/cfap.png",
        "APM": "logos/logo_apm.png",
        "CPM": "logos/logo_cpm.png",
        "IEP": "logos/logo_iep.png",
    }.get(instituicao.sigla.upper(), "")
    return render(request, "cursos_instituicao.html", {
        "instituicao": instituicao,
        "cursos": cursos,
        "logo_estatica": logo_estatica,
    })


@login_required
def selecionar_curso(request, curso_id):
    curso = get_object_or_404(
        Curso.objects.select_related("instituicao"),
        id=curso_id, ativo=True, instituicao__ativa=True,
    )
    tem_acesso = request.user.is_superuser or request.user.instituicoes_acesso.filter(pk=curso.instituicao_id).exists() or request.user.instituicao_id == curso.instituicao_id
    permitido = (
        tem_acesso
        and (
            request.user.perfil == "GESTAO"
            or request.user.curso_id == curso.id
            or request.user.turmas.filter(ativa=True, curso=curso).exists()
        )
    )
    if not permitido:
        messages.error(request, "Seu usuário não possui acesso a esse curso.")
        return redirect("cursos_instituicao", slug=request.user.instituicao.slug if request.user.instituicao_id else curso.instituicao.slug)

    request.session["qts_instituicao_id"] = curso.instituicao_id
    request.session["qts_curso_id"] = curso.id
    return redirect("dashboard")


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def gerenciar_cursos(request):
    instituicao_id = request.session.get("qts_instituicao_id") or request.user.instituicao_id
    instituicao = InstituicaoEnsino.objects.filter(id=instituicao_id, ativa=True).first()
    if instituicao and not (request.user.is_superuser or request.user.instituicoes_acesso.filter(pk=instituicao.pk).exists() or request.user.instituicao_id == instituicao.pk):
        instituicao = None
    if not instituicao:
        messages.error(request, "O usuário de Gestão precisa estar vinculado a uma instituição de ensino.")
        return redirect("gestao_dashboard")
    if request.method == "POST":
        nome = " ".join(request.POST.get("nome", "").split())
        descricao = request.POST.get("descricao", "").strip()
        if not nome:
            messages.error(request, "Informe o nome do curso.")
        else:
            curso, criado = Curso.objects.get_or_create(
                instituicao=instituicao, nome=nome,
                defaults={"descricao": descricao},
            )
            if not criado:
                curso.descricao = descricao
                curso.ativo = True
                curso.save(update_fields=["descricao", "ativo"])
            messages.success(request, f"Curso {nome} cadastrado/atualizado na instituição {instituicao.sigla}.")
            return redirect("gerenciar_cursos")
    cursos = instituicao.cursos.all()
    return render(request, "gestao_cursos.html", {"instituicao": instituicao, "cursos": cursos})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("cursos_instituicao", slug=request.user.instituicao.slug) if request.user.instituicao_id else redirect("dashboard")

    # A instituição e o perfil são escolhidos antes da autenticação; o curso,
    # somente depois do login, conforme as permissões reais do usuário.
    slug = request.GET.get("instituicao") or request.POST.get("instituicao") or ""
    perfil = request.GET.get("perfil") or request.POST.get("perfil") or ""
    if perfil not in ("GESTAO", "ALUNO", "PROFESSOR"):
        perfil = ""
    instituicao_escolhida = InstituicaoEnsino.objects.filter(slug=slug, ativa=True).first() if slug else None
    if instituicao_escolhida:
        request.session["qts_instituicao_id"] = instituicao_escolhida.id
    if perfil:
        request.session["qts_perfil_escolhido"] = perfil

    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = authenticate(
            request,
            username=form.cleaned_data["email"],
            password=form.cleaned_data["senha"],
        )
        if user and user.ativo:
            instituicao_usuario_id = user.instituicao_id or (user.curso.instituicao_id if user.curso_id else None)
            instituicao_id = instituicao_escolhida.id if instituicao_escolhida else instituicao_usuario_id
            tem_acesso_instituicao = bool(instituicao_id and (user.is_superuser or user.instituicoes_acesso.filter(pk=instituicao_id).exists() or user.instituicao_id == instituicao_id))
            perfil_escolhido = request.session.get("qts_perfil_escolhido")

            if perfil_escolhido and user.perfil != perfil_escolhido:
                messages.error(request, "O perfil escolhido não corresponde ao seu cadastro. Selecione o perfil correto.")
            elif not instituicao_id or not tem_acesso_instituicao:
                messages.error(request, "Seu usuário não possui acesso à instituição selecionada.")
            elif user.perfil != "GESTAO" and not (
                user.curso_id or user.turmas.filter(ativa=True).exists()
            ):
                messages.error(request, "Seu cadastro ainda não está vinculado a um curso ou turma. Solicite ajuste à Coordenação.")
            else:
                login(request, user)
                request.session["qts_instituicao_id"] = instituicao_id
                request.session.pop("qts_curso_id", None)
                instituicao = InstituicaoEnsino.objects.get(id=instituicao_id)
                return redirect("cursos_instituicao", slug=instituicao.slug)
        else:
            messages.error(request, "E-mail ou senha inválidos.")

    logo_estatica = {
        "CFAP": "logos/cfap.png",
        "APM": "logos/logo_apm.png",
        "CPM": "logos/logo_cpm.png",
        "IEP": "logos/logo_iep.png",
    }.get(instituicao_escolhida.sigla.upper(), "") if instituicao_escolhida else ""
    return render(request, "login.html", {
        "form": form,
        "instituicao": instituicao_escolhida,
        "logo_estatica": logo_estatica,
        "perfil_escolhido": perfil,
    })


def dashboard(request):
    if not request.user.is_authenticated:
        return redirect("entrada")
    curso_id = request.session.get("qts_curso_id")
    curso = Curso.objects.filter(id=curso_id, instituicao_id=request.session.get("qts_instituicao_id") or request.user.instituicao_id, ativo=True).first() if curso_id else None
    if request.user.perfil == "GESTAO":
        if not curso:
            messages.info(request, "Selecione um curso da instituição para acessar a gestão acadêmica.")
            instituicao_id = request.session.get("qts_instituicao_id") or request.user.instituicao_id
            instituicao = InstituicaoEnsino.objects.filter(id=instituicao_id, ativa=True).first()
            if instituicao:
                return redirect("cursos_instituicao", slug=instituicao.slug)
            return redirect("entrada")
        return redirect("gestao_dashboard")
    cursos_permitidos = set(request.user.turmas.filter(ativa=True).values_list("curso_id", flat=True))
    if request.user.curso_id:
        cursos_permitidos.add(request.user.curso_id)
    if not curso or curso.id not in cursos_permitidos:
        messages.error(request, "Seu acesso não está associado ao curso selecionado.")
        return redirect("entrada")
    return redirect("aluno_portal" if request.user.perfil == "ALUNO" else "professor_qts")


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def professor_qts(request):
    from datetime import timedelta

    curso = _curso_ativo(request)
    periodo = PeriodoQTS.objects.filter(ativo=True, curso=curso).order_by("-id").first()
    agendamento_confirmado = bool(periodo and ConfirmacaoAgendamento.objects.filter(professor=request.user, periodo=periodo).exists())
    aula_confirmada_gestao = bool(
        periodo and Aula.objects.filter(
            professor=request.user,
            status="CONFIRMADA",
            data__range=(periodo.inicio, periodo.fim),
        ).exists()
    )
    # Considera as turmas M2M atribuídas pela Gestão e mantém compatibilidade
    # com o campo antigo "turma" para cadastros existentes.
    turmas_vinculadas = Turma.objects.filter(
        ativa=True, curso=curso
    ).filter(
        Q(instrutores_vinculados=request.user) | Q(professores=request.user)
    ).distinct().order_by("nome")
    turmas = Turma.objects.filter(ativa=True, curso=curso).order_by("nome")
    turma_param = request.GET.get("turma")
    erro_turma = ""
    turma_selecionada = None

    if turma_param:
        try:
            turma_escolhida = turmas_vinculadas.get(id=int(turma_param))
            turma_selecionada = turma_escolhida
        except (ValueError, Turma.DoesNotExist):
            erro_turma = "Esta turma não está vinculada ao seu cadastro. Selecione uma turma atribuída pela Gestão."
    else:
        turma_selecionada = turmas_vinculadas.filter(id=request.user.turma_id).first() if request.user.turma_id else None
        if not turma_selecionada:
            turma_selecionada = turmas_vinculadas.first()
    if turma_selecionada:
        disciplinas = request.user.disciplinas.filter(
            ativa=True,
            cargaturmadisciplina__turma=turma_selecionada,
        ).distinct().order_by("nome")
    else:
        disciplinas = Disciplina.objects.none()

    disciplina_id = request.GET.get("disciplina")
    if disciplinas.count() == 1:
        disciplina_selecionada = disciplinas.first()
    else:
        disciplina_selecionada = disciplinas.filter(id=disciplina_id).first() if disciplina_id else None

    semana_param = request.GET.get("semana")
    try:
        data_referencia = date.fromisoformat(semana_param) if semana_param else timezone.localdate()
    except ValueError:
        data_referencia = timezone.localdate()

    semana_inicio = data_referencia - timedelta(days=data_referencia.weekday())
    semana_fim = semana_inicio + timedelta(days=4)
    dias_semana = [semana_inicio + timedelta(days=i) for i in range(5)]

    horarios = Horario.objects.filter(ativo=True).order_by("hora_inicio", "hora_fim", "dia_semana")
    blocos = []
    vistos = set()
    for h in horarios:
        chave = (h.hora_inicio, h.hora_fim)
        if chave not in vistos:
            vistos.add(chave)
            blocos.append(chave)
    blocos.sort()

    aulas_map = {}
    if turma_selecionada and disciplina_selecionada:
        qs = Aula.objects.filter(
            turma=turma_selecionada,
            data__range=(semana_inicio, semana_fim),
        ).exclude(status="EXCLUIDA").select_related("disciplina", "professor", "horario")
        for aula in qs:
            aulas_map[(aula.data, aula.horario.dia_semana, aula.horario.hora_inicio, aula.horario.hora_fim)] = aula

    grade = []
    for inicio, fim in blocos:
        cells = []
        for dia in dias_semana:
            horario = horarios.filter(
                dia_semana=dia.weekday(),
                hora_inicio=inicio,
                hora_fim=fim,
            ).first()
            aula = aulas_map.get((dia, dia.weekday(), inicio, fim))
            feriado = _nome_feriado(dia)
            cells.append({
                "data": dia,
                "horario": horario,
                "aula": aula,
                "feriado": feriado,
                "fora_periodo": bool(periodo and not (periodo.inicio <= dia <= periodo.fim)),
                "disponivel": bool(horario and not aula and not feriado and periodo and periodo.inicio <= dia <= periodo.fim),
            })
        grade.append({"inicio": inicio, "fim": fim, "cells": cells})

    aulas_professor = Aula.objects.filter(
        professor=request.user,
        status="CONFIRMADA",
    ).select_related("turma", "disciplina")
    total_confirmadas = sum(a.minutos for a in aulas_professor) / 60

    resumo_horas = []
    if turma_selecionada:
        cargas = CargaTurmaDisciplina.objects.filter(
            turma=turma_selecionada,
            disciplina__in=disciplinas,
        ).select_related("turma", "disciplina").order_by("disciplina__nome")
        for carga in cargas:
            confirmadas = horas_confirmadas(request.user, carga.turma, carga.disciplina)
            resumo_horas.append((carga, confirmadas, max(0, carga.horas_previstas - confirmadas)))

    disponibilidade_form = DisponibilidadeForm()
    todas_minhas_disponibilidades = Disponibilidade.objects.filter(
        professor=request.user
    )
    quantidade_disponibilidades_pendentes = todas_minhas_disponibilidades.filter(
        status="PENDENTE"
    ).count()
    quantidade_disponibilidades_total = todas_minhas_disponibilidades.count()
    minhas_disponibilidades = todas_minhas_disponibilidades.select_related(
        "horario", "disciplina", "turma"
    ).order_by("-criado_em")[:10]

    return render(request, "professor_qts.html", {
        "periodo": periodo,
        "modo_restritivo": bool(periodo and periodo.modo == "RESTRITIVO"),
        "minimo_semana": periodo.min_aulas_semana if periodo else 0,
        "agendamento_confirmado": agendamento_confirmado,
        "aula_confirmada_gestao": aula_confirmada_gestao,
        "disponibilidade_form": disponibilidade_form,
        "minhas_disponibilidades": minhas_disponibilidades,
        "quantidade_disponibilidades_pendentes": quantidade_disponibilidades_pendentes,
        "quantidade_disponibilidades_total": quantidade_disponibilidades_total,
        "turmas": turmas_vinculadas,
        "turma_selecionada": turma_selecionada,
        "erro_turma": erro_turma,
        "disciplinas": disciplinas,
        "disciplina_selecionada": disciplina_selecionada,
        "semana_inicio": semana_inicio,
        "semana_fim": semana_fim,
        "semana_anterior": semana_inicio - timedelta(days=7),
        "semana_proxima": semana_inicio + timedelta(days=7),
        "today": timezone.localdate(),
        "dias_semana": dias_semana,
        "grade": grade,
        "resumo_horas": resumo_horas,
        "total_confirmadas": total_confirmadas,
        "feriados_semana": [(dia, _nome_feriado(dia)) for dia in dias_semana if _nome_feriado(dia)],
    })


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def confirmar_agendamento(request):
    if request.method != "POST":
        return redirect("professor_qts")
    periodo = PeriodoQTS.objects.filter(ativo=True, curso=_curso_ativo(request)).order_by("-id").first()
    if not periodo or not periodo.aberto():
        messages.error(request, "O período de preenchimento está fechado.")
        return redirect("professor_qts")
    if Aula.objects.filter(professor=request.user, status="CONFIRMADA", data__range=(periodo.inicio, periodo.fim)).exists():
        messages.error(request, "A Coordenação já confirmou pelo menos uma aula. O agendamento não pode mais ser alterado.")
        return redirect("professor_qts")
    erro_minimo = _validar_minimo_qts(request.user, periodo)
    if erro_minimo:
        messages.error(request, erro_minimo)
        return redirect("professor_qts")
    ConfirmacaoAgendamento.objects.get_or_create(professor=request.user, periodo=periodo)
    messages.success(request, "Agendamento confirmado. Você poderá reabri-lo enquanto a Gestão ainda não confirmar nenhuma aula.")
    return redirect("professor_qts")


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def reabrir_agendamento(request):
    if request.method != "POST":
        return redirect("professor_qts")
    periodo = PeriodoQTS.objects.filter(ativo=True, curso=request.user.curso).order_by("-id").first()
    if not periodo or not periodo.aberto():
        messages.error(request, "O período de preenchimento está fechado.")
    elif Aula.objects.filter(professor=request.user, status="CONFIRMADA", data__range=(periodo.inicio, periodo.fim)).exists():
        messages.error(request, "A Coordenação já confirmou uma aula. Não é mais possível reabrir o agendamento.")
    else:
        ConfirmacaoAgendamento.objects.filter(professor=request.user, periodo=periodo).delete()
        messages.success(request, "Agendamento reaberto. Você já pode alterar suas marcações.")
    return redirect("professor_qts")


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def excluir_agendamento(request):
    if request.method != "POST":
        return redirect("professor_qts")
    periodo = PeriodoQTS.objects.filter(ativo=True, curso=request.user.curso).order_by("-id").first()
    if not periodo or not periodo.aberto():
        messages.error(request, "O período de preenchimento está fechado.")
    elif Aula.objects.filter(professor=request.user, status="CONFIRMADA", data__range=(periodo.inicio, periodo.fim)).exists():
        messages.error(request, "A Coordenação já confirmou uma aula. Não é possível excluir o agendamento.")
    else:
        Aula.objects.filter(
            professor=request.user,
            status="MARCADA",
            data__range=(periodo.inicio, periodo.fim),
        ).update(status="EXCLUIDA")
        ConfirmacaoAgendamento.objects.filter(professor=request.user, periodo=periodo).delete()
        messages.success(request, "Todas as marcações pendentes foram excluídas. Os horários estão livres novamente.")
    return redirect("professor_qts")


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def marcar_aula(request):
    if request.method != "POST":
        return JsonResponse({"erro": "Método inválido"}, status=405)
    periodo = PeriodoQTS.objects.filter(ativo=True, curso=request.user.curso).order_by("-id").first()
    if not periodo or not periodo.aberto():
        return JsonResponse({"erro": "Período de preenchimento fechado."}, status=400)
    if Aula.objects.filter(professor=request.user, status="CONFIRMADA", data__range=(periodo.inicio, periodo.fim)).exists():
        return JsonResponse({"erro": "A Coordenação já confirmou uma aula. Seu agendamento não pode mais ser alterado."}, status=400)
    if ConfirmacaoAgendamento.objects.filter(professor=request.user, periodo=periodo).exists():
        return JsonResponse({"erro": "Seu agendamento está confirmado. Use Reabrir agendamento antes de alterar as marcações."}, status=400)
    turma_id = request.POST.get("turma")
    turmas_autorizadas = Turma.objects.filter(ativa=True, curso=request.user.curso).filter(
        Q(instrutores_vinculados=request.user) | Q(professores=request.user)
    ).distinct()
    if not turma_id:
        turma_id = request.user.turma_id
    turma = turmas_autorizadas.filter(id=turma_id).first()
    if not turma:
        return JsonResponse({"erro": "Selecione uma turma vinculada ao seu cadastro."}, status=400)

    disciplina = get_object_or_404(
        Disciplina,
        id=request.POST.get("disciplina"),
        ativa=True,
        curso=request.user.curso,
        professores=request.user,
    )
    horario = get_object_or_404(Horario, id=request.POST.get("horario"), ativo=True)
    data = request.POST.get("data")

    if not CargaTurmaDisciplina.objects.filter(turma=turma, disciplina=disciplina).exists():
        return JsonResponse({"erro": f"A disciplina {disciplina.nome} não está vinculada à turma {turma.nome}. A Gestão precisa cadastrar essa associação."}, status=400)

    try:
        data_obj = date.fromisoformat(data)
    except (TypeError, ValueError):
        return JsonResponse({"erro": "Data inválida."}, status=400)

    if not (periodo.inicio <= data_obj <= periodo.fim):
        return JsonResponse({"erro": "A data escolhida está fora do período do QTS."}, status=400)
    feriado = _nome_feriado(data_obj)
    if feriado:
        return JsonResponse({"erro": f"Não é permitido marcar aula em feriado: {feriado}."}, status=400)

    # O horário precisa corresponder ao dia da semana escolhido.
    # Python: segunda=0 ... sexta=4.
    if data_obj.weekday() != horario.dia_semana:
        return JsonResponse({
            "erro": f"O horário selecionado pertence a {horario.get_dia_semana_display()}. Escolha uma data de {horario.get_dia_semana_display()}."
        }, status=400)

    conflito_instrutor = Aula.objects.filter(
        professor=request.user, data=data_obj, horario=horario,
        status__in=["MARCADA", "CONFIRMADA"],
    ).exists()
    if conflito_instrutor:
        return JsonResponse({"erro": "Você já possui uma aula em outra turma neste mesmo horário."}, status=400)

    if not CargaTurmaDisciplina.objects.filter(turma=turma, disciplina=disciplina).exists():
        return JsonResponse({"erro": "Disciplina não cadastrada para esta turma."}, status=400)

    if periodo.modo == "RESTRITIVO":
        erro_limite = _validar_limites_restritivos(request.user, periodo, data_obj, turma, disciplina)
        if erro_limite:
            return JsonResponse({"erro": erro_limite}, status=400)
    else:
        # Preserva a regra anterior do Modo Livre.
        limite = periodo.max_aulas_seguidas
        if limite is not None:
            aulas_do_dia = list(Aula.objects.filter(
                professor=request.user, turma=turma, data=data_obj,
                status__in=["MARCADA", "CONFIRMADA"],
            ).select_related("horario"))
            if len(aulas_do_dia) >= limite:
                return JsonResponse({"erro": f"O limite configurado é de {limite} aula(s) por dia nesta turma."}, status=400)
            intervalos = [(a.horario.hora_inicio, a.horario.hora_fim) for a in aulas_do_dia]
            intervalos.append((horario.hora_inicio, horario.hora_fim))
            intervalos.sort(key=lambda item: (item[0], item[1]))
            sequencia_atual = maior_sequencia = 1
            fim_anterior = None
            for inicio_intervalo, fim_intervalo in intervalos:
                sequencia_atual = sequencia_atual + 1 if fim_anterior == inicio_intervalo else 1
                maior_sequencia = max(maior_sequencia, sequencia_atual)
                fim_anterior = fim_intervalo
            if maior_sequencia > limite:
                return JsonResponse({
                    "erro": f"O limite configurado é de {limite} aulas seguidas por dia nesta turma ({turma.nome})."
                }, status=400)

    try:
        aula = Aula.objects.create(
            turma=turma,
            disciplina=disciplina,
            professor=request.user,
            horario=horario,
            data=data_obj,
        )
    except IntegrityError:
        return JsonResponse({"erro": "Este horário já está ocupado para esta turma e data."}, status=400)
    return JsonResponse({"ok": True, "aula_id": aula.id})


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def desmarcar_aula(request, aula_id):
    aula = get_object_or_404(Aula, id=aula_id, professor=request.user, turma__curso=request.user.curso)
    periodo = PeriodoQTS.objects.filter(ativo=True, curso=request.user.curso).order_by("-id").first()
    if not periodo or not periodo.aberto():
        messages.error(request, "Período encerrado.")
    elif Aula.objects.filter(professor=request.user, status="CONFIRMADA", data__range=(periodo.inicio, periodo.fim)).exists():
        messages.error(request, "A Coordenação já confirmou uma aula. O agendamento não pode mais ser alterado.")
    elif ConfirmacaoAgendamento.objects.filter(professor=request.user, periodo=periodo).exists():
        messages.error(request, "Seu agendamento está confirmado. Use Reabrir agendamento antes de alterar as marcações.")
    elif aula.status == "MARCADA":
        aula.status = "EXCLUIDA"
        aula.save()
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": True, "mensagem": "Marcação removida."})
        messages.success(request, "Marcação removida. O horário voltou a ficar disponível.")
    else:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"erro": "Aula confirmada não pode ser desmarcada pelo instrutor."}, status=400)
        messages.error(request, "Aula confirmada não pode ser desmarcada pelo professor.")
    return redirect("professor_qts")



@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def indicar_disponibilidade(request):
    periodo = PeriodoQTS.objects.filter(ativo=True, curso=request.user.curso).order_by("-id").first()
    disciplina_id = request.POST.get("disciplina") or request.GET.get("disciplina")
    turma_id = request.POST.get("turma") or request.GET.get("turma")

    turmas_vinculadas = Turma.objects.filter(
        ativa=True, curso=request.user.curso
    ).filter(
        Q(instrutores_vinculados=request.user) | Q(professores=request.user)
    ).distinct()

    turma = turmas_vinculadas.filter(id=turma_id).first() if turma_id else None
    if not turma and not turma_id and request.user.turma_id:
        turma = turmas_vinculadas.filter(id=request.user.turma_id).first()
    if not turma and not turma_id:
        turma = turmas_vinculadas.order_by("nome").first()

    disciplina = request.user.disciplinas.filter(
        id=disciplina_id,
        ativa=True,
        cargaturmadisciplina__turma=turma,
    ).distinct().first() if disciplina_id and turma else None

    if request.method == "POST":
        if not turma:
            messages.error(request, "Não foi possível identificar uma turma vinculada ao seu cadastro. Selecione a turma na grade e tente novamente.")
            return redirect("professor_qts")
        if not disciplina:
            messages.error(request, "A disciplina selecionada não está vinculada à turma escolhida.")
            return redirect(f"/professor/qts/?turma={turma.id}")

        datas = request.POST.getlist("data")
        horarios = request.POST.getlist("horario")
        observacao = request.POST.get("observacao", "").strip()
        if periodo and periodo.modo == "RESTRITIVO" and periodo.min_aulas_semana and datas:
            semanas_solicitadas = set()
            for data_texto in datas:
                try:
                    data_referencia = date.fromisoformat(data_texto)
                except (TypeError, ValueError):
                    continue
                semanas_solicitadas.add(data_referencia - timedelta(days=data_referencia.weekday()))
            for semana_ref in semanas_solicitadas:
                inicio_semana = max(periodo.inicio, semana_ref)
                fim_semana = min(periodo.fim, semana_ref + timedelta(days=6))
                aulas_semana = Aula.objects.filter(
                    professor=request.user, data__range=(inicio_semana, fim_semana),
                    status__in=["MARCADA", "CONFIRMADA"],
                ).count()
                if aulas_semana < periodo.min_aulas_semana:
                    messages.error(request, f"Para oferecer horários voluntários, primeiro cumpra as {periodo.min_aulas_semana} aulas regulares da semana iniciada em {inicio_semana:%d/%m/%Y}. Atualmente: {aulas_semana}.")
                    return redirect(f"/professor/qts/?turma={turma.id}&disciplina={disciplina.id}")
        if periodo and periodo.modo == "RESTRITIVO" and periodo.min_aulas_semana:
            try:
                data_referencia = date.fromisoformat(request.POST.getlist("data")[0])
            except (IndexError, TypeError, ValueError):
                data_referencia = None
            if data_referencia:
                inicio_semana = max(periodo.inicio, data_referencia - timedelta(days=data_referencia.weekday()))
                fim_semana = min(periodo.fim, inicio_semana + timedelta(days=6))
                aulas_semana = Aula.objects.filter(
                    professor=request.user, data__range=(inicio_semana, fim_semana),
                    status__in=["MARCADA", "CONFIRMADA"],
                ).count()
                if aulas_semana < periodo.min_aulas_semana:
                    messages.error(request, f"Para oferecer horários voluntários, primeiro cumpra as {periodo.min_aulas_semana} aulas regulares da semana. Atualmente: {aulas_semana}.")
                    return redirect(f"/professor/qts/?turma={turma.id}&disciplina={disciplina.id}")

        if not datas or len(datas) != len(horarios):
            messages.error(request, "Informe pelo menos uma data e um horário.")
            return redirect(f"/professor/qts/?turma={turma.id}&disciplina={disciplina.id}")

        criadas = []
        erros = []
        for data_str, horario_id in zip(datas, horarios):
            form = DisponibilidadeForm(
                {"data": data_str, "horario": horario_id, "observacao": observacao},
                professor=request.user,
            )
            if not form.is_valid():
                erros.append(f"{data_str}: informe uma data e um horário válidos.")
                continue

            disponibilidade = form.save(commit=False)
            disponibilidade.professor = request.user
            disponibilidade.turma = turma
            disponibilidade.disciplina = disciplina

            if not periodo or not (periodo.inicio <= disponibilidade.data <= periodo.fim):
                erros.append(f"{disponibilidade.data:%d/%m/%Y}: data fora do período do QTS.")
                continue
            feriado = _nome_feriado(disponibilidade.data)
            if feriado:
                erros.append(f"{disponibilidade.data:%d/%m/%Y}: feriado ({feriado}); escolha outro dia.")
                continue
            if disponibilidade.data.weekday() != disponibilidade.horario.dia_semana:
                erros.append(f"{disponibilidade.data:%d/%m/%Y}: o dia não corresponde ao dia da semana do horário.")
                continue
            if Disponibilidade.objects.filter(
                professor=request.user,
                turma=turma,
                disciplina=disciplina,
                data=disponibilidade.data,
                horario=disponibilidade.horario,
                status="PENDENTE",
            ).exists():
                erros.append(f"{disponibilidade.data:%d/%m/%Y}: essa solicitação já foi enviada.")
                continue

            disponibilidade.save()
            criadas.append(disponibilidade)

        if criadas:
            if erros:
                messages.warning(request, f"{len(criadas)} disponibilidade(s) enviada(s). Algumas não foram registradas: {'; '.join(erros)}")
            else:
                messages.success(request, f"{len(criadas)} disponibilidade(s) enviada(s) para a Coordenação.")
            primeira = criadas[0]
            semana = primeira.data - timedelta(days=primeira.data.weekday())
            return redirect(f"/professor/qts/?turma={turma.id}&disciplina={disciplina.id}&semana={semana}")
        messages.error(request, "Nenhuma disponibilidade foi cadastrada. " + " ".join(erros))
        return redirect(f"/professor/qts/?turma={turma.id}&disciplina={disciplina.id}")

    return redirect("professor_qts")


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def cadastro_turmas(request):
    curso = _curso_ativo(request)
    form = TurmaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        turma = form.save(commit=False)
        turma.curso = curso
        turma.save()
        messages.success(request, "Turma cadastrada com sucesso.")
        return redirect("cadastro_turmas")
    turmas = Turma.objects.filter(curso=curso).order_by("nome")
    return render(request, "cadastro_turmas.html", {"form": form, "turmas": turmas})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def cadastro_disciplinas(request):
    curso = _curso_ativo(request)
    form = DisciplinaForm(request.POST or None)
    carga_form = CargaTurmaDisciplinaForm(request.POST or None)
    carga_form.fields["turmas"].queryset = Turma.objects.filter(ativa=True, curso=curso).order_by("nome")
    carga_form.fields["disciplina"].queryset = Disciplina.objects.filter(ativa=True, curso=curso).order_by("nome")
    if request.method == "POST":
        acao = request.POST.get("acao")
        if acao == "disciplina" and form.is_valid():
            disciplina = form.save(commit=False)
            disciplina.curso = curso
            disciplina.save()
            messages.success(request, "Disciplina cadastrada com sucesso.")
            return redirect("cadastro_disciplinas")
        if acao == "carga" and carga_form.is_valid():
            disciplina = carga_form.cleaned_data["disciplina"]
            turmas_selecionadas = carga_form.cleaned_data["turmas"]
            minutos = carga_form.cleaned_data["carga_prevista_minutos"]
            for turma in turmas_selecionadas:
                CargaTurmaDisciplina.objects.update_or_create(
                    turma=turma,
                    disciplina=disciplina,
                    defaults={"carga_prevista_minutos": minutos},
                )
            total = turmas_selecionadas.count()
            messages.success(request, f"Disciplina vinculada a {total} turma(s) com carga horária de {minutos / 60:.2f} hora(s).")
            return redirect("cadastro_disciplinas")
    disciplinas = Disciplina.objects.filter(ativa=True, curso=curso).order_by("nome")
    cargas = CargaTurmaDisciplina.objects.filter(turma__curso=curso).select_related("turma", "disciplina").order_by("turma__nome", "disciplina__nome")
    return render(request, "cadastro_disciplinas.html", {"form": form, "carga_form": carga_form, "disciplinas": disciplinas, "cargas": cargas})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def disciplinas_excel(request):
    import csv
    from django.http import HttpResponse

    curso = _curso_ativo(request)
    disciplinas = Disciplina.objects.filter(ativa=True, curso=curso).prefetch_related("cargaturmadisciplina_set__turma").order_by("nome")
    cargas = CargaTurmaDisciplina.objects.filter(turma__curso=curso, disciplina__ativa=True).select_related("disciplina", "turma").order_by("disciplina__nome", "turma__nome")
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = 'attachment; filename="disciplinas_cadastradas.csv"'
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Disciplina", "Código", "Carga horária total (h)", "Turma", "Carga horária prevista por turma (h)"])
    for disciplina in disciplinas:
        vinculacoes = [c for c in cargas if c.disciplina_id == disciplina.id]
        if vinculacoes:
            for carga in vinculacoes:
                writer.writerow([disciplina.nome, disciplina.codigo or "", f"{disciplina.carga_horaria_total:.2f}".replace(".", ","), carga.turma.nome, f"{carga.horas_previstas:.2f}".replace(".", ",")])
        else:
            writer.writerow([disciplina.nome, disciplina.codigo or "", f"{disciplina.carga_horaria_total:.2f}".replace(".", ","), "", ""])
    return response


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def disciplinas_pdf(request):
    curso = _curso_ativo(request)
    from io import BytesIO
    from django.http import HttpResponse
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    disciplinas = Disciplina.objects.filter(ativa=True, curso=curso).order_by("nome")
    cargas = list(CargaTurmaDisciplina.objects.filter(turma__curso=curso, disciplina__ativa=True).select_related("disciplina", "turma").order_by("disciplina__nome", "turma__nome"))
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=12*mm, leftMargin=12*mm, topMargin=12*mm, bottomMargin=12*mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="DisciplinaTitle", parent=styles["Title"], textColor=colors.HexColor("#063f7a")))
    story = [
        Paragraph("POLÍCIA MILITAR DA BAHIA — QTS", styles["Heading2"]),
        Paragraph("Disciplinas cadastradas", styles["DisciplinaTitle"]),
        Spacer(1, 6*mm),
    ]
    rows = [["Disciplina", "Código", "Carga total (h)", "Turma", "Carga prevista por turma (h)"]]
    for disciplina in disciplinas:
        vinculacoes = [c for c in cargas if c.disciplina_id == disciplina.id]
        if vinculacoes:
            for carga in vinculacoes:
                rows.append([disciplina.nome, disciplina.codigo or "—", f"{disciplina.carga_horaria_total:.2f}", carga.turma.nome, f"{carga.horas_previstas:.2f}"])
        else:
            rows.append([disciplina.nome, disciplina.codigo or "—", f"{disciplina.carga_horaria_total:.2f}", "—", "—"])
    table = Table(rows, repeatRows=1, colWidths=[75*mm, 25*mm, 32*mm, 65*mm, 40*mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#292522")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), .5, colors.HexColor("#cbd5df")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fa")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(table)
    doc.build(story)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="disciplinas_cadastradas.pdf"'
    buffer.close()
    return response


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def acompanhamento_professores(request):
    curso = _curso_ativo(request)
    professores = Usuario.objects.filter(perfil="PROFESSOR", ativo=True, curso=curso).prefetch_related("disciplinas").order_by("nome")
    periodo, aulas, resumo = _gestao_contexto(request)
    dados = []
    for professor in professores:
        aulas_prof = aulas.filter(professor=professor)
        confirmadas = sum(a.minutos for a in aulas_prof.filter(status="CONFIRMADA"))
        marcadas = aulas_prof.filter(status="MARCADA").count()
        dados.append({
            "professor": professor,
            "turma": professor.turma,
            "disciplinas": professor.disciplinas.all(),
            "marcadas": marcadas,
            "confirmadas": aulas_prof.filter(status="CONFIRMADA").count(),
            "horas_confirmadas": confirmadas / 60,
        })
    return render(request, "acompanhamento_professores.html", {"dados": dados, "periodo": periodo})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def disponibilidades(request):
    curso = _curso_ativo(request)
    pendentes = Disponibilidade.objects.filter(status="PENDENTE", turma__curso=curso).select_related("professor", "turma", "disciplina", "horario").order_by("data", "horario__hora_inicio")
    return render(request, "disponibilidades.html", {"pendentes": pendentes})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def atender_disponibilidade(request, disponibilidade_id):
    curso = _curso_ativo(request)
    disponibilidade = get_object_or_404(
        Disponibilidade.objects.select_related("professor", "turma", "disciplina", "horario"),
        id=disponibilidade_id, status="PENDENTE", turma__curso=curso
    )
    if request.method == "POST":
        from django.db import transaction
        periodo = PeriodoQTS.objects.filter(ativo=True, curso=_curso_ativo(request)).order_by("-id").first()
        with transaction.atomic():
            conflito = Aula.objects.select_for_update().filter(
                turma=disponibilidade.turma, horario=disponibilidade.horario,
                data=disponibilidade.data, status__in=["MARCADA", "CONFIRMADA"],
            ).first()
            if not periodo or not (periodo.inicio <= disponibilidade.data <= periodo.fim):
                messages.error(request, "Esta disponibilidade não pertence ao período ativo do QTS.")
                return redirect("disponibilidades")
            conflito_instrutor = Aula.objects.filter(
                professor=disponibilidade.professor,
                data=disponibilidade.data,
                horario=disponibilidade.horario,
                status__in=["MARCADA", "CONFIRMADA"],
            ).exclude(turma=disponibilidade.turma).exists()
            if conflito_instrutor:
                messages.error(request, "O instrutor voluntário já possui outra aula neste mesmo horário.")
                return redirect("disponibilidades")
            autorizar_excedente = request.POST.get("autorizar_excedente") == "on"
            erro_limite = _validar_limites_restritivos(disponibilidade.professor, periodo, disponibilidade.data, disponibilidade.turma, disponibilidade.disciplina, excluir_aula_id=conflito.id if conflito else None)
            if erro_limite and not autorizar_excedente:
                messages.error(request, erro_limite + " Marque a autorização de excedente para prosseguir.")
                return redirect("disponibilidades")
            if conflito and conflito.professor_id == disponibilidade.professor_id:
                messages.error(request, "Este instrutor já está escalado para esse horário.")
                return redirect("disponibilidades")
            if conflito and conflito.disciplina_id != disponibilidade.disciplina_id:
                messages.error(request, "O voluntário só pode substituir uma aula da mesma disciplina. O horário informado não corresponde à disciplina da aula ocupada.")
                return redirect("disponibilidades")
            if conflito:
                conflito.status = "EXCLUIDA"
                conflito.observacao = (conflito.observacao + "\nSubstituído pela Coordenação.").strip()
                conflito.save(update_fields=["status", "observacao", "atualizado_em"])
                notificar(conflito.professor, "QTS - Aula substituída",
                    f"A aula de {conflito.disciplina} em {conflito.data:%d/%m/%Y}, {conflito.horario}, foi atribuída a outro instrutor pela Coordenação.")
            Aula.objects.create(
                turma=disponibilidade.turma, disciplina=disponibilidade.disciplina,
                professor=disponibilidade.professor, horario=disponibilidade.horario,
                data=disponibilidade.data, status="MARCADA",
                excedente_autorizado=bool(erro_limite and autorizar_excedente),
                substituida_de=conflito,
                observacao=("Substituição decidida pela Coordenação." if conflito else "Disponibilidade voluntária aproveitada.")
                    + (" Excedente de carga autorizado." if erro_limite and autorizar_excedente else ""),
            )
            disponibilidade.status = "ATENDIDA"
            disponibilidade.atendido_em = timezone.now()
            disponibilidade.atendido_por = request.user
            disponibilidade.save(update_fields=["status", "atendido_em", "atendido_por"])
        notificar(disponibilidade.professor, "QTS - Disponibilidade aproveitada",
            f"A Coordenação atribuiu a você a aula de {disponibilidade.disciplina}, {disponibilidade.turma}, em {disponibilidade.data:%d/%m/%Y}, {disponibilidade.horario}. A aula aguarda conferência.")
        messages.success(request, "Instrutor atribuído ao horário exato. A aula foi registrada e aguarda conferência.")
    return redirect("disponibilidades")


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def cancelar_disponibilidade(request, disponibilidade_id):
    disponibilidade = get_object_or_404(Disponibilidade, id=disponibilidade_id, status="PENDENTE", turma__curso=_curso_ativo(request))
    if request.method == "POST":
        disponibilidade.status = "CANCELADA"
        disponibilidade.atendido_em = timezone.now()
        disponibilidade.atendido_por = request.user
        disponibilidade.save(update_fields=["status", "atendido_em", "atendido_por"])
        notificar(disponibilidade.professor, "QTS - Disponibilidade não atendida", "Sua indicação de disponibilidade não foi atendida pela Coordenação.")
        messages.info(request, "Solicitação cancelada.")
    return redirect("disponibilidades")


def _gestao_contexto(request=None):
    curso = _curso_ativo(request) if request else None
    periodo = PeriodoQTS.objects.filter(ativo=True, **({"curso": curso} if curso else {})).order_by("-id").first()
    aulas = Aula.objects.filter(turma__curso=curso).exclude(status="EXCLUIDA").select_related("turma", "disciplina", "professor", "horario").order_by("data", "horario__hora_inicio") if curso else Aula.objects.none()
    cargas = CargaTurmaDisciplina.objects.filter(turma__curso=curso).select_related("turma", "disciplina").order_by("turma__nome", "disciplina__nome") if curso else CargaTurmaDisciplina.objects.none()
    resumo = []
    for c in cargas:
        cumpr = horas_confirmadas_turma_disciplina(c.turma, c.disciplina)
        resumo.append((c, cumpr, max(0, c.horas_previstas - cumpr)))
    return periodo, aulas, resumo


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def gestao_dashboard(request):
    from datetime import datetime, time
    from calendar import monthrange
    curso = _curso_ativo(request)
    periodo = PeriodoQTS.objects.filter(ativo=True, curso=curso).order_by("-id").first()
    if request.method == "POST" and request.POST.get("acao") == "configurar_periodo":
        try:
            inicio = date.fromisoformat(request.POST.get("inicio", ""))
            tipo = request.POST.get("tipo_periodo", "MES")
            if tipo == "SEMANA":
                fim = inicio + timedelta(days=6)
            elif tipo == "QUINZENA":
                fim = inicio + timedelta(days=13)
            elif tipo == "MES":
                fim = date(inicio.year, inicio.month, monthrange(inicio.year, inicio.month)[1])
            elif tipo == "PERSONALIZADO":
                fim = date.fromisoformat(request.POST.get("fim", ""))
            else:
                raise ValueError("Selecione a duração do período.")
            if fim < inicio:
                raise ValueError("A data final não pode ser anterior à inicial.")
            abertura_raw = request.POST.get("abertura_preenchimento", "").strip()
            fechamento_raw = request.POST.get("fechamento_preenchimento", "").strip()
            abertura = timezone.make_aware(datetime.fromisoformat(abertura_raw)) if abertura_raw else None
            fechamento = timezone.make_aware(datetime.fromisoformat(fechamento_raw)) if fechamento_raw else None
            if abertura and fechamento and fechamento <= abertura:
                raise ValueError("O fechamento do preenchimento deve ocorrer depois da abertura.")
            ativo = request.POST.get("ativo") == "on"
            modo = request.POST.get("modo", "LIVRE")
            if modo not in ("LIVRE", "RESTRITIVO"):
                raise ValueError("Selecione um modo válido.")
            min_aulas_semana = int(request.POST.get("min_aulas_semana", "0") or 0)
            max_aulas_dia_raw = request.POST.get("max_aulas_dia", "").strip()
            max_aulas_semana_raw = request.POST.get("max_aulas_semana", "").strip()
            # No Modo Restritivo, os limites vêm predefinidos pelo planejamento:
            # 2 aulas/dia e 4 aulas/semana por turma/disciplina. Não são editáveis.
            if modo == "RESTRITIVO":
                max_aulas_dia = 2
                max_aulas_semana = 4
            else:
                max_aulas_dia = int(max_aulas_dia_raw) if max_aulas_dia_raw else None
                max_aulas_semana = int(max_aulas_semana_raw) if max_aulas_semana_raw else None
            if min_aulas_semana < 0 or (max_aulas_dia is not None and max_aulas_dia < 1) or (max_aulas_semana is not None and max_aulas_semana < 1):
                raise ValueError("Informe limites válidos para o modo restritivo.")
            ilimitado = request.POST.get("aulas_ilimitadas") == "on"
            limite_raw = request.POST.get("max_aulas_seguidas", "").strip()
            if ilimitado:
                max_aulas_seguidas = None
            else:
                try:
                    max_aulas_seguidas = int(limite_raw)
                except (TypeError, ValueError):
                    raise ValueError("Informe o máximo de aulas por dia ou marque quantidade ilimitada.")
                if max_aulas_seguidas < 1:
                    raise ValueError("O máximo de aulas deve ser pelo menos 1.")
            # Atualiza os limites específicos de cada turma/disciplina enviados pela Gestão.
            if modo == "RESTRITIVO":
                for carga in CargaTurmaDisciplina.objects.filter(turma__curso=curso).select_related("turma", "disciplina"):
                    dia_raw = request.POST.get(f"limite_dia_{carga.id}", "2").strip()
                    semana_raw = request.POST.get(f"limite_semana_{carga.id}", "4").strip()
                    carga.limite_aulas_dia = int(dia_raw) if dia_raw else None
                    carga.limite_aulas_semana = int(semana_raw) if semana_raw else None
                    if (carga.limite_aulas_dia is not None and carga.limite_aulas_dia < 1) or (carga.limite_aulas_semana is not None and carga.limite_aulas_semana < 1):
                        raise ValueError(f"Limites inválidos para {carga.disciplina.nome} na turma {carga.turma.nome}. Use valor positivo ou deixe em branco para não restringir.")
                    carga.save(update_fields=["limite_aulas_dia", "limite_aulas_semana"])

            PeriodoQTS.objects.filter(ativo=True, curso=curso).update(ativo=False)
            PeriodoQTS.objects.create(
                curso=curso, inicio=inicio, fim=fim, tipo_periodo=tipo,
                abertura_preenchimento=abertura,
                fechamento_preenchimento=fechamento,
                max_aulas_seguidas=max_aulas_seguidas,
                modo=modo,
                min_aulas_semana=min_aulas_semana,
                max_aulas_dia=max_aulas_dia,
                max_aulas_semana=max_aulas_semana,
                ativo=ativo,
            )
            messages.success(request, "Período do QTS configurado com sucesso.")
            return redirect("gestao_dashboard")
        except (ValueError, TypeError) as exc:
            messages.error(request, f"Não foi possível salvar o período: {exc}")
    periodo, aulas, resumo = _gestao_contexto(request)
    professores = Usuario.objects.filter(perfil="PROFESSOR", ativo=True, curso=curso).order_by("nome")
    turmas = Turma.objects.filter(ativa=True, curso=curso)
    disciplinas = Disciplina.objects.filter(ativa=True, curso=curso)
    cargas_restritivas = CargaTurmaDisciplina.objects.filter(
        turma__ativa=True, turma__curso=curso, disciplina__ativa=True, disciplina__curso=curso
    ).select_related("turma", "disciplina").order_by("turma__nome", "disciplina__nome")
    stats = {
        "professores": professores.count(),
        "turmas": turmas.count(),
        "disciplinas": disciplinas.count(),
        "marcadas": aulas.filter(status="MARCADA").count(),
        "confirmadas": aulas.filter(status="CONFIRMADA").count(),
        "pendentes": aulas.filter(status="MARCADA").count(),
    }
    return render(request, "gestao.html", {
        "hoje": timezone.localdate(), "turmas": turmas, "periodo": periodo,
        "cargas_restritivas": cargas_restritivas,
        "aulas": aulas, "resumo": resumo, "stats": stats, "professores": professores,
    })


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def cadastro_professor(request):
    curso = _curso_ativo(request)
    form = ProfessorForm(request.POST or None)
    form.fields["turmas"].queryset = Turma.objects.filter(ativa=True, curso=curso)
    form.fields["disciplinas"].queryset = Disciplina.objects.filter(ativa=True, curso=curso)
    if request.method == "POST" and form.is_valid():
        professor = form.save(commit=False)
        professor.nome = " ".join(professor.nome.split()).title()
        professor.instituicao = curso.instituicao
        professor.curso = curso
        turmas_selecionadas = list(form.cleaned_data["turmas"])
        professor.turma = turmas_selecionadas[0] if turmas_selecionadas else None
        professor.perfil = "PROFESSOR"
        professor.ativo = True
        professor.is_staff = False
        senha = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(12))
        professor.set_password(senha)
        professor.save()
        form.save_m2m()
        professor.turmas.set(turmas_selecionadas)
        # Garante a associação disciplina-turma para a planilha do instrutor.
        # A carga inicial por turma herda a carga total da disciplina (em minutos).
        for turma in turmas_selecionadas:
            for disciplina in professor.disciplinas.filter(ativa=True):
                carga, criada = CargaTurmaDisciplina.objects.get_or_create(
                    turma=turma,
                    disciplina=disciplina,
                    defaults={"carga_prevista_minutos": disciplina.carga_horaria_total_minutos},
                )
                # Se o vínculo já existia sem carga, inicializa com as horas
                # cadastradas na disciplina; preserva qualquer carga positiva.
                if not criada and carga.carga_prevista_minutos == 0 and disciplina.carga_horaria_total_minutos > 0:
                    carga.carga_prevista_minutos = disciplina.carga_horaria_total_minutos
                    carga.save(update_fields=["carga_prevista_minutos"])
        PerfilInstrutor.objects.get_or_create(usuario=professor)
        disciplinas_email = ", ".join(d.nome for d in professor.disciplinas.all()) or "Não cadastradas"
        turma_email = ", ".join(t.nome for t in turmas_selecionadas) or "Não cadastrada"
        email_enviado = notificar(
            professor,
            "Acesso ao Sistema QTS",
            f"Olá, {professor.nome}. Seu acesso ao Sistema QTS foi criado.\n\nE-mail: {professor.email}\nSenha provisória: {senha}\n\nTurmas: {turma_email}.\nDisciplina(s): {disciplinas_email}.\n\nEntre no sistema e altere sua senha assim que possível."
        )
        if email_enviado:
            messages.success(request, f"Instrutor cadastrado e e-mail enviado para {professor.email}.")
        else:
            messages.warning(request, f"Instrutor cadastrado, mas o e-mail para {professor.email} não foi enviado. Verifique a configuração SMTP do Render e consulte as notificações do sistema.")
        return redirect("cadastro_professor")
    # Exibe somente professores ativos; registros inativos não permanecem na lista.
    professores = Usuario.objects.filter(perfil="PROFESSOR", ativo=True, curso=curso).order_by("nome")
    for item in professores:
        PerfilInstrutor.objects.get_or_create(usuario=item)
    return render(request, "cadastro_professor.html", {"form": form, "professores": professores})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def editar_professor(request, professor_id):
    curso = _curso_ativo(request)
    professor = get_object_or_404(Usuario, id=professor_id, perfil="PROFESSOR", curso=curso)
    form = ProfessorForm(request.POST or None, instance=professor)
    form.fields["turmas"].queryset = Turma.objects.filter(ativa=True, curso=curso)
    form.fields["disciplinas"].queryset = Disciplina.objects.filter(ativa=True, curso=curso)
    if request.method == "POST" and form.is_valid():
        professor = form.save(commit=False)
        professor.nome = " ".join(professor.nome.split()).title()
        turmas_selecionadas = list(form.cleaned_data["turmas"])
        professor.turma = turmas_selecionadas[0] if turmas_selecionadas else None
        professor.save()
        form.save_m2m()
        professor.turmas.set(turmas_selecionadas)
        # Garante a associação disciplina-turma sem sobrescrever carga específica já definida.
        for turma in turmas_selecionadas:
            for disciplina in professor.disciplinas.filter(ativa=True):
                CargaTurmaDisciplina.objects.get_or_create(
                    turma=turma,
                    disciplina=disciplina,
                    defaults={"carga_prevista_minutos": disciplina.carga_horaria_total_minutos},
                )
        messages.success(request, f"Cadastro de {professor.nome} atualizado.")
        return redirect("cadastro_professor")
    professores = Usuario.objects.filter(perfil="PROFESSOR", ativo=True, curso=curso).order_by("nome")
    return render(request, "cadastro_professor.html", {"form": form, "professores": professores, "professor_edicao": professor})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def excluir_professor(request, professor_id):
    if request.method != "POST":
        return redirect("cadastro_professor")
    curso = _curso_ativo(request)
    professor = get_object_or_404(Usuario, id=professor_id, perfil="PROFESSOR", curso=curso)
    nome_professor = professor.nome
    # Exclusão definitiva: remove também registros que impediriam a exclusão
    # por proteção de chave estrangeira. O histórico vinculado será apagado.
    from django.db import transaction
    with transaction.atomic():
        Aula.objects.filter(professor=professor).delete()
        Disponibilidade.objects.filter(professor=professor).delete()
        perfil = PerfilInstrutor.objects.filter(usuario=professor).first()
        if perfil and perfil.foto:
            perfil.foto.delete(save=False)
        PerfilInstrutor.objects.filter(usuario=professor).delete()
        Notificacao.objects.filter(usuario=professor).delete()
        professor.delete()
    messages.success(request, f"O cadastro de {nome_professor} e os registros vinculados foram excluídos definitivamente.")
    return redirect("cadastro_professor")


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def alterar_senha(request):
    form = PasswordChangeForm(user=request.user, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Sua senha foi alterada com sucesso.")
        return redirect("editar_perfil_instrutor")
    return render(request, "alterar_senha.html", {"form": form})


def recuperar_senha(request):
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        usuario = Usuario.objects.filter(email__iexact=email, ativo=True).first()
        # A resposta permanece genérica para não revelar se o e-mail está cadastrado.
        if usuario:
            uid = urlsafe_base64_encode(force_bytes(usuario.pk))
            token = default_token_generator.make_token(usuario)
            link = request.build_absolute_uri(
                redirect("redefinir_senha", uidb64=uid, token=token).url
            )
            try:
                enviados = send_mail(
                    "Redefinição de senha - Sistema QTS",
                    f"Olá, {usuario.nome}. Para cadastrar uma nova senha, acesse o link abaixo.\n\n{link}\n\nSe você não solicitou esta alteração, ignore esta mensagem.",
                    settings.DEFAULT_FROM_EMAIL,
                    [usuario.email],
                    fail_silently=False,
                )
                if enviados:
                    messages.success(request, f"Se o e-mail estiver cadastrado e ativo, o link de redefinição será enviado para {email}.")
                else:
                    logger.error("SMTP não confirmou o envio da redefinição de senha para usuário id=%s.", usuario.pk)
                    messages.error(request, "O sistema não conseguiu confirmar o envio do e-mail. Verifique a configuração de e-mail do serviço e tente novamente.")
            except Exception:
                logger.exception("Falha ao enviar e-mail de redefinição de senha para usuário id=%s.", usuario.pk)
                messages.error(request, "Falha no envio do e-mail. A equipe técnica precisa verificar os logs e as configurações SMTP do Render.")
        else:
            # Mensagem genérica para não revelar se o e-mail existe.
            messages.success(request, f"Se o e-mail estiver cadastrado e ativo, o link de redefinição será enviado para {email}.")
        return redirect("recuperar_senha")
    return render(request, "recuperar_senha.html")


def redefinir_senha(request, uidb64, token):
    usuario = None
    try:
        usuario_id = force_str(urlsafe_base64_decode(uidb64))
        usuario = Usuario.objects.get(pk=usuario_id, ativo=True)
    except (TypeError, ValueError, OverflowError, Usuario.DoesNotExist):
        usuario = None
    if not usuario or not default_token_generator.check_token(usuario, token):
        return render(request, "redefinir_senha.html", {"invalido": True})
    if request.method == "POST":
        senha1 = request.POST.get("senha1", "")
        senha2 = request.POST.get("senha2", "")
        if len(senha1) < 8:
            messages.error(request, "A senha deve ter pelo menos 8 caracteres.")
        elif senha1 != senha2:
            messages.error(request, "As senhas digitadas não são iguais.")
        else:
            usuario.set_password(senha1)
            usuario.save(update_fields=["password"])
            messages.success(request, "Senha redefinida. Entre no sistema com a nova senha.")
            return redirect("login")
    return render(request, "redefinir_senha.html", {"invalido": False})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def qts_andamento(request):
    from datetime import timedelta

    curso = _curso_ativo(request)
    periodo, aulas, resumo = _gestao_contexto(request)
    turmas = Turma.objects.filter(ativa=True, curso=curso).order_by("nome")
    turma_id = request.POST.get("turma_id") or request.GET.get("turma")
    turma = turmas.filter(id=turma_id).first() if turma_id else turmas.first()

    try:
        referencia = date.fromisoformat(request.POST.get("semana") or request.GET.get("semana") or timezone.localdate().isoformat())
    except ValueError:
        referencia = timezone.localdate()
    semana_inicio = referencia - timedelta(days=referencia.weekday())
    semana_fim = semana_inicio + timedelta(days=4)
    dias_semana = [semana_inicio + timedelta(days=i) for i in range(5)]

    if request.method == "POST":
        acao = request.POST.get("acao")
        # Limpeza em lote: desmarca todas as aulas da turma na semana exibida,
        # preservando os registros históricos com status EXCLUIDA.
        if acao == "desmarcar_tudo":
            turma_id_post = request.POST.get("turma_id")
            try:
                turma_limpar = get_object_or_404(Turma, id=int(turma_id_post), ativa=True, curso=_curso_ativo(request))
                semana_post = date.fromisoformat(request.POST.get("semana", semana_inicio.isoformat()))
                inicio_post = semana_post - timedelta(days=semana_post.weekday())
                fim_post = inicio_post + timedelta(days=4)
                if not periodo or inicio_post > periodo.fim or fim_post < periodo.inicio:
                    messages.error(request, "A semana selecionada está fora do período configurado.")
                else:
                    atualizadas = Aula.objects.filter(
                        turma=turma_limpar,
                        data__range=(inicio_post, fim_post),
                    ).exclude(status="EXCLUIDA").update(status="EXCLUIDA")
                    messages.success(request, f"{atualizadas} aula(s) desmarcada(s) para {turma_limpar.nome} na semana de {inicio_post:%d/%m} a {fim_post:%d/%m/%Y}.")
            except (ValueError, TypeError):
                messages.error(request, "Turma ou semana inválida.")
            return redirect(f"/gestao/qts-andamento/?turma={turma_id_post or ''}&semana={semana_inicio.isoformat()}")
        try:
            data_aula = date.fromisoformat(request.POST.get("data", ""))
            horario = get_object_or_404(Horario, id=request.POST.get("horario_id"), ativo=True)
            turma_acao = get_object_or_404(Turma, id=request.POST.get("turma_id"), ativa=True, curso=_curso_ativo(request))
            if not periodo or not (periodo.inicio <= data_aula <= periodo.fim):
                messages.error(request, "A data precisa estar dentro do período configurado para o QTS.")
            elif data_aula.weekday() != horario.dia_semana:
                messages.error(request, "O horário selecionado não corresponde ao dia da semana.")
            else:
                atuais = Aula.objects.filter(turma=turma_acao, horario=horario, data=data_aula).exclude(status="EXCLUIDA")
                if acao == "vaga":
                    atuais.update(status="EXCLUIDA")
                    messages.success(request, "Horário liberado e deixado vago.")
                elif acao == "substituir":
                    disciplina = get_object_or_404(
                        Disciplina,
                        id=request.POST.get("disciplina_id"),
                        ativa=True,
                        cargaturmadisciplina__turma=turma_acao,
                    )
                    professor = get_object_or_404(Usuario, id=request.POST.get("professor_id"), perfil="PROFESSOR", ativo=True, curso=curso)
                    atuais.update(status="EXCLUIDA")
                    Aula.objects.create(
                        turma=turma_acao, disciplina=disciplina, professor=professor,
                        horario=horario, data=data_aula, status="MARCADA",
                        observacao="Lançada/ajustada pela Coordenação.",
                    )
                    messages.success(request, "Aula inserida/alterada pela Coordenação.")
                else:
                    messages.error(request, "Ação inválida.")
        except (ValueError, TypeError):
            messages.error(request, "Data ou horário inválido.")
        return redirect(f"/gestao/qts-andamento/?turma={request.POST.get('turma_id', '')}&semana={semana_inicio.isoformat()}")

    horarios = Horario.objects.filter(ativo=True).order_by("hora_inicio", "hora_fim", "dia_semana")
    blocos = sorted({(h.hora_inicio, h.hora_fim) for h in horarios})
    aulas_map = {}
    if turma:
        for aula in aulas.filter(turma=turma, data__range=(semana_inicio, semana_fim)):
            aulas_map[(aula.data, aula.horario.hora_inicio, aula.horario.hora_fim)] = aula

    grade = []
    for inicio, fim in blocos:
        cells = []
        for dia in dias_semana:
            horario = horarios.filter(dia_semana=dia.weekday(), hora_inicio=inicio, hora_fim=fim).first()
            cells.append({
                "data": dia,
                "horario": horario,
                "aula": aulas_map.get((dia, inicio, fim)),
                "feriado": _nome_feriado(dia),
            })
        grade.append({"inicio": inicio, "fim": fim, "cells": cells})

    # A Coordenação pode inserir qualquer disciplina ativa no quadro, mesmo que ainda não esteja vinculada à turma.
    disciplinas = Disciplina.objects.filter(ativa=True, curso=curso).order_by("nome")
    professores = Usuario.objects.filter(perfil="PROFESSOR", ativo=True, curso=curso).order_by("nome")
    return render(request, "qts_andamento.html", {
        "periodo": periodo, "aulas": aulas, "resumo": resumo, "turmas": turmas,
        "turma_selecionada": turma, "disciplinas": disciplinas, "professores": professores,
        "semana_inicio": semana_inicio, "semana_fim": semana_fim,
        "semana_anterior": semana_inicio - timedelta(days=7),
        "semana_proxima": semana_inicio + timedelta(days=7),
        "dias_semana": dias_semana, "grade": grade, "today": timezone.localdate(),
    })


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def relatorios(request):
    curso = _curso_ativo(request)
    periodo, aulas, resumo = _gestao_contexto(request)
    professores = Usuario.objects.filter(perfil="PROFESSOR", ativo=True, curso=curso)
    confirmadas = aulas.filter(status="CONFIRMADA")
    marcadas = aulas.filter(status="MARCADA")
    total_minutos = sum(a.minutos for a in confirmadas)

    # A previsão correta vem da carga cadastrada para cada turma/disciplina.
    # Não usar a carga global da disciplina: isso mistura turmas e pode gerar
    # percentuais acima de 100% (por exemplo, 7,5 h confirmadas contra 0,5 h previstas).
    disciplinas = Disciplina.objects.filter(ativa=True, curso=curso).order_by("nome")
    cargas_ativas = list(
        CargaTurmaDisciplina.objects.filter(turma__curso=curso, disciplina__ativa=True)
        .select_related("disciplina", "turma")
    )
    disciplinas_labels = []
    disciplinas_previstas = []
    disciplinas_confirmadas = []
    for disciplina in disciplinas:
        cargas_disciplina = [c for c in cargas_ativas if c.disciplina_id == disciplina.id]
        horas_previstas_disciplina = sum(c.horas_previstas for c in cargas_disciplina)
        aulas_disciplina = confirmadas.filter(disciplina=disciplina).select_related("horario")
        horas_realizadas = sum(aula.minutos for aula in aulas_disciplina) / 60
        disciplinas_labels.append(disciplina.nome)
        disciplinas_previstas.append(round(horas_previstas_disciplina, 2))
        disciplinas_confirmadas.append(round(horas_realizadas, 2))

    total_previstas = sum(c.horas_previstas for c in cargas_ativas)
    total_confirmadas_horas = total_minutos / 60
    total_restantes = max(0, total_previstas - total_confirmadas_horas)
    percentual_curso = min(100, round((total_confirmadas_horas / total_previstas) * 100, 1)) if total_previstas else 0

    # Horas confirmadas por professor, considerando todas as disciplinas e turmas.
    horas_professor = {}
    for aula in confirmadas:
        nome = aula.professor.nome
        horas_professor[nome] = horas_professor.get(nome, 0) + float(aula.minutos) / 60
    professores_ranking = sorted(horas_professor.items(), key=lambda x: x[1], reverse=True)
    professor_labels = [x[0] for x in professores_ranking]
    professor_horas = [round(x[1], 2) for x in professores_ranking]

    # Prepara os percentuais para a barra de andamento de cada turma/disciplina.
    resumo_progresso = []
    for carga, cumpridas, restantes in resumo:
        previstas = carga.horas_previstas
        percentual_real = (cumpridas / previstas * 100) if previstas > 0 else 0
        percentual = round(min(100, max(0, percentual_real)), 1)
        if percentual <= 30:
            cor = "cinza"
        elif percentual <= 70:
            cor = "amarelo"
        elif percentual < 100:
            cor = "verde"
        else:
            cor = "completo"
        resumo_progresso.append({
            "carga": carga,
            "confirmadas": cumpridas,
            "restantes": restantes,
            "percentual": percentual,
            "percentual_css": int(round(percentual)),
            "cor": cor,
        })

    import json
    return render(request, "relatorios.html", {
        "periodo": periodo,
        "resumo": resumo,
        "resumo_progresso": resumo_progresso,
        "professores": professores,
        "confirmadas": confirmadas.count(),
        "marcadas": marcadas.count(),
        "total_minutos": total_minutos,
        "total_confirmadas_resumo_horas": round(total_minutos / 60, 2),
        "disciplinas_labels_json": json.dumps(disciplinas_labels, ensure_ascii=False),
        "disciplinas_previstas_json": json.dumps(disciplinas_previstas),
        "disciplinas_confirmadas_json": json.dumps(disciplinas_confirmadas),
        "percentual_curso": percentual_curso,
        "total_previstas": round(total_previstas, 2),
        "total_confirmadas_horas": round(total_confirmadas_horas, 2),
        "total_restantes": round(total_restantes, 2),
        "professor_labels_json": json.dumps(professor_labels, ensure_ascii=False),
        "professor_horas_json": json.dumps(professor_horas),
    })


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def confirmar_aula(request, aula_id):
    curso = _curso_ativo(request)
    aula = get_object_or_404(Aula, id=aula_id, turma__curso=curso)
    if request.method == "POST":
        aula.documento_assinado = True
        aula.status = "CONFIRMADA"
        aula.confirmado_em = timezone.now()
        aula.confirmado_por = request.user
        aula.save()
        notificar(aula.professor,
            "QTS - Aula confirmada",
            f"Sua aula de {aula.disciplina} na {aula.turma}, em {aula.data:%d/%m/%Y}, {aula.horario} foi confirmada pela Gestão. As horas foram lançadas no banco de horas.")
        messages.success(request, "Aula confirmada e horas computadas.")
    return redirect("qts_andamento")


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def excluir_aula(request, aula_id):
    curso = _curso_ativo(request)
    aula = get_object_or_404(Aula, id=aula_id, turma__curso=curso)
    if request.method == "POST":
        aula.status = "EXCLUIDA"
        aula.save()
        notificar(aula.professor, "QTS - Marcação excluída",
                  f"A marcação de {aula.disciplina} na {aula.turma}, em {aula.data:%d/%m/%Y}, {aula.horario} foi excluída pela Gestão. Esta marcação não gerou horas.")
        messages.success(request, "Marcação excluída e professor notificado.")
    return redirect("qts_andamento")


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def imprimir_qts_pdf(request):
    from .pdf_qts import gerar_pdf_qts
    return gerar_pdf_qts(request)


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def cadastro_instrutor_chefe(request):
    chefe = InstrutorChefe.objects.order_by("-id").first()
    if request.method == "POST":
        nome = " ".join(request.POST.get("nome", "").split()).title()
        graduacao = request.POST.get("graduacao", "").strip()
        matricula = request.POST.get("matricula", "").strip()
        graduacoes_validas = dict(InstrutorChefe.GRADUACOES)
        if not nome or graduacao not in graduacoes_validas:
            messages.error(request, "Informe o nome completo e selecione a graduação do instrutor-chefe.")
        else:
            if chefe:
                chefe.nome, chefe.graduacao, chefe.matricula = nome, graduacao, matricula
                chefe.save()
            else:
                chefe = InstrutorChefe.objects.create(
                    nome=nome, graduacao=graduacao, matricula=matricula
                )
            messages.success(request, "Cadastro do instrutor-chefe salvo. O nome e a graduação serão utilizados na assinatura do PDF do QTS.")
            return redirect("cadastro_instrutor_chefe")
    return render(request, "cadastro_instrutor_chefe.html", {"chefe": chefe})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def exportar_qts_excel(request):
    import csv
    from datetime import timedelta
    from django.http import HttpResponse

    curso = _curso_ativo(request)
    turma = get_object_or_404(Turma, id=request.GET.get("turma_id"), ativa=True, curso=curso)
    try:
        referencia = date.fromisoformat(request.GET.get("semana", ""))
    except (TypeError, ValueError):
        referencia = timezone.localdate()
    inicio = referencia - timedelta(days=referencia.weekday())
    fim = inicio + timedelta(days=4)
    aulas = Aula.objects.filter(turma=turma, data__range=(inicio, fim)).exclude(
        status="EXCLUIDA"
    ).select_related("disciplina", "professor", "horario").order_by("data", "horario__hora_inicio")

    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = f'attachment; filename="QTS_{turma.id}_{inicio:%Y%m%d}.csv"'
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["QUADRO DE TRABALHO SEMANAL (QTS)"])
    writer.writerow(["Turma", turma.nome, "Semana", f"{inicio:%d/%m/%Y} a {fim:%d/%m/%Y}"])
    writer.writerow(["Data", "Dia da semana", "Horário inicial", "Horário final", "Disciplina", "Instrutor", "Status"])
    dias = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
    for aula in aulas:
        writer.writerow([
            aula.data.strftime("%d/%m/%Y"), dias[aula.data.weekday()],
            aula.horario.hora_inicio.strftime("%H:%M"), aula.horario.hora_fim.strftime("%H:%M"),
            aula.disciplina.nome, aula.professor.nome, aula.get_status_display()
        ])
    return response


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def banco_horas_excel(request):
    import csv
    from django.http import HttpResponse

    _, _, resumo = _gestao_contexto(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = 'attachment; filename="banco_de_horas_qts.csv"'
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Turma", "Disciplina", "Horas previstas", "Horas confirmadas", "Horas restantes"])
    for carga, cumpridas, restantes in resumo:
        writer.writerow([
            str(carga.turma), str(carga.disciplina),
            f"{carga.horas_previstas:.2f}".replace(".", ","),
            f"{cumpridas:.2f}".replace(".", ","),
            f"{restantes:.2f}".replace(".", ","),
        ])
    return response


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def banco_horas_pdf(request):
    from io import BytesIO
    from django.http import HttpResponse
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    _, _, resumo = _gestao_contexto(request)
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=12*mm,
                            leftMargin=12*mm, topMargin=12*mm, bottomMargin=12*mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="BankTitle", parent=styles["Title"], textColor=colors.HexColor("#063f7a")))
    story = [
        Paragraph("POLÍCIA MILITAR DA BAHIA — QTS", styles["Heading2"]),
        Paragraph("Banco de horas por turma e disciplina", styles["BankTitle"]),
        Spacer(1, 6*mm),
    ]
    rows = [["Turma", "Disciplina", "Previstas (h)", "Confirmadas (h)", "Restantes (h)"]]
    for carga, cumpridas, restantes in resumo:
        rows.append([
            str(carga.turma), str(carga.disciplina),
            f"{carga.horas_previstas:.2f}", f"{cumpridas:.2f}", f"{restantes:.2f}"
        ])
    table = Table(rows, repeatRows=1, colWidths=[48*mm, 100*mm, 32*mm, 35*mm, 32*mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#292522")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), .5, colors.HexColor("#cbd5df")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fa")]),
        ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(table)
    doc.build(story)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="banco_de_horas_qts.pdf"'
    buffer.close()
    return response


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def editar_perfil_instrutor(request):
    from .forms import PerfilInstrutorForm
    perfil, _ = PerfilInstrutor.objects.get_or_create(usuario=request.user)
    form = PerfilInstrutorForm(request.POST or None, request.FILES or None, instance=perfil)
    formacoes_existentes = list(perfil.formacoes.all())
    linhas_formacao = []
    if request.method == "POST":
        quantidade = min(int(request.POST.get("formacao_total", "1") or 1), 20)
        erros_formacao = []
        dados_formacao = []
        for indice in range(quantidade):
            nivel = request.POST.get(f"formacao_nivel_{indice}", "").strip()
            instituicao = request.POST.get(f"formacao_instituicao_{indice}", "").strip()
            if nivel or instituicao:
                if not nivel or not instituicao:
                    erros_formacao.append(f"Preencha a formação e a instituição no item {indice + 1}.")
                else:
                    dados_formacao.append((nivel, instituicao))
        if form.is_valid() and not erros_formacao:
            perfil = form.save(commit=False)
            perfil.usuario = request.user
            perfil.save()
            perfil.formacoes.all().delete()
            for nivel, instituicao in dados_formacao:
                FormacaoAcademica.objects.create(perfil=perfil, nivel=nivel, instituicao=instituicao)
            messages.success(request, "Perfil atualizado. A Coordenação pode consultar estas informações a qualquer momento.")
            return redirect("editar_perfil_instrutor")
        for erro in erros_formacao:
            messages.error(request, erro)
        linhas_formacao = [
            {"nivel": request.POST.get(f"formacao_nivel_{i}", ""),
             "instituicao": request.POST.get(f"formacao_instituicao_{i}", "")}
            for i in range(quantidade)
        ]
    else:
        linhas_formacao = [{"nivel": item.nivel, "instituicao": item.instituicao} for item in formacoes_existentes]
        if not linhas_formacao:
            linhas_formacao = [{"nivel": "", "instituicao": ""}]
    return render(request, "perfil_instrutor.html", {
        "form": form, "perfil": perfil, "linhas_formacao": linhas_formacao,
        "opcoes_formacao": FormacaoAcademica.NIVEIS,
    })


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def perfis_instrutores_coordenacao(request):
    from django.db.models import Count
    curso = _curso_ativo(request)
    professores = Usuario.objects.filter(perfil="PROFESSOR", ativo=True, curso=curso).order_by("nome")
    for professor in professores:
        PerfilInstrutor.objects.get_or_create(usuario=professor)
    estatisticas_formacao = []
    # O percentual é calculado sobre o total de respostas de formação,
    # e não sobre o número de instrutores. Cada formação cadastrada vale uma resposta.
    base_formacoes = FormacaoAcademica.objects.filter(
        perfil__usuario__perfil="PROFESSOR",
        perfil__usuario__ativo=True,
        perfil__usuario__curso=curso,
    )
    total_com_formacao = base_formacoes.count()
    for valor, rotulo in FormacaoAcademica.NIVEIS:
        quantidade = base_formacoes.filter(nivel=valor).count()
        percentual = round(quantidade / total_com_formacao * 100, 1) if total_com_formacao else 0
        estatisticas_formacao.append({
            "nivel": rotulo,
            "quantidade": quantidade,
            "total_com_formacao": total_com_formacao,
            "percentual": percentual,
            "percentual_css": min(100, max(0, int(round(percentual)))),
        })
    return render(request, "perfis_coordenacao.html", {
        "professores": professores, "estatisticas_formacao": estatisticas_formacao,
    })


@login_required
def foto_instrutor(request, professor_id):
    """Entrega a foto apenas ao próprio instrutor ou à Coordenação."""
    from django.conf import settings
    from django.http import HttpResponseForbidden
    from django.views.static import serve

    perfil = get_object_or_404(PerfilInstrutor, usuario_id=professor_id)
    if request.user.perfil != "GESTAO" and request.user.pk != professor_id:
        return HttpResponseForbidden("Você não tem permissão para visualizar esta foto.")
    if request.user.perfil == "GESTAO" and perfil.usuario.instituicao_id != request.user.instituicao_id:
        return HttpResponseForbidden("Esta foto pertence a outra instituição.")
    if not perfil.foto:
        from django.http import Http404
        raise Http404("Foto não cadastrada.")
    return serve(request, perfil.foto.name, document_root=settings.MEDIA_ROOT)


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO")
def perfil_instrutor_coordenacao(request, professor_id):
    curso = _curso_ativo(request)
    professor = get_object_or_404(Usuario, id=professor_id, perfil="PROFESSOR", curso=curso)
    perfil, _ = PerfilInstrutor.objects.get_or_create(usuario=professor)
    return render(request, "perfil_instrutor_detalhe.html", {"professor": professor, "perfil": perfil})

    professor = get_object_or_404(Usuario, id=professor_id, perfil="PROFESSOR")
    perfil, _ = PerfilInstrutor.objects.get_or_create(usuario=professor)
    return render(request, "perfil_instrutor_detalhe.html", {"professor": professor, "perfil": perfil})


@login_required
@user_passes_test(lambda u: u.perfil == "GESTAO" or u.is_superuser)
def gestao_alunos(request):
    curso = _curso_ativo(request)
    if not curso or not (request.user.is_superuser or request.user.instituicao_id == curso.instituicao_id or request.user.instituicoes_acesso.filter(pk=curso.instituicao_id).exists()):
        messages.error(request, "Selecione um curso de uma instituição à qual seu usuário tenha acesso.")
        return redirect("gestao_dashboard")

    form = CadastroAlunoForm(request.POST or None, curso=curso)
    if request.method == "POST" and form.is_valid():
        dados = form.cleaned_data
        senha = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(14))
        ano_ingresso = dados.get("ano_ingresso") or (dados.get("data_matricula") or timezone.localdate()).year
        try:
            numero_matricula = MatriculaAluno.gerar_numero_matricula(curso.instituicao, curso, ano_ingresso)
            with transaction.atomic():
                aluno = Usuario.objects.create_user(
                    email=dados["email"], password=senha, nome=" ".join(dados["nome"].split()).title(),
                    matricula=numero_matricula, perfil="ALUNO", ativo=True,
                    is_staff=False, instituicao=curso.instituicao, curso=curso,
                    turma=dados["turmas"].first() if dados["turmas"] else None,
                )
                aluno.turmas.set(dados["turmas"])
                campos_pessoais = [
                    "nome_social", "cpf", "rg", "orgao_emissor_rg", "data_nascimento", "sexo", "nacionalidade", "naturalidade",
                    "telefone", "email_alternativo", "cep", "logradouro", "numero", "complemento", "bairro",
                    "municipio", "uf", "nome_mae", "nome_pai", "responsavel_nome", "responsavel_parentesco",
                    "responsavel_cpf", "responsavel_telefone", "responsavel_email", "observacoes",
                ]
                PerfilAluno.objects.create(usuario=aluno, **{campo: dados.get(campo) for campo in campos_pessoais})
                MatriculaAluno.objects.create(
                    aluno=aluno, instituicao=curso.instituicao, curso=curso,
                    turma=dados["turmas"].first() if dados["turmas"] else None,
                    numero_matricula=numero_matricula, ano_ingresso=ano_ingresso, ano_letivo=dados["ano_letivo"],
                    modalidade=dados["modalidade"], data_matricula=dados["data_matricula"] or timezone.localdate(),
                    observacoes=dados["observacoes"],
                )
            enviado = notificar(aluno, "Acesso ao SIGEN — Sistema de Gestão do Ensino",
                f"Olá, {aluno.nome}. Seu acesso ao SIGEN foi criado.\n\nE-mail: {aluno.email}\nSenha provisória: {senha}\n\nAcesse o sistema e altere sua senha.")
            if enviado:
                messages.success(request, f"Aluno cadastrado. Matrícula SIGEN: {numero_matricula}. Acesso enviado para {aluno.email}.")
            else:
                messages.warning(request, f"Aluno cadastrado. Matrícula SIGEN: {numero_matricula}. O e-mail não foi enviado. Senha provisória: {senha}")
            return redirect("gestao_alunos")
        except IntegrityError:
            messages.error(request, "Não foi possível concluir o cadastro: verifique os códigos institucionais e tente novamente.")
        except Exception as erro:
            from django.core.exceptions import ValidationError
            if isinstance(erro, ValidationError):
                messages.error(request, " ".join(erro.messages))
            else:
                raise

    alunos = Usuario.objects.filter(perfil="ALUNO", ativo=True, curso=curso).prefetch_related("turmas").select_related("perfil_aluno").order_by("nome")
    matriculas = MatriculaAluno.objects.filter(instituicao=curso.instituicao, curso=curso).select_related("aluno", "turma").order_by("aluno__nome")
    return render(request, "gestao_alunos.html", {
        "alunos": alunos, "matriculas": matriculas,
        "turmas": Turma.objects.filter(ativa=True, curso=curso).order_by("nome"),
        "form": form, "curso": curso,
    })


@login_required
@user_passes_test(lambda u: u.perfil == "PROFESSOR")
def professor_lancar_notas(request):
    curso = _curso_ativo(request)
    turmas = Turma.objects.filter(ativa=True, curso=curso).filter(
        Q(instrutores_vinculados=request.user) | Q(professores=request.user)
    ).distinct().order_by("nome")
    turma_id = request.POST.get("turma") or request.GET.get("turma")
    disciplina_id = request.POST.get("disciplina") or request.GET.get("disciplina")
    turma = turmas.filter(id=turma_id).first() if turma_id else turmas.first()
    disciplinas = request.user.disciplinas.filter(
        ativa=True, cargaturmadisciplina__turma=turma
    ).distinct().order_by("nome") if turma else Disciplina.objects.none()
    disciplina = disciplinas.filter(id=disciplina_id).first() if disciplina_id else disciplinas.first()
    alunos = Usuario.objects.filter(perfil="ALUNO", ativo=True, curso=curso).filter(
        Q(turmas=turma) | Q(turma=turma)
    ).distinct().order_by("nome") if turma else Usuario.objects.none()

    if request.method == "POST" and request.POST.get("acao") == "salvar_nota":
        aluno = alunos.filter(id=request.POST.get("aluno")).first()
        avaliacao = request.POST.get("avaliacao", "").strip()
        try:
            from decimal import Decimal, InvalidOperation
            valor = Decimal(request.POST.get("nota", "").strip().replace(",", "."))
            if not valor.is_finite():
                valor = None
        except (InvalidOperation, TypeError, ValueError):
            valor = None
        try:
            data_nota = date.fromisoformat(request.POST.get("data", "")) if request.POST.get("data") else timezone.localdate()
        except (TypeError, ValueError):
            data_nota = None
        if (not turma or not disciplina or not aluno or not avaliacao
                or valor is None or valor < 0 or valor > 10 or data_nota is None):
            messages.error(request, "Confira os campos. A nota deve estar entre 0 e 10, a data deve ser válida e o aluno deve pertencer à turma selecionada.")
        else:
            Nota.objects.update_or_create(
                aluno=aluno, turma=turma, disciplina=disciplina, avaliacao=avaliacao,
                defaults={"professor": request.user, "nota": valor,
                    "data": data_nota,
                    "observacao": request.POST.get("observacao", "").strip()}
            )
            messages.success(request, f"Nota de {aluno.nome} registrada/atualizada.")
            return redirect(f"{request.path}?turma={turma.id}&disciplina={disciplina.id}")
    notas = Nota.objects.filter(professor=request.user)
    if turma:
        notas = notas.filter(turma=turma)
    if disciplina:
        notas = notas.filter(disciplina=disciplina)
    notas = notas.select_related("aluno", "turma", "disciplina").order_by("-data", "aluno__nome")
    return render(request, "professor_notas.html", {
        "turmas": turmas, "turma_selecionada": turma, "disciplinas": disciplinas,
        "disciplina_selecionada": disciplina, "alunos": alunos, "notas": notas,
        "hoje": timezone.localdate(),
    })


@login_required
@user_passes_test(lambda u: u.perfil == "ALUNO")
def aluno_portal(request):
    # O aluno só consulta turmas vinculadas ao próprio cadastro e ao seu curso.
    curso = _curso_ativo(request)
    turmas = Turma.objects.filter(ativa=True, curso=curso).filter(
        Q(id__in=request.user.turmas.values_list("id", flat=True)) | Q(id=request.user.turma_id)
    ).distinct().order_by("nome")
    notas = Nota.objects.filter(aluno=request.user).select_related(
        "turma", "disciplina", "professor"
    ).order_by("-data", "disciplina__nome")

    resumo = []
    cargas = CargaTurmaDisciplina.objects.filter(
        turma__in=turmas
    ).select_related("turma", "disciplina").order_by("turma__nome", "disciplina__nome")
    from decimal import Decimal
    for carga in cargas:
        itens = list(notas.filter(turma=carga.turma, disciplina=carga.disciplina))
        media = (sum((n.nota for n in itens), Decimal("0")) / len(itens)) if itens else None
        resumo.append({"carga": carga, "notas": itens, "media": media})

    # O QTS só fica visível ao aluno depois que a Coordenação confirma/publica
    # pelo menos uma aula da turma. Somente aulas confirmadas são exibidas.
    aulas_publicadas = Aula.objects.filter(
        turma__in=turmas, status="CONFIRMADA"
    ).select_related("turma", "disciplina", "professor", "horario").order_by(
        "data", "horario__hora_inicio"
    )
    qts_disponivel = aulas_publicadas.exists()
    return render(request, "aluno_portal.html", {
        "turmas": turmas, "resumo": resumo, "total_notas": notas.count(),
        "qts_disponivel": qts_disponivel,
        "aulas_publicadas": aulas_publicadas,
        "perfil_aluno": PerfilAluno.objects.filter(usuario=request.user).first(),
        "matriculas_academicas": MatriculaAluno.objects.filter(aluno=request.user).select_related("instituicao", "curso", "turma"),
    })
