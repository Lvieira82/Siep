from datetime import date, datetime, time, timedelta
from io import BytesIO
from pathlib import Path
from html import escape

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image

from .models import Aula, Horario, Turma, InstrutorChefe


DIAS_PT = ["SEGUNDA-FEIRA", "TERÇA-FEIRA", "QUARTA-FEIRA", "QUINTA-FEIRA", "SEXTA-FEIRA"]


def nome_feriado(data):
    """Consulta feriados nacionais e estaduais da Bahia."""
    try:
        import holidays
        calendario = holidays.country_holidays("BR", subdiv="BA", years=[data.year])
        return calendario.get(data)
    except Exception:
        return None


def _p(texto, estilo):
    return Paragraph(texto, estilo)


def _imagem_logo(nome, largura, altura):
    """Carrega uma das logos versionadas no próprio repositório."""
    caminho = Path(settings.BASE_DIR) / "static" / "logos" / nome
    if not caminho.exists():
        # Fallback para deployments que apontam BASE_DIR para outro nível.
        caminho = Path(__file__).resolve().parent.parent / "static" / "logos" / nome
    if not caminho.exists():
        return ""
    imagem = Image(str(caminho), width=largura, height=altura, kind="proportional")
    imagem.hAlign = "CENTER"
    return imagem


def gerar_pdf_qts(request):
    curso_id = request.session.get("qts_curso_id") or request.user.curso_id
    turma = get_object_or_404(Turma, id=request.GET.get("turma_id"), ativa=True, curso_id=curso_id)
    chefe = InstrutorChefe.objects.order_by("-id").first()
    try:
        referencia = date.fromisoformat(request.GET.get("semana", ""))
    except (TypeError, ValueError):
        referencia = timezone.localdate()

    inicio = referencia - timedelta(days=referencia.weekday())
    dias = [inicio + timedelta(days=i) for i in range(5)]
    fim = dias[-1]
    horarios = list(Horario.objects.filter(ativo=True).order_by("hora_inicio", "hora_fim", "dia_semana"))
    aulas = Aula.objects.filter(turma=turma, data__range=(inicio, fim)).exclude(
        status="EXCLUIDA"
    ).select_related("disciplina", "professor", "horario")
    mapa = {(a.data, a.horario.hora_inicio, a.horario.hora_fim): a for a in aulas}
    faixas = {
        (time(10, 0), time(10, 20)): "INTERVALO",
        (time(12, 0), time(13, 30)): "INTERVALO - ALMOÇO",
        (time(16, 0), time(16, 20)): "INTERVALO",
    }
    # Garante as três faixas oficiais mesmo se não houver registro de horário no banco.
    blocos = sorted({(h.hora_inicio, h.hora_fim) for h in horarios} | set(faixas))

    buffer = BytesIO()
    page = landscape(A4)
    doc = SimpleDocTemplate(
        buffer, pagesize=page, rightMargin=10*mm, leftMargin=10*mm,
        topMargin=5*mm, bottomMargin=5*mm, title="Quadro de Trabalho Semanal - QTS"
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Oficial", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=7, leading=8, alignment=1, textColor=colors.black))
    styles.add(ParagraphStyle(name="OficialTitulo", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=8, leading=9, alignment=1, textColor=colors.black))
    styles.add(ParagraphStyle(name="Celula", parent=styles["Normal"], fontName="Helvetica",
        fontSize=6.2, leading=7, alignment=1, textColor=colors.black))
    styles.add(ParagraphStyle(name="CelulaNegrito", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=6.2, leading=7, alignment=1, textColor=colors.black))
    styles.add(ParagraphStyle(name="Hora", parent=styles["Normal"], fontName="Helvetica",
        fontSize=6.2, leading=7, alignment=1))
    styles.add(ParagraphStyle(name="Assinatura", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=7, leading=9, alignment=1))

    largura_util = page[0] - 20*mm
    lateral = 25*mm
    centro_largura = largura_util - 2*lateral
    visto = Table([[_p("VISTO<br/><br/>EM: ____/____/______", styles["Celula"])]],
        colWidths=[lateral], rowHeights=[20*mm])
    visto.setStyle(TableStyle([
        ("BOX",(0,0),(-1,-1),0.7,colors.black), ("VALIGN",(0,0),(-1,-1),"TOP"),
        ("TOPPADDING",(0,0),(-1,-1),2), ("LEFTPADDING",(0,0),(-1,-1),1),
        ("RIGHTPADDING",(0,0),(-1,-1),1)
    ]))

    # Cabeçalho institucional sem linhas horizontais entre os três títulos.
    logo_pm = _imagem_logo("logo_pmba.png", 19*mm, 16*mm)
    logo_cfap = _imagem_logo("cfap.png", 19*mm, 16*mm)
    textos_centro = Table([
        [_p("POLÍCIA MILITAR DA BAHIA", styles["OficialTitulo"])],
        [_p("CENTRO DE FORMAÇÃO E APERFEIÇOAMENTO DE PRAÇAS", styles["Oficial"])],
        [_p("CURSO DE FORMAÇÃO DE SARGENTOS PM / 2025 - MÓDULO II", styles["Oficial"])],
    ], colWidths=[centro_largura - 38*mm], rowHeights=[5*mm, 5*mm, 5*mm])
    textos_centro.setStyle(TableStyle([
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"), ("ALIGN",(0,0),(-1,-1),"CENTER"),
        ("LEFTPADDING",(0,0),(-1,-1),0), ("RIGHTPADDING",(0,0),(-1,-1),0),
        ("TOPPADDING",(0,0),(-1,-1),0), ("BOTTOMPADDING",(0,0),(-1,-1),0),
    ]))
    cabecalho_superior = Table(
        [[logo_pm, textos_centro, logo_cfap]],
        colWidths=[19*mm, centro_largura - 38*mm, 19*mm],
        rowHeights=[15*mm]
    )
    cabecalho_superior.setStyle(TableStyle([
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"), ("ALIGN",(0,0),(-1,-1),"CENTER"),
        ("LEFTPADDING",(0,0),(-1,-1),0), ("RIGHTPADDING",(0,0),(-1,-1),0),
        ("TOPPADDING",(0,0),(-1,-1),0), ("BOTTOMPADDING",(0,0),(-1,-1),0),
    ]))
    turma_titulo = _p(escape(turma.nome).upper(), styles["OficialTitulo"])
    centro = Table([
        [cabecalho_superior],
        [turma_titulo],
    ], colWidths=[centro_largura], rowHeights=[15*mm, 5*mm])
    centro.setStyle(TableStyle([
        ("BOX",(0,0),(-1,-1),0.7,colors.black),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ("ALIGN",(0,0),(-1,-1),"CENTER"),
        ("LEFTPADDING",(0,0),(-1,-1),1), ("RIGHTPADDING",(0,0),(-1,-1),1),
        ("TOPPADDING",(0,0),(-1,-1),0), ("BOTTOMPADDING",(0,0),(-1,-1),0),
    ]))
    confere = Table([[_p("CONFERE<br/><br/>EM: ____/____/______<br/><b>Chefe da CAC</b>", styles["Celula"])]],
        colWidths=[lateral], rowHeights=[20*mm])
    confere.setStyle(TableStyle([
        ("BOX",(0,0),(-1,-1),0.7,colors.black), ("VALIGN",(0,0),(-1,-1),"TOP"),
        ("TOPPADDING",(0,0),(-1,-1),2), ("LEFTPADDING",(0,0),(-1,-1),1),
        ("RIGHTPADDING",(0,0),(-1,-1),1)
    ]))
    cabecalho = Table([[visto, centro, confere]], colWidths=[lateral, centro_largura, lateral])
    cabecalho.setStyle(TableStyle([
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"), ("LEFTPADDING",(0,0),(-1,-1),0),
        ("RIGHTPADDING",(0,0),(-1,-1),0), ("TOPPADDING",(0,0),(-1,-1),0),
        ("BOTTOMPADDING",(0,0),(-1,-1),0)
    ]))
    story = [cabecalho, Spacer(1, 1.5*mm)]

    dados = [
        [_p("DIA", styles["Oficial"])] + [_p(DIAS_PT[d.weekday()], styles["Oficial"]) for d in dias],
        [_p("", styles["Oficial"])] + [_p(d.strftime("%d/%m/%y"), styles["Oficial"]) for d in dias],
        [_p("HORÁRIO", styles["Oficial"])] + [_p("FORMATURA DIÁRIA", styles["CelulaNegrito"]) for _ in dias],
    ]
    estilos_fundo = []
    fundos_celulas = []
    for hi, hf in blocos:
        if (hi, hf) in faixas:
            # Mantém o horário na primeira coluna e mescla o nome do intervalo sobre os cinco dias.
            dados.append([_p(f"{hi:%Hh%M} - {hf:%Hh%M}", styles["Hora"])] + [_p(faixas[(hi, hf)], styles["CelulaNegrito"])] + [""]*4)
            estilos_fundo.append((len(dados)-1, "intervalo"))
            continue
        linha = [_p(f"{hi:%Hh%M} - {hf:%Hh%M}", styles["Hora"])]
        for dia in dias:
            feriado = nome_feriado(dia)
            aula = mapa.get((dia, hi, hf))
            existe = any(h.dia_semana == dia.weekday() and h.hora_inicio == hi and h.hora_fim == hf for h in horarios)
            if feriado:
                texto = f"<b>FERIADO</b><br/>{escape(str(feriado))}"
                linha.append(_p(texto, styles["CelulaNegrito"]))
            elif aula:
                nome_disciplina = aula.disciplina.nome.upper()
                texto = f"<b>{escape(nome_disciplina)}</b><br/>{escape(aula.professor.nome.title())}"
                if aula.status != "CONFIRMADA":
                    texto += "<br/><font size='5'>PENDENTE</font>"
                linha.append(_p(texto, styles["Celula"]))
                if "PALESTRA DPS" in nome_disciplina:
                    fundos_celulas.append((len(dados), len(linha)-1, colors.HexColor("#ffc000")))
            else:
                texto = "<b>LIVRE DE CARGA HORÁRIA</b>" if existe else ""
                linha.append(_p(texto, styles["CelulaNegrito"]) if texto else "")
                if texto:
                    fundos_celulas.append((len(dados), len(linha)-1, colors.HexColor("#c5d9f1")))
        dados.append(linha)

    largura_hora = 23*mm
    largura_dia = (largura_util - largura_hora) / 5
    alturas = [5*mm, 5*mm, 5*mm]
    for hi, hf in blocos:
        alturas.append(5*mm if (hi, hf) in faixas else 10*mm)
    grade = Table(dados, colWidths=[largura_hora] + [largura_dia]*5, rowHeights=alturas, repeatRows=3)
    comandos = [
        ("GRID",(0,0),(-1,-1),0.7,colors.black),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ("ALIGN",(0,0),(-1,-1),"CENTER"),
        ("LEFTPADDING",(0,0),(-1,-1),1.5), ("RIGHTPADDING",(0,0),(-1,-1),1.5),
        ("TOPPADDING",(0,0),(-1,-1),1), ("BOTTOMPADDING",(0,0),(-1,-1),1),
        ("BACKGROUND",(0,2),(-1,2),colors.HexColor("#bfbfbf")),
    ]
    for idx, tipo in estilos_fundo:
        comandos += [
            ("SPAN",(1,idx),(-1,idx)),
            ("BACKGROUND",(0,idx),(-1,idx),colors.HexColor("#bfbfbf")),
        ]
    for idx, (hi, hf) in enumerate(blocos, start=3):
        if (hi, hf) not in faixas:
            for coluna, dia in enumerate(dias, start=1):
                if nome_feriado(dia):
                    comandos.append(("BACKGROUND",(coluna,idx),(coluna,idx),colors.HexColor("#fce4d6")))
    for linha_idx, coluna_idx, cor in fundos_celulas:
        comandos.append(("BACKGROUND", (coluna_idx, linha_idx), (coluna_idx, linha_idx), cor))
    grade.setStyle(TableStyle(comandos))
    story.extend([grade, Spacer(1, 8*mm)])

    nome_chefe = escape(chefe.nome) if chefe else "INSTRUTOR-CHEFE NÃO CADASTRADO"
    graduacao = escape(chefe.graduacao) if chefe else ""
    assinatura = Table([[
        _p(f"{nome_chefe} - {graduacao}<br/><b>INSTRUTOR CHEFE</b>", styles["Assinatura"])
    ]], colWidths=[largura_util], rowHeights=[10*mm])
    assinatura.setStyle(TableStyle([
        ("ALIGN",(0,0),(-1,-1),"CENTER"), ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ("LEFTPADDING",(0,0),(-1,-1),0), ("RIGHTPADDING",(0,0),(-1,-1),0),
        ("TOPPADDING",(0,0),(-1,-1),0), ("BOTTOMPADDING",(0,0),(-1,-1),0)
    ]))
    story.append(assinatura)
    doc.build(story)

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    modo = request.GET.get("modo", "salvar")
    response["Content-Disposition"] = (
        "inline; filename=QTS.pdf" if modo == "imprimir"
        else "attachment; filename=QTS.pdf"
    )
    buffer.close()
    return response
