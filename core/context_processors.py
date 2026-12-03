from .models import InstituicaoEnsino, Curso


def instituicao_atual(request):
    """Disponibiliza a unidade escolhida no fluxo de acesso em todos os templates."""
    instituicao_id = request.session.get("qts_instituicao_id")
    instituicao = None
    if instituicao_id:
        instituicao = InstituicaoEnsino.objects.filter(id=instituicao_id, ativa=True).first()
    if instituicao is None and getattr(request, "user", None) and request.user.is_authenticated:
        instituicao = request.user.instituicao
        if instituicao is None and request.user.curso_id:
            instituicao = request.user.curso.instituicao
    curso_id = request.session.get("qts_curso_id")
    curso = Curso.objects.filter(id=curso_id, instituicao=instituicao, ativo=True).first() if curso_id and instituicao else None
    return {"instituicao_atual": instituicao, "curso_atual": curso}
