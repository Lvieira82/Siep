from django.contrib import admin
from django.urls import path
from django.contrib.auth.views import LogoutView
from django.conf import settings
from django.conf.urls.static import static
from core import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", views.login_view, name="login"),
    path("senha/recuperar/", views.recuperar_senha, name="recuperar_senha"),
    path("senha/redefinir/<uidb64>/<token>/", views.redefinir_senha, name="redefinir_senha"),
    path("professor/alterar-senha/", views.alterar_senha, name="alterar_senha"),
    path("entrada/", views.entrada, name="entrada"),
    path("instituicao/<slug:slug>/", views.cursos_instituicao, name="cursos_instituicao"),
    path("curso/<int:curso_id>/selecionar/", views.selecionar_curso, name="selecionar_curso"),
    path("gestao/cursos/", views.gerenciar_cursos, name="gerenciar_cursos"),
    path("gestao/alunos/", views.gestao_alunos, name="gestao_alunos"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("professor/qts/", views.professor_qts, name="professor_qts"),
    path("professor/notas/", views.professor_lancar_notas, name="professor_lancar_notas"),
    path("aluno/", views.aluno_portal, name="aluno_portal"),
    path("professor/perfil/", views.editar_perfil_instrutor, name="editar_perfil_instrutor"),
    path("gestao/perfis/", views.perfis_instrutores_coordenacao, name="perfis_instrutores_coordenacao"),
    path("gestao/perfis/<int:professor_id>/", views.perfil_instrutor_coordenacao, name="perfil_instrutor_coordenacao"),
    path("professor/<int:professor_id>/foto/", views.foto_instrutor, name="foto_instrutor"),
    path("professor/confirmar-agendamento/", views.confirmar_agendamento, name="confirmar_agendamento"),
    path("professor/reabrir-agendamento/", views.reabrir_agendamento, name="reabrir_agendamento"),
    path("professor/excluir-agendamento/", views.excluir_agendamento, name="excluir_agendamento"),
    path("professor/marcar/", views.marcar_aula, name="marcar_aula"),
    path("professor/desmarcar/<int:aula_id>/", views.desmarcar_aula, name="desmarcar_aula"),
    path("professor/disponibilidade/", views.indicar_disponibilidade, name="indicar_disponibilidade"),
    path("gestao/", views.gestao_dashboard, name="gestao_dashboard"),
    path("gestao/professores/", views.cadastro_professor, name="cadastro_professor"),
    path("gestao/professores/<int:professor_id>/editar/", views.editar_professor, name="editar_professor"),
    path("gestao/professores/<int:professor_id>/excluir/", views.excluir_professor, name="excluir_professor"),
    path("gestao/turmas/", views.cadastro_turmas, name="cadastro_turmas"),
    path("gestao/disciplinas/", views.cadastro_disciplinas, name="cadastro_disciplinas"),
    path("gestao/disciplinas/pdf/", views.disciplinas_pdf, name="disciplinas_pdf"),
    path("gestao/disciplinas/excel/", views.disciplinas_excel, name="disciplinas_excel"),
    path("gestao/acompanhamento/", views.acompanhamento_professores, name="acompanhamento_professores"),
    path("gestao/disponibilidades/", views.disponibilidades, name="disponibilidades"),
    path("gestao/disponibilidades/<int:disponibilidade_id>/atender/", views.atender_disponibilidade, name="atender_disponibilidade"),
    path("gestao/disponibilidades/<int:disponibilidade_id>/cancelar/", views.cancelar_disponibilidade, name="cancelar_disponibilidade"),
    path("gestao/qts-andamento/", views.qts_andamento, name="qts_andamento"),
    path("gestao/relatorios/", views.relatorios, name="relatorios"),
    path("gestao/instrutor-chefe/", views.cadastro_instrutor_chefe, name="cadastro_instrutor_chefe"),
    path("gestao/qts/pdf/", views.imprimir_qts_pdf, name="imprimir_qts_pdf"),
    path("gestao/qts/excel/", views.exportar_qts_excel, name="exportar_qts_excel"),
    path("gestao/banco-horas/pdf/", views.banco_horas_pdf, name="banco_horas_pdf"),
    path("gestao/banco-horas/excel/", views.banco_horas_excel, name="banco_horas_excel"),
    path("gestao/confirmar/<int:aula_id>/", views.confirmar_aula, name="confirmar_aula"),
    path("gestao/excluir/<int:aula_id>/", views.excluir_aula, name="excluir_aula"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
