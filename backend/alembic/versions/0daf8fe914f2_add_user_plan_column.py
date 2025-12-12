from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0daf8fe914f2"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("plan", sa.Enum("free","premium","enterprise", name="userplan"), nullable=False, server_default="free"))
    op.execute("ALTER TABLE users ALTER COLUMN plan DROP DEFAULT")

def downgrade():
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("plan")
    op.execute("DROP TYPE IF EXISTS userplan")