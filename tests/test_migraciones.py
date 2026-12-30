"""Las migraciones producen el mismo esquema que los modelos y conservan los datos."""

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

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


def test_0005_conserva_los_datos_al_subir_y_bajar(tmp_path):
    url = f"sqlite:///{tmp_path / 'prueba.db'}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0004")
    engine = create_engine(url)
    with engine.begin() as conn:
        for sql in (
            "INSERT INTO guarnicion (id, nombre, activa) VALUES (1, 'Puré', 1)",
            "INSERT INTO plato (id, nombre, activo, guarnicion_default_id)"
            " VALUES (1, 'Milanesa', 1, 1), (2, 'Tarta', 0, NULL)",
            "INSERT INTO empresa (id, nombre, token_invitacion, activa) VALUES (1, 'ACME', 'a', 1)",
            "INSERT INTO empleado (id, empresa_id, nombre, token_acceso, activo)"
            " VALUES (1, 1, 'Ana', 'b', 1)",
            "INSERT INTO fecha_entrega (id, empresa_id, fecha, cierre_at)"
            " VALUES (1, 1, '2026-12-16', '2026-12-15 20:00:00')",
            "INSERT INTO menu_semana (lunes) VALUES ('2026-12-14')",
            "INSERT INTO menu_fijos (lunes, plato_id) VALUES ('2026-12-14', 1)",
            "INSERT INTO especial (fecha, plato_id) VALUES ('2026-12-16', 2)",
            "INSERT INTO pedido (id, empleado_id, fecha_entrega_id, plato_id, guarnicion_id,"
            " estado, creado_por) VALUES (1, 1, 1, 1, 1, 'confirmado', 'empleado')",
        ):
            conn.execute(text(sql))

    def leer():
        tablas = ("plato", "guarnicion", "menu_fijos", "especial", "pedido")
        with engine.connect() as conn:
            assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
            return {
                t: [dict(f) for f in conn.execute(text(f"SELECT * FROM {t}")).mappings()]
                for t in tablas
            }

    antes = leer()
    assert len(antes["plato"]) == 2 and len(antes["pedido"]) == 1
    command.upgrade(cfg, "0005")
    despues = leer()
    assert [p.pop("lleva_guarnicion") for p in despues["plato"]] == [1, 1]
    assert despues == antes

    with engine.begin() as conn:
        conn.execute(text("UPDATE plato SET lleva_guarnicion = 0 WHERE id = 2"))
    command.downgrade(cfg, "0004")
    assert leer() == antes
    engine.dispose()


def test_0006_conserva_los_usuarios_al_subir_y_bajar(tmp_path):
    url = f"sqlite:///{tmp_path / 'prueba.db'}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0005")
    engine = create_engine(url)
    with engine.begin() as conn:
        for sql in (
            "INSERT INTO empresa (id, nombre, token_invitacion, activa) VALUES (1, 'ACME', 'a', 1)",
            "INSERT INTO usuario_interno (id, usuario, password_hash, rol, empresa_id, activo)"
            " VALUES (1, 'rocio', 'h1', 'tasty', NULL, 1),"
            " (2, 'admin', 'h2', 'admin_empresa', 1, 0)",
        ):
            conn.execute(text(sql))

    def leer():
        with engine.connect() as conn:
            filas = conn.execute(text("SELECT * FROM usuario_interno ORDER BY id")).mappings()
            return [dict(f) for f in filas]

    antes = leer()
    assert len(antes) == 2
    command.upgrade(cfg, "0006")
    despues = leer()
    assert [u.pop("sesion_version") for u in despues] == [0, 0]
    assert despues == antes

    command.downgrade(cfg, "0005")
    assert leer() == antes
    engine.dispose()
