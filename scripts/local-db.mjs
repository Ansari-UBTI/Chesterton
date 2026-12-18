// Local, offline Postgres for development and tests: PGlite (Postgres in WASM) + pgvector,
// exposed over the Postgres wire protocol so the FastAPI backend (asyncpg) can connect.
// Seeds itself from db/chesterton_neon.sql on first run. NOT used in production (use Neon).
//
//   npm run db:local            # start on 127.0.0.1:5433 (data in .pgdata/)
//   npm run db:local -- --reset # wipe and re-seed
//
// backend/.env: DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5433/postgres
import { existsSync, readFileSync, rmSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { PGlite } from '@electric-sql/pglite'
import { pgcrypto } from '@electric-sql/pglite/contrib/pgcrypto'
import { vector } from '@electric-sql/pglite-pgvector'
import { PGLiteSocketServer } from '@electric-sql/pglite-socket'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const dataDir = join(root, '.pgdata')
const port = Number(process.env.LOCAL_DB_PORT ?? 5433)

if (process.argv.includes('--reset') && existsSync(dataDir)) {
  rmSync(dataDir, { recursive: true, force: true })
}
const fresh = !existsSync(dataDir)

const db = await PGlite.create({ dataDir, extensions: { vector, pgcrypto } })

if (fresh) {
  console.log('Seeding local database from db/chesterton_neon.sql ...')
  const sql = readFileSync(join(root, 'db', 'chesterton_neon.sql'), 'utf8')
  await db.exec(sql)
  const { rows } = await db.query('SELECT COUNT(*)::int AS n FROM rules')
  console.log(`Seeded: ${rows[0].n} rules.`)
}

const server = new PGLiteSocketServer({ db, port, host: '127.0.0.1', maxConnections: 20 })
await server.start()
console.log(`Local Postgres (PGlite + pgvector) on postgresql://postgres:postgres@127.0.0.1:${port}/postgres`)

const shutdown = async () => {
  await server.stop()
  await db.close()
  process.exit(0)
}
process.on('SIGINT', shutdown)
process.on('SIGTERM', shutdown)
