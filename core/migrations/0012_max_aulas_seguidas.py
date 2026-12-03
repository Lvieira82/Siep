from django.db import migrations, models


def garantir_coluna_max_aulas_seguidas(apps, schema_editor):
    """
    Garante a coluna no banco sem tentar criá-la novamente se já existir.
    Isso permite recuperar ambientes onde a coluna foi criada antes de a
    migration correspondente ser registrada no histórico.
    """
    PeriodoQTS = apps.get_model("core", "PeriodoQTS")
    table_name = PeriodoQTS._meta.db_table
    column_name = "max_aulas_seguidas"
    connection = schema_editor.connection

    with connection.cursor() as cursor:
        colunas = connection.introspection.get_table_description(cursor, table_name)
        nomes = {coluna.name for coluna in colunas}
        if column_name not in nomes:
            tabela_sql = schema_editor.quote_name(table_name)
            coluna_sql = schema_editor.quote_name(column_name)
            cursor.execute(
                f"ALTER TABLE {tabela_sql} ADD COLUMN {coluna_sql} integer NULL"
            )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0011_instrutor_chefe"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    garantir_coluna_max_aulas_seguidas,
                    migrations.RunPython.noop,
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="periodoqts",
                    name="max_aulas_seguidas",
                    field=models.PositiveIntegerField(blank=True, default=None, null=True),
                ),
            ],
        ),
    ]
