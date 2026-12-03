from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from core.models import *
from datetime import time, date

class Command(BaseCommand):
    help="Cria dados de demonstração do QTS"
    def handle(self,*args,**kwargs):
        U=get_user_model()
        prof,_=U.objects.get_or_create(email="professor@qts.local",defaults={"nome":"Cap PM Professor","perfil":"PROFESSOR"})
        prof.set_password("123456"); prof.save()
        gest,_=U.objects.get_or_create(email="gestao@qts.local",defaults={"nome":"Gestão QTS","perfil":"GESTAO"})
        gest.nome = "Gestão QTS"
        gest.perfil = "GESTAO"
        gest.ativo = True
        gest.is_staff = True
        gest.is_superuser = True
        gest.set_password("123456")
        gest.save()
        periodo,_=PeriodoQTS.objects.get_or_create(inicio=date(2026,10,1),fim=date(2026,10,31),defaults={"ativo":True})
        periodo.ativo=True;periodo.save()
        nomes=["1º Pelotão - Turma A","2º Pelotão - Turma B","3º Pelotão - Turma C","4º Pelotão - Turma D","5º Pelotão - Turma E"]
        turmas=[]
        for n in nomes: turmas.append(Turma.objects.get_or_create(nome=n)[0])
        ds=["PRESERVAÇÃO E VALORIZAÇÃO DA PROVA","DEFESA PESSOAL E USO DIF. DA FORÇA","PALESTRA DPS","ÉTICA, CIDADANIA E COMBATE À CORRUPÇÃO POLICIAL","ORDEM UNIDA","FEITOS INVESTIGATÓRIOS II","ARMAMENTO E TIRO - VPM","POG II","COMPORTAMENTO DE AUTOPROTEÇÃO","EDUCAÇÃO FÍSICA"]
        for n in ds: Disciplina.objects.get_or_create(nome=n)
        disciplinas=list(Disciplina.objects.all())
        prof.turma = turmas[0]
        prof.save(update_fields=["turma"])
        prof.disciplinas.set(disciplinas[:2])
        for t in turmas:
            for d in disciplinas[:6]:
                CargaTurmaDisciplina.objects.get_or_create(turma=t,disciplina=d,defaults={"carga_prevista_minutos":300})
        for dia in range(5):
            for ini,fim in [(time(7,30),time(8,20)),(time(8,20),time(9,10)),(time(9,10),time(10,0)),(time(10,20),time(11,10)),(time(11,10),time(12,0)),(time(13,30),time(14,20)),(time(14,20),time(15,10)),(time(15,10),time(16,0)),(time(16,20),time(17,10)),(time(17,10),time(18,0))]:
                Horario.objects.get_or_create(dia_semana=dia,hora_inicio=ini,hora_fim=fim)
        self.stdout.write(self.style.SUCCESS("Demo criada. professor@qts.local / 123456 | gestao@qts.local / 123456"))
