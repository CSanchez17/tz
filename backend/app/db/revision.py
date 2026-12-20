"""Write a new migration from the difference between the models and an up-to-date database.

    python -m app.db.revision "add notes to positions"

Uses DATABASE_URL (a throwaway SQLite file works: it is migrated to the latest version first).
Review the generated file in app/db/migrations/versions before committing it.
"""

import sys

from alembic import command

from app.db.session import alembic_config, engine, migrate

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    migrate()
    with engine.begin() as conn:
        command.revision(alembic_config(conn), message=sys.argv[1], autogenerate=True)
