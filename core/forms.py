from django import forms
from .models import Turma, Disciplina, Horario, Aula, Usuario, Disponibilidade, CargaTurmaDisciplina, PerfilInstrutor, PerfilAluno, MatriculaAluno

class LoginForm(forms.Form):
    email = forms.EmailField(label="E-mail")
    senha = forms.CharField(label="Senha", widget=forms.PasswordInput)

class PerfilInstrutorForm(forms.ModelForm):
    class Meta:
        model = PerfilInstrutor
        fields = ["foto", "telefone", "data_nascimento", "endereco", "cursos_certificacoes", "experiencia_profissional", "outras_informacoes"]
        labels = {
            "foto":"Foto do instrutor", "telefone":"Telefone", "data_nascimento":"Data de nascimento",
            "endereco":"Endereço", "cursos_certificacoes":"Cursos e certificações",
            "experiencia_profissional":"Experiência profissional",
            "outras_informacoes":"Outras informações pessoais/profissionais",
        }
        widgets = {
            "data_nascimento": forms.DateInput(attrs={"type":"date"}),
            "endereco": forms.TextInput(attrs={"placeholder":"Endereço (opcional)"}),
            "cursos_certificacoes": forms.Textarea(attrs={"rows":4,"placeholder":"Cursos, capacitações e certificações relevantes."}),
            "experiencia_profissional": forms.Textarea(attrs={"rows":4,"placeholder":"Experiência docente e profissional."}),
            "outras_informacoes": forms.Textarea(attrs={"rows":3,"placeholder":"Outras informações que deseja compartilhar com a Coordenação."}),
        }
    def clean_foto(self):
        foto = self.cleaned_data.get("foto")
        if foto and foto.size > 5 * 1024 * 1024:
            raise forms.ValidationError("A foto deve ter no máximo 5 MB.")
        return foto


class MarcacaoForm(forms.Form):
    turma = forms.ModelChoiceField(queryset=Turma.objects.none(), label="Turma")
    disciplina = forms.ModelChoiceField(queryset=Disciplina.objects.none(), label="Disciplina")
    data = forms.DateField(widget=forms.DateInput(attrs={"type":"date"}))
    horario = forms.ModelChoiceField(queryset=Horario.objects.none(), label="Horário")
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["turma"].queryset = Turma.objects.filter(ativa=True).order_by("nome")
        self.fields["disciplina"].queryset = Disciplina.objects.filter(ativa=True).order_by("nome")
        self.fields["horario"].queryset = Horario.objects.filter(ativo=True).order_by("dia_semana","hora_inicio")

class ProfessorForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["nome", "email", "matricula", "turmas", "disciplinas"]
        labels = {"nome":"Nome completo","email":"E-mail","matricula":"Matrícula","turmas":"Turmas do instrutor","disciplinas":"Disciplina(s) que irá ministrar"}
        widgets = {"nome":forms.TextInput(attrs={"placeholder":"Nome completo"}),"email":forms.EmailInput(attrs={"placeholder":"professor@exemplo.com"}),"matricula":forms.TextInput(attrs={"placeholder":"Matrícula funcional"}),"turmas":forms.CheckboxSelectMultiple(),"disciplinas":forms.SelectMultiple(attrs={"size":"6"})}
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["turmas"].queryset = Turma.objects.filter(ativa=True).order_by("nome")
        self.fields["disciplinas"].queryset = Disciplina.objects.filter(ativa=True).order_by("nome")
        self.fields["disciplinas"].help_text = "Selecione uma ou mais. Se houver apenas uma, o instrutor não precisará escolhê-la ao entrar."
    def clean_nome(self):
        # Mantém a primeira letra de cada nome/sobrenome em maiúscula.
        nome = " ".join(self.cleaned_data["nome"].split())
        return nome.title()

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        qs = Usuario.objects.filter(email__iexact=email)
        if self.instance.pk: qs = qs.exclude(pk=self.instance.pk)
        if qs.exists(): raise forms.ValidationError("Já existe um usuário cadastrado com este e-mail.")
        return email

class TurmaForm(forms.ModelForm):
    class Meta:
        model = Turma
        fields = ["nome", "ativa"]
        labels = {"nome":"Nome da turma / pelotão", "ativa":"Turma ativa"}
        widgets = {"nome":forms.TextInput(attrs={"placeholder":"Ex.: 6º Pelotão - Turma F"})}

class DisciplinaForm(forms.ModelForm):
    # O usuário informa horas; o banco continua armazenando minutos.
    carga_horaria_total_minutos = forms.DecimalField(
        min_value=0, max_digits=8, decimal_places=2,
        label="Carga horária total (horas)",
        widget=forms.NumberInput(attrs={"min":"0","step":"0.25","placeholder":"Ex.: 30"}),
    )

    class Meta:
        model = Disciplina
        fields = ["nome", "codigo", "carga_horaria_total_minutos", "ativa"]
        labels = {"nome":"Nome da disciplina", "codigo":"Código", "ativa":"Disciplina ativa"}
        widgets = {"nome":forms.TextInput(attrs={"placeholder":"NOME DA DISCIPLINA","style":"text-transform: uppercase;"}),"codigo":forms.TextInput(attrs={"placeholder":"Código (opcional)"})}

    def clean_nome(self):
        return self.cleaned_data["nome"].strip().upper()

    def clean_carga_horaria_total_minutos(self):
        horas = self.cleaned_data["carga_horaria_total_minutos"]
        return int(horas * 60)


class CargaTurmaDisciplinaForm(forms.Form):
    turmas = forms.ModelMultipleChoiceField(queryset=Turma.objects.none(),label="Turma(s)",widget=forms.CheckboxSelectMultiple,help_text="Selecione uma ou mais turmas ou marque todas.")
    disciplina = forms.ModelChoiceField(queryset=Disciplina.objects.none(),label="Disciplina")
    carga_prevista_minutos = forms.DecimalField(
        min_value=0, max_digits=8, decimal_places=2,
        label="Carga prevista (horas)",
        widget=forms.NumberInput(attrs={"min":"0","step":"0.25","placeholder":"Ex.: 5"}),
    )
    def clean_carga_prevista_minutos(self):
        horas = self.cleaned_data["carga_prevista_minutos"]
        return int(horas * 60)

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["turmas"].queryset = Turma.objects.filter(ativa=True).order_by("nome")
        self.fields["disciplina"].queryset = Disciplina.objects.filter(ativa=True).order_by("nome")

class DisponibilidadeForm(forms.ModelForm):
    class Meta:
        model = Disponibilidade
        fields = ["data", "horario", "observacao"]
        labels = {"data":"Dia desejado","horario":"Horário desejado","observacao":"Observação"}
        widgets = {"data":forms.DateInput(attrs={"type":"date"}),"horario":forms.Select(),"observacao":forms.Textarea(attrs={"rows":3,"placeholder":"Opcional: informe o motivo ou preferência."})}
    def __init__(self,*args,professor=None,**kwargs):
        super().__init__(*args,**kwargs)
        self.professor = professor
        self.fields["horario"].queryset = Horario.objects.filter(ativo=True).order_by("dia_semana","hora_inicio")


class CadastroAlunoForm(forms.Form):
    """Formulário unificado de dados pessoais e primeira matrícula acadêmica."""
    nome = forms.CharField(max_length=150, label="Nome completo")
    nome_social = forms.CharField(max_length=150, required=False, label="Nome social")
    email = forms.EmailField(label="E-mail de acesso")
    matricula = forms.CharField(max_length=12, required=False, label="Matrícula institucional", help_text="Gerada automaticamente no padrão SIGEN: ano + instituição + curso/série + sequência.", widget=forms.TextInput(attrs={"readonly": "readonly", "placeholder": "Gerada automaticamente"}))
    turmas = forms.ModelMultipleChoiceField(queryset=Turma.objects.none(), required=False, label="Turma(s)", widget=forms.CheckboxSelectMultiple)
    cpf = forms.CharField(max_length=14, required=False, label="CPF")
    rg = forms.CharField(max_length=30, required=False, label="RG")
    orgao_emissor_rg = forms.CharField(max_length=20, required=False, label="Órgão emissor")
    data_nascimento = forms.DateField(required=False, label="Data de nascimento", widget=forms.DateInput(attrs={"type":"date"}))
    sexo = forms.ChoiceField(choices=PerfilAluno.SEXOS, required=False, initial="NI", label="Sexo")
    nacionalidade = forms.CharField(max_length=60, required=False, initial="Brasileira", label="Nacionalidade")
    naturalidade = forms.CharField(max_length=120, required=False, label="Naturalidade")
    telefone = forms.CharField(max_length=30, required=False, label="Telefone")
    email_alternativo = forms.EmailField(required=False, label="E-mail alternativo")
    cep = forms.CharField(max_length=9, required=False, label="CEP")
    logradouro = forms.CharField(max_length=180, required=False, label="Logradouro")
    numero = forms.CharField(max_length=20, required=False, label="Número")
    complemento = forms.CharField(max_length=100, required=False, label="Complemento")
    bairro = forms.CharField(max_length=100, required=False, label="Bairro")
    municipio = forms.CharField(max_length=100, required=False, label="Município")
    uf = forms.CharField(max_length=2, required=False, label="UF")
    nome_mae = forms.CharField(max_length=150, required=False, label="Nome da mãe")
    nome_pai = forms.CharField(max_length=150, required=False, label="Nome do pai")
    responsavel_nome = forms.CharField(max_length=150, required=False, label="Responsável legal")
    responsavel_parentesco = forms.CharField(max_length=50, required=False, label="Parentesco")
    responsavel_cpf = forms.CharField(max_length=14, required=False, label="CPF do responsável")
    responsavel_telefone = forms.CharField(max_length=30, required=False, label="Telefone do responsável")
    responsavel_email = forms.EmailField(required=False, label="E-mail do responsável")
    modalidade = forms.ChoiceField(choices=MatriculaAluno.MODALIDADES, label="Modalidade de ensino")
    ano_ingresso = forms.IntegerField(min_value=2000, max_value=2100, required=False, label="Ano de ingresso na rede")
    ano_letivo = forms.IntegerField(min_value=2000, max_value=2100, required=False, label="Ano letivo")
    data_matricula = forms.DateField(required=False, label="Data da matrícula", widget=forms.DateInput(attrs={"type":"date"}))
    observacoes = forms.CharField(required=False, label="Observações", widget=forms.Textarea(attrs={"rows":3}))

    def __init__(self, *args, curso=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.curso = curso
        self.fields["turmas"].queryset = Turma.objects.filter(ativa=True, curso=curso).order_by("nome") if curso else Turma.objects.none()

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if Usuario.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Já existe um usuário cadastrado com este e-mail.")
        return email

    def clean_cpf(self):
        import re
        cpf = re.sub(r"\D", "", self.cleaned_data.get("cpf", ""))
        if cpf and len(cpf) != 11:
            raise forms.ValidationError("Informe um CPF com 11 dígitos.")
        if cpf and Usuario.objects.filter(perfil="ALUNO", perfil_aluno__cpf=cpf).exists():
            raise forms.ValidationError("Este CPF já está cadastrado como estudante.")
        return cpf

    def clean_responsavel_cpf(self):
        import re
        cpf = re.sub(r"\D", "", self.cleaned_data.get("responsavel_cpf", ""))
        if cpf and len(cpf) != 11:
            raise forms.ValidationError("Informe um CPF do responsável com 11 dígitos.")
        return cpf

    def clean_uf(self):
        return self.cleaned_data.get("uf", "").strip().upper()
