"""La migración inicial debe producir el mismo esquema que los modelos."""

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from alembic import command
from app.models import Base


def test_migracion_inicial_coincide_con_los_modelos(tmp_path):
    url = f"sqlite:///{tmp_path / 'prueba.db'}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")

    engine = create_engine(url)
    tablas = set(inspect(engine).get_table_names())
    assert {"empresa", "empleado", "pedido", "fecha_entrega", "feriado"} <= tablas

    with engine.connect() as conn:
        diferencias = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diferencias == []
