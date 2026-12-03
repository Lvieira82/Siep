from django.contrib import admin
from .models import *


@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ("email", "nome", "perfil", "instituicao", "ativo", "is_staff")
    list_filter = ("perfil", "instituicao", "ativo", "is_staff")
    search_fields = ("email", "nome", "matricula")
    filter_horizontal = ("instituicoes_acesso", "turmas", "disciplinas", "groups", "user_permissions")


for model in [PerfilInstrutor, PeriodoQTS, Turma, Disciplina, CargaTurmaDisciplina,
              Horario, Aula, Notificacao, InstituicaoEnsino, Curso, Disponibilidade,
              FormacaoAcademica, ConfirmacaoAgendamento, InstrutorChefe, Nota, PerfilAluno, MatriculaAluno]:
    try:
        admin.site.register(model)
    except admin.sites.AlreadyRegistered:
        pass
