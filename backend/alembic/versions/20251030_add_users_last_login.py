"""Add users.last_login column"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20251030_add_users_last_login"
down_revision = "0daf8fe914f2"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column(
        "users",
        sa.Column("last_login", sa.DateTime(timezone=True), nullable=True),
    )

def downgrade():
    op.drop_column("users", "last_login")