"""
migrate_db.py - Standalone database schema migration and reconciliation script.
Run this script to ensure all PgVector tables and columns exist in PostgreSQL.

Usage:
  python migrate_db.py
"""
import asyncio
import os
import sys

# Add Backend root to python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from FastAPI_WebAuth.db.web_db import engine, init_db


async def main():
    print("=" * 60)
    print("Web-Vector Database Schema Migration & Reconciliation")
    print("=" * 60)

    try:
        print("[1/3] Enabling 'vector' extension and initializing tables...")
        await init_db()

        print("[2/3] Explicitly ensuring 'memory' table columns...")
        async with engine.begin() as conn:
            # Table memory column migrations
            await conn.execute(text("ALTER TABLE memory ADD COLUMN IF NOT EXISTS email VARCHAR(100) DEFAULT '';"))
            await conn.execute(text("ALTER TABLE memory ADD COLUMN IF NOT EXISTS whatsapp_number VARCHAR(50) DEFAULT '';"))
            await conn.execute(text('ALTER TABLE memory ADD COLUMN IF NOT EXISTS "chatId" VARCHAR(100) DEFAULT \'\';'))
            await conn.execute(text("ALTER TABLE memory ADD COLUMN IF NOT EXISTS sender_text TEXT DEFAULT '';"))
            await conn.execute(text("ALTER TABLE memory ADD COLUMN IF NOT EXISTS contact_text TEXT DEFAULT '';"))
            await conn.execute(text("ALTER TABLE memory ADD COLUMN IF NOT EXISTS memory_text TEXT DEFAULT '';"))
            await conn.execute(text("ALTER TABLE memory ADD COLUMN IF NOT EXISTS created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW();"))

            print("[3/3] Creating performance indexes...")
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_memory_email ON memory (email);"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_memory_whatsapp_number ON memory (whatsapp_number);"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_stat_email_number ON contact_chat_stats (email, whatsapp_number);"))

        print("✓ All migrations applied successfully!")
        print("✓ 'memory' table has 'email', 'whatsapp_number', and PgVector 768-dim embeddings ready.")
    except Exception as e:
        print(f"Migration note/error: {e}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
