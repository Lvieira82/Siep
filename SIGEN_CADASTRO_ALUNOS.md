# SIGEN — Primeira evolução: cadastro completo de estudantes

## O que foi implementado

- Cadastro unificado de identificação, dados pessoais, endereço, filiação e responsável legal.
- Criação de `PerfilAluno`, separado das credenciais de autenticação.
- Criação de `MatriculaAluno`, com instituição, curso, turma, número de matrícula, ano letivo, modalidade, situação e datas.
- Validação de matrícula única por instituição e validação básica do formato de CPF (11 dígitos).
- Vínculo da matrícula com o curso e a instituição selecionados; turmas oferecidas no formulário são limitadas ao curso ativo.
- Preservação dos vínculos legados com `Usuario`, `Turma` e `Nota`.
- Migração de dados para criar perfil pessoal e matrícula para estudantes antigos que já possuem instituição e curso.
- Área do aluno passa a exibir resumo dos próprios dados e vínculos acadêmicos.

## Arquivos alterados

- `core/models.py`
- `core/forms.py`
- `core/views.py`
- `core/admin.py`
- `core/migrations/0019_cadastro_completo_aluno.py` (novo)
- `templates/gestao_alunos.html`
- `templates/aluno_portal.html`

## Como atualizar no Windows / VS Code

1. Faça uma cópia de segurança do banco de dados e da pasta `media`.
2. Substitua os arquivos do projeto pelos arquivos desta versão, preservando seu `.env` e o banco atual.
3. Ative o ambiente virtual.
4. Execute:

```powershell
python manage.py migrate
python manage.py check
python manage.py runserver
```

5. Entre com um usuário de Gestão, selecione a instituição e o curso e acesse **Gestão > Cadastro de alunos**.

## Observações importantes

- A migração `0019` é aditiva e não remove os campos legados.
- Estudantes antigos sem instituição ou curso não recebem uma matrícula acadêmica automática; seus dados legados permanecem preservados e precisam ser regularizados pela Gestão.
- A validação de CPF nesta entrega verifica presença e quantidade de dígitos, mas ainda não implementa o cálculo dos dígitos verificadores.
- Os dados pessoais são sensíveis. Restrinja o acesso aos perfis autorizados, proteja backups e defina política institucional de retenção e tratamento conforme a LGPD.
- A execução de `migrate`, `check` e testes integrados depende de um ambiente com as dependências do `requirements.txt`. Neste ambiente de preparação, Django não estava instalado e não foi possível instalá-lo por ausência de acesso à rede; a validação executada foi de compilação sintática Python.

## Padrão de matrícula SIGEN

A matrícula é gerada automaticamente no formato `AAA A II CC NN` (sem espaços):

- `AAAA`: ano de ingresso na rede/instituição;
- `II`: código alfanumérico de 2 caracteres da instituição;
- `CC`: código alfanumérico de 2 caracteres do curso/série;
- `NN`: sequência do estudante, iniciando em 01 e crescendo até 9999.

O resultado tem de 10 a 12 caracteres. Exemplo ilustrativo: `2026CF01AB`.
Os códigos da instituição e do curso são configuráveis no cadastro administrativo. A migração 0020 preenche códigos iniciais para os registros existentes; recomenda-se revisar esses códigos antes do uso oficial.
