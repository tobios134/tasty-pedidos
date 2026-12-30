"""usuario interno: versión de sesión

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-30 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Sin batch_alter_table, igual que en la 0005: no hace falta recrear la tabla.


def upgrade() -> None:
    """Los usuarios existentes quedan en 0, que es lo que valen los tokens ya emitidos."""
    op.add_column(
        'usuario_interno',
        sa.Column('sesion_version', sa.Integer(), server_default='0', nullable=False),
    )


def downgrade() -> None:
    op.drop_column('usuario_interno', 'sesion_version')
