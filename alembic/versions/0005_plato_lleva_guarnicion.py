"""plato: lleva guarnición

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-30 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Sin batch_alter_table a propósito: recrearía la tabla `plato`, y con las claves foráneas activas
# borrarla falla (o arrastra datos) si hay pedidos o menús que la usan.


def upgrade() -> None:
    """Marca de los platos que no llevan guarnición. Los existentes quedan como que sí llevan."""
    op.add_column(
        'plato',
        sa.Column('lleva_guarnicion', sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column('plato', 'lleva_guarnicion')
