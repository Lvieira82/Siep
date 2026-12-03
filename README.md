# SIEP — Sistema Integrado de Ensino da PMBA

## Executar
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py setup_demo
python manage.py runserver
```

Acessos da demonstração:
- Professor: professor@qts.local / 123456
- Gestão: gestao@qts.local / 123456

## Regra central
A marcação do professor fica como `MARCADA` e NÃO entra no banco de horas.
Somente a Gestão, após conferir a assinatura física em sala, usa `OK — confirmar aula`.
Nesse momento a aula passa a `CONFIRMADA`, entra no banco de horas e o professor recebe e-mail.
Exclusão também gera notificação por e-mail.

## E-mails de acesso e recuperação de senha

No ambiente local (`DEBUG=True`), o Django usa o backend de console: as mensagens são exibidas no terminal e não são entregues a uma caixa postal real. Para enviar e-mails de verdade, configure as variáveis de ambiente abaixo no computador ou no painel do serviço de hospedagem:

- `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`
- `EMAIL_HOST`: servidor SMTP do provedor de e-mail
- `EMAIL_PORT=587`
- `EMAIL_HOST_USER`: conta remetente
- `EMAIL_HOST_PASSWORD`: senha de aplicativo/SMTP
- `EMAIL_USE_TLS=True`
- `EMAIL_USE_SSL=False`
- `DEFAULT_FROM_EMAIL`: endereço remetente

Não coloque a senha SMTP diretamente no código nem a envie ao GitHub. A senha provisória do instrutor e os links de redefinição são enviados ao e-mail cadastrado quando o servidor está configurado para entrega real. Em desenvolvimento, confira o terminal do Django.

Na Coordenação, o instrutor pode ser cadastrado, editado ou desativado. A desativação preserva aulas e relatórios antigos. O instrutor pode alterar a senha em Editar perfil ou usar “Esqueci a senha” na tela de login.


## Correção para `no such table: core_usuario`

A ordem correta é obrigatoriamente:

```bash
py manage.py makemigrations core
py manage.py migrate
py manage.py setup_demo
py manage.py runserver
```

O erro `no such table: core_usuario` ocorre quando o comando `setup_demo` é executado antes de as migrations criarem a tabela do usuário.

Também foi incluído o arquivo `INSTALAR_E_EXECUTAR.bat`, que executa essa sequência automaticamente no Windows.
