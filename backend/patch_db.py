import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.core.config import settings

async def fix_enum(conn, enum_name, expected_values):
    # Check current enum values
    enum_check = await conn.execute(text(f"""
        SELECT enumlabel 
        FROM pg_enum 
        WHERE enumtypid = (SELECT oid FROM pg_type WHERE typname = '{enum_name}') 
        ORDER BY enumsortorder
    """))
    current_values = [row[0] for row in enum_check]
    
    if set(current_values) != set(expected_values):
        print(f"Enum '{enum_name}' exists but has incorrect values: {current_values}. Dropping and recreating.")
        await conn.execute(text(f"DROP TYPE IF EXISTS {enum_name} CASCADE"))
        await conn.execute(text(f"CREATE TYPE {enum_name} AS ENUM ({', '.join(f"'{v}'" for v in expected_values)})"))
    elif not current_values:
        print(f"Enum '{enum_name}' does not exist. Creating it.")
        await conn.execute(text(f"CREATE TYPE {enum_name} AS ENUM ({', '.join(f"'{v}'" for v in expected_values)})"))
    else:
        print(f"Enum '{enum_name}' exists with correct values.")

async def main():
    engine = create_async_engine(settings.DATABASE_URL)
    async with engine.begin() as conn:
        # Fix userplan enum
        await fix_enum(conn, 'userplan', ['free', 'premium', 'enterprise'])
        
        # Check/add 'plan' column
        res = await conn.execute(text("SELECT 1 FROM information_schema.columns WHERE table_name='users' AND column_name='plan'"))
        if not res.scalar():
            await conn.execute(text("ALTER TABLE users ADD COLUMN plan userplan"))
            await conn.execute(text("UPDATE users SET plan = 'free'::userplan WHERE plan IS NULL"))
            await conn.execute(text("ALTER TABLE users ALTER COLUMN plan SET NOT NULL"))
            print("Added 'plan' column and set 'free' for existing rows.")
        else:
            print("'plan' column already exists.")
        
        # Fix userrole enum
        await fix_enum(conn, 'userrole', ['citizen', 'researcher', 'analyst', 'developer', 'admin', 'data_provider'])
        
        # Check/add 'role' column (though it likely exists, for completeness)
        res = await conn.execute(text("SELECT 1 FROM information_schema.columns WHERE table_name='users' AND column_name='role'"))
        if not res.scalar():
            await conn.execute(text("ALTER TABLE users ADD COLUMN role userrole"))
            await conn.execute(text("UPDATE users SET role = 'citizen'::userrole WHERE role IS NULL"))
            await conn.execute(text("ALTER TABLE users ALTER COLUMN role SET NOT NULL"))
            print("Added 'role' column and set 'citizen' for existing rows.")
        else:
            # If enum was recreated, update existing rows to valid lowercase
            await conn.execute(text("UPDATE users SET role = LOWER(role)::userrole WHERE role IS NOT NULL"))
            print("Updated existing 'role' values to match new enum (if changed).")
    
    await engine.dispose()

asyncio.run(main())