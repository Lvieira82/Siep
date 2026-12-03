#!/usr/bin/env bash
set -o errexit

python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate

# Rotina temporária de recuperação de acesso; remova a variável de ativação
# do Render imediatamente após um deploy bem-sucedido.
if [ "${QTS_BOOTSTRAP_GESTAO:-}" = "true" ]; then
    python manage.py bootstrap_gestao
fi
