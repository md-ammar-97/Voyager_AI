import asyncio, asyncpg, sys
sys.path.insert(0, '.')
from app.config import get_settings

async def test():
    s = get_settings()
    pool = await asyncpg.create_pool(s.database_url, min_size=1, max_size=2)
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
        print('Tables:', [r['tablename'] for r in rows])
        try:
            await conn.execute("INSERT INTO trip_requests (id, user_brief, status, destination, duration_days, cities, feasibility) VALUES ($1,$2,$3,$4,$5,$6,$7)",
                'test-id', 'test', 'confirmed', 'Tokyo', 5, ['Tokyo'], 'feasible')
            await conn.execute("DELETE FROM trip_requests WHERE id='test-id'")
            print('INSERT: OK')
        except Exception as e:
            print('INSERT ERROR:', e)
    await pool.close()

asyncio.run(test())
