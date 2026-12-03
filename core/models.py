from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.db import models
from django.utils import timezone

class InstituicaoEnsino(models.Model):
    """Unidade de ensino da PMBA que administra cursos independentes."""
    nome = models.CharField(max_length=160, unique=True)
    sigla = models.CharField(max_length=20, unique=True)
    codigo = models.CharField(max_length=2, unique=True, blank=True, help_text="Código alfanumérico de 2 caracteres usado na matrícula do aluno.")
    slug = models.SlugField(max_length=40, unique=True)
    descricao = models.CharField(max_length=250, blank=True)
    ativa = models.BooleanField(default=True)
    logo = models.ImageField(upload_to="instituicoes/", blank=True, null=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "instituição de ensino"
        verbose_name_plural = "instituições de ensino"

    def __str__(self):
        return f"{self.sigla} — {self.nome}"


class Curso(models.Model):
    instituicao = models.ForeignKey(InstituicaoEnsino, on_delete=models.PROTECT, related_name="cursos")
    nome = models.CharField(max_length=180)
    codigo = models.CharField(max_length=2, blank=True, help_text="Código alfanumérico de 2 caracteres para identificar o curso/série na matrícula.")
    descricao = models.TextField(blank=True)
    ativo = models.BooleanField(default=True)
    data_inicio = models.DateField(null=True, blank=True)
    data_fim = models.DateField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nome"]
        constraints = [
            models.UniqueConstraint(fields=["instituicao", "nome"], name="uniq_curso_por_instituicao"),
            models.UniqueConstraint(fields=["instituicao", "codigo"], condition=~models.Q(codigo=""), name="uniq_codigo_curso_instituicao")
        ]

    def __str__(self):
        return f"{self.nome} — {self.instituicao.sigla}"


class UsuarioManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("E-mail obrigatório")
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password or "Trocar@123")
        user.save(using=self._db)
        return user
    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("perfil", "GESTAO")
        return self.create_user(email, password, **extra)

class Usuario(AbstractBaseUser, PermissionsMixin):
    PERFIS = [("PROFESSOR","Instrutor"),("ALUNO","Aluno"),("GESTAO","Coordenação")]
    email = models.EmailField(unique=True)
    nome = models.CharField(max_length=150)
    instituicao = models.ForeignKey(InstituicaoEnsino, null=True, blank=True, on_delete=models.PROTECT, related_name="usuarios")
    instituicoes_acesso = models.ManyToManyField(InstituicaoEnsino, blank=True, related_name="usuarios_autorizados", help_text="Instituições nas quais este usuário pode entrar. A instituição principal acima é mantida para compatibilidade.")
    curso = models.ForeignKey(Curso, null=True, blank=True, on_delete=models.PROTECT, related_name="usuarios")
    matricula = models.CharField(max_length=40, blank=True)
    turma = models.ForeignKey("Turma", null=True, blank=True, on_delete=models.SET_NULL, related_name="professores")
    turmas = models.ManyToManyField("Turma", blank=True, related_name="instrutores_vinculados")
    disciplinas = models.ManyToManyField("Disciplina", blank=True, related_name="professores")
    perfil = models.CharField(max_length=20, choices=PERFIS, default="PROFESSOR")
    ativo = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    USERNAME_FIELD = "email"
    objects = UsuarioManager()
    def __str__(self): return f"{self.nome} <{self.email}>"

class PerfilInstrutor(models.Model):
    usuario = models.OneToOneField(Usuario, on_delete=models.CASCADE, related_name="dados_perfil")
    foto = models.ImageField(upload_to="perfis_instrutores/", blank=True, null=True)
    telefone = models.CharField(max_length=30, blank=True)
    data_nascimento = models.DateField(blank=True, null=True)
    endereco = models.CharField(max_length=250, blank=True)
    formacao_academica = models.TextField(blank=True, help_text="Graduação, pós-graduação e outras formações.")
    cursos_certificacoes = models.TextField(blank=True)
    experiencia_profissional = models.TextField(blank=True)
    outras_informacoes = models.TextField(blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    def __str__(self): return f"Perfil de {self.usuario.nome}"

class PeriodoQTS(models.Model):
    curso = models.ForeignKey(Curso, null=True, blank=True, on_delete=models.PROTECT, related_name="periodos_qts")
    TIPO_PERIODO = [
        ("SEMANA", "Uma semana"),
        ("QUINZENA", "Duas semanas"),
        ("MES", "Um mês"),
        ("PERSONALIZADO", "Datas personalizadas"),
    ]
    inicio = models.DateField()
    fim = models.DateField()
    tipo_periodo = models.CharField(max_length=20, choices=TIPO_PERIODO, default="MES")
    abertura_preenchimento = models.DateTimeField(null=True, blank=True)
    fechamento_preenchimento = models.DateTimeField(null=True, blank=True)
    MODOS = [("LIVRE", "Modo Livre"), ("RESTRITIVO", "Modo Restritivo")]
    modo = models.CharField(max_length=15, choices=MODOS, default="LIVRE")
    min_aulas_semana = models.PositiveIntegerField(default=0, help_text="Mínimo de aulas por semana para finalizar o QTS.")
    max_aulas_dia = models.PositiveIntegerField(null=True, blank=True, default=None)
    max_aulas_semana = models.PositiveIntegerField(null=True, blank=True, default=None)
    # Campo legado preservado para compatibilidade com períodos anteriores.
    max_aulas_seguidas = models.PositiveIntegerField(null=True, blank=True, default=None)
    ativo = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    def aberto(self):
        agora = timezone.localtime()
        if not self.ativo or not (self.inicio <= timezone.localdate() <= self.fim):
            return False
        if self.abertura_preenchimento and agora < self.abertura_preenchimento:
            return False
        if self.fechamento_preenchimento and agora > self.fechamento_preenchimento:
            return False
        return True
    def __str__(self): return f"{self.inicio:%d/%m/%Y} a {self.fim:%d/%m/%Y}"

class Turma(models.Model):
    curso = models.ForeignKey(Curso, null=True, blank=True, on_delete=models.PROTECT, related_name="turmas")
    nome = models.CharField(max_length=100)
    ativa = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["curso", "nome"], name="uniq_turma_nome_curso")]
    def __str__(self): return self.nome

class Disciplina(models.Model):
    curso = models.ForeignKey(Curso, null=True, blank=True, on_delete=models.PROTECT, related_name="disciplinas")
    nome = models.CharField(max_length=150)
    codigo = models.CharField(max_length=30, blank=True)
    carga_horaria_total_minutos = models.PositiveIntegerField(default=0, verbose_name="Carga horária total (minutos)")
    turmas = models.ManyToManyField(Turma, through="CargaTurmaDisciplina")
    ativa = models.BooleanField(default=True)
    @property
    def carga_horaria_total(self):
        return self.carga_horaria_total_minutos / 60
    def __str__(self): return self.nome

class CargaTurmaDisciplina(models.Model):
    turma = models.ForeignKey(Turma, on_delete=models.CASCADE)
    disciplina = models.ForeignKey(Disciplina, on_delete=models.CASCADE)
    carga_prevista_minutos = models.PositiveIntegerField(default=0)
    # Limites configurados pela Coordenação para esta turma/disciplina.
    # Valor nulo significa que não há limite para aquele critério.
    limite_aulas_dia = models.PositiveIntegerField(null=True, blank=True, default=2)
    limite_aulas_semana = models.PositiveIntegerField(null=True, blank=True, default=4)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["turma","disciplina"], name="uniq_turma_disciplina")]
    @property
    def horas_previstas(self):
        return self.carga_prevista_minutos / 60

class Horario(models.Model):
    dia_semana = models.PositiveSmallIntegerField(choices=[
        (0,"Segunda"),(1,"Terça"),(2,"Quarta"),(3,"Quinta"),(4,"Sexta")
    ])
    hora_inicio = models.TimeField()
    hora_fim = models.TimeField()
    ativo = models.BooleanField(default=True)
    def duracao_minutos(self):
        from datetime import datetime
        a=datetime.combine(datetime.today(), self.hora_inicio)
        b=datetime.combine(datetime.today(), self.hora_fim)
        return int((b-a).total_seconds()/60)
    def __str__(self): return f"{self.get_dia_semana_display()} {self.hora_inicio:%H:%M}-{self.hora_fim:%H:%M}"

class Aula(models.Model):
    STATUS = [("MARCADA","Marcada"),("CONFIRMADA","Confirmada"),("EXCLUIDA","Excluída")]
    turma = models.ForeignKey(Turma, on_delete=models.PROTECT)
    disciplina = models.ForeignKey(Disciplina, on_delete=models.PROTECT)
    professor = models.ForeignKey(Usuario, on_delete=models.PROTECT, limit_choices_to={"perfil":"PROFESSOR"})
    horario = models.ForeignKey(Horario, on_delete=models.PROTECT)
    data = models.DateField()
    status = models.CharField(max_length=15, choices=STATUS, default="MARCADA")
    observacao = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    confirmado_em = models.DateTimeField(null=True, blank=True)
    confirmado_por = models.ForeignKey(Usuario, null=True, blank=True, related_name="aulas_confirmadas", on_delete=models.SET_NULL)
    documento_assinado = models.BooleanField(default=False)
    excedente_autorizado = models.BooleanField(default=False)
    substituida_de = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="substituicoes")
    class Meta:
        constraints = [models.UniqueConstraint(fields=["turma","horario","data"], condition=models.Q(status__in=["MARCADA","CONFIRMADA"]), name="uniq_slot_qts_ativo")]
    @property
    def minutos(self):
        # Cada registro de aula no QTS equivale a uma hora-aula.
        return 60

class Notificacao(models.Model):
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE)
    assunto = models.CharField(max_length=200)
    mensagem = models.TextField()
    lida = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)

class Disponibilidade(models.Model):
    STATUS = [("PENDENTE", "Pendente"),("ATENDIDA", "Atendida"),("CANCELADA", "Cancelada")]
    professor = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="disponibilidades")
    turma = models.ForeignKey(Turma, on_delete=models.PROTECT)
    disciplina = models.ForeignKey(Disciplina, on_delete=models.PROTECT)
    horario = models.ForeignKey(Horario, on_delete=models.PROTECT)
    data = models.DateField()
    observacao = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUS, default="PENDENTE")
    criado_em = models.DateTimeField(auto_now_add=True)
    atendido_em = models.DateTimeField(null=True, blank=True)
    atendido_por = models.ForeignKey(Usuario, null=True, blank=True, related_name="disponibilidades_atendidas", on_delete=models.SET_NULL)
    class Meta:
        ordering = ["data", "horario__hora_inicio", "-criado_em"]
    def __str__(self):
        return f"{self.professor.nome} - {self.data:%d/%m/%Y} - {self.horario}"


class FormacaoAcademica(models.Model):
    NIVEIS = [
        ("ENSINO_MEDIO", "Ensino Médio"),
        ("GRADUACAO", "Graduação"),
        ("ESPECIALIZACAO", "Especialização"),
        ("POS_GRADUACAO", "Pós-graduação"),
        ("MESTRADO", "Mestrado"),
        ("DOUTORADO", "Doutorado"),
        ("POS_DOUTORADO", "Pós-doutorado"),
    ]
    perfil = models.ForeignKey(PerfilInstrutor, on_delete=models.CASCADE, related_name="formacoes")
    nivel = models.CharField(max_length=30, choices=NIVEIS)
    instituicao = models.CharField(max_length=200)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.get_nivel_display()} — {self.instituicao}"


class ConfirmacaoAgendamento(models.Model):
    """Registra que o instrutor concluiu o preenchimento do QTS no período."""
    professor = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="qts_confirmados")
    periodo = models.ForeignKey(PeriodoQTS, on_delete=models.CASCADE, related_name="confirmacoes_agendamento")
    confirmado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["professor", "periodo"], name="uniq_confirmacao_qts_professor_periodo")
        ]
        ordering = ["-confirmado_em"]

    def __str__(self):
        return f"QTS confirmado por {self.professor.nome} — {self.periodo}"


class InstrutorChefe(models.Model):
    """Cadastro do instrutor-chefe atualmente responsável pela assinatura do QTS."""
    GRADUACOES = [
        ("Ten PM", "Ten PM"),
        ("Cap PM", "Cap PM"),
        ("Maj PM", "Maj PM"),
        ("Ten Cel PM", "Ten Cel PM"),
        ("Cel PM", "Cel PM"),
    ]
    nome = models.CharField(max_length=150)
    # Campo legado mantido para preservar cadastros existentes; não é mais solicitado na tela.
    email = models.EmailField(blank=True, default="")
    matricula = models.CharField(max_length=50, blank=True)
    graduacao = models.CharField(max_length=20, choices=GRADUACOES, default="Cap PM")
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.nome


class Nota(models.Model):
    aluno = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='notas_recebidas', limit_choices_to={'perfil':'ALUNO'})
    professor = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name='notas_lancadas', limit_choices_to={'perfil':'PROFESSOR'})
    turma = models.ForeignKey(Turma, on_delete=models.PROTECT, related_name='notas')
    disciplina = models.ForeignKey(Disciplina, on_delete=models.PROTECT, related_name='notas')
    avaliacao = models.CharField(max_length=120)
    nota = models.DecimalField(max_digits=4, decimal_places=2)
    data = models.DateField(default=timezone.localdate)
    observacao = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ['-data', 'disciplina__nome', 'avaliacao']
        constraints = [models.UniqueConstraint(fields=['aluno','turma','disciplina','avaliacao'], name='uniq_nota_aluno_turma_disciplina_avaliacao')]
    def __str__(self):
        return f'{self.aluno.nome} - {self.disciplina.nome} - {self.avaliacao}: {self.nota}'


class PerfilAluno(models.Model):
    """Dados pessoais e familiares do estudante, separados das credenciais de acesso."""
    SEXOS = [("F", "Feminino"), ("M", "Masculino"), ("NI", "Não informado")]
    usuario = models.OneToOneField(Usuario, on_delete=models.PROTECT, related_name="perfil_aluno")
    nome_social = models.CharField(max_length=150, blank=True)
    cpf = models.CharField(max_length=14, blank=True, db_index=True)
    rg = models.CharField(max_length=30, blank=True)
    orgao_emissor_rg = models.CharField(max_length=20, blank=True)
    data_nascimento = models.DateField(null=True, blank=True)
    sexo = models.CharField(max_length=2, choices=SEXOS, default="NI")
    nacionalidade = models.CharField(max_length=60, default="Brasileira", blank=True)
    naturalidade = models.CharField(max_length=120, blank=True)
    telefone = models.CharField(max_length=30, blank=True)
    email_alternativo = models.EmailField(blank=True)
    cep = models.CharField(max_length=9, blank=True)
    logradouro = models.CharField(max_length=180, blank=True)
    numero = models.CharField(max_length=20, blank=True)
    complemento = models.CharField(max_length=100, blank=True)
    bairro = models.CharField(max_length=100, blank=True)
    municipio = models.CharField(max_length=100, blank=True)
    uf = models.CharField(max_length=2, blank=True)
    nome_mae = models.CharField(max_length=150, blank=True)
    nome_pai = models.CharField(max_length=150, blank=True)
    responsavel_nome = models.CharField(max_length=150, blank=True)
    responsavel_parentesco = models.CharField(max_length=50, blank=True)
    responsavel_cpf = models.CharField(max_length=14, blank=True)
    responsavel_telefone = models.CharField(max_length=30, blank=True)
    responsavel_email = models.EmailField(blank=True)
    observacoes = models.TextField(blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Dados pessoais de {self.usuario.nome}"


class MatriculaAluno(models.Model):
    """Vínculo acadêmico do aluno; permite histórico de cursos e turmas."""
    SITUACOES = [
        ("ATIVA", "Ativa"), ("CONCLUIDA", "Concluída"),
        ("TRANCADA", "Trancada"), ("TRANSFERIDA", "Transferida"),
        ("CANCELADA", "Cancelada"),
    ]
    MODALIDADES = [
        ("REGULAR", "Ensino regular"), ("FORMACAO", "Formação militar"),
        ("APERFEICOAMENTO", "Aperfeiçoamento"), ("ESPECIALIZACAO", "Especialização"),
        ("CAPACITACAO", "Capacitação"), ("OUTRA", "Outra"),
    ]
    aluno = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="matriculas_academicas")
    instituicao = models.ForeignKey(InstituicaoEnsino, on_delete=models.PROTECT, related_name="matriculas")
    curso = models.ForeignKey(Curso, on_delete=models.PROTECT, related_name="matriculas_alunos")
    turma = models.ForeignKey(Turma, null=True, blank=True, on_delete=models.PROTECT, related_name="matriculas_alunos")
    numero_matricula = models.CharField(max_length=40)
    ano_ingresso = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Ano em que o estudante ingressou na rede/instituição.")
    ano_letivo = models.PositiveSmallIntegerField(null=True, blank=True)
    modalidade = models.CharField(max_length=20, choices=MODALIDADES, default="REGULAR")
    situacao = models.CharField(max_length=15, choices=SITUACOES, default="ATIVA")
    data_matricula = models.DateField(default=timezone.localdate)
    data_encerramento = models.DateField(null=True, blank=True)
    observacoes = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-data_matricula", "aluno__nome"]
        constraints = [models.UniqueConstraint(fields=["instituicao", "numero_matricula"], name="uniq_matricula_instituicao")]
        indexes = [models.Index(fields=["instituicao", "curso", "situacao"]), models.Index(fields=["aluno", "situacao"])]

    @classmethod
    def gerar_numero_matricula(cls, instituicao, curso, ano_ingresso):
        """Gera matrícula: AAAA + código da instituição + código do curso + sequência.

        A sequência usa 2 dígitos inicialmente e cresce até 4, mantendo 10 a 12 caracteres.
        """
        import re
        from django.core.exceptions import ValidationError
        cod_inst = re.sub(r"[^A-Z0-9]", "", (instituicao.codigo or "").upper())
        cod_curso = re.sub(r"[^A-Z0-9]", "", (curso.codigo or "").upper())
        if len(cod_inst) != 2 or len(cod_curso) != 2:
            raise ValidationError("Configure códigos de 2 caracteres para a instituição e para o curso antes de matricular alunos.")
        prefixo = f"{int(ano_ingresso):04d}{cod_inst}{cod_curso}"
        existentes = cls.objects.filter(instituicao=instituicao, numero_matricula__startswith=prefixo).values_list("numero_matricula", flat=True)
        maior = 0
        for numero in existentes:
            sufixo = numero[len(prefixo):]
            if sufixo.isdigit():
                maior = max(maior, int(sufixo))
        proximo = maior + 1
        if proximo > 9999:
            raise ValidationError("Limite de 9.999 matrículas para este curso e ano atingido. Revise a codificação.")
        largura = max(2, len(str(proximo)))
        return f"{prefixo}{proximo:0{largura}d}"

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.curso_id and self.instituicao_id and self.curso.instituicao_id != self.instituicao_id:
            raise ValidationError("O curso selecionado não pertence à instituição informada.")
        if self.turma_id and self.curso_id and self.turma.curso_id != self.curso_id:
            raise ValidationError("A turma selecionada não pertence ao curso informado.")
        if self.aluno_id and self.aluno.perfil != "ALUNO":
            raise ValidationError("A matrícula acadêmica deve pertencer a um usuário com perfil de aluno.")

    def __str__(self):
        return f"{self.numero_matricula} — {self.aluno.nome}"
