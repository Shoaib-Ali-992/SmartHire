# SmartHire 2 build and cutover

Use a separate staging environment. Keep the deployed branch and original database available until acceptance. A new application build does not transfer existing accounts.

## Build and test

The simplest local installation is in [README](README.md). For a source build use Python 3.12, Node 22 or 24, Poppler, a PostgreSQL client and an isolated PostgreSQL 15 or newer cluster. From a clean checkout, create a virtual environment and run the following.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
python prepare_model.py
(cd web && npm ci && npm run check && npm run build)
python -m playwright install chromium
```

Set `SH_TEST_POSTGRES` privately to the `postgres` maintenance database on a disposable cluster with permission to create test databases. Never point test variables at a customer database. The fixtures create and drop unique test databases. Leave `SH_INTEGRATION_DATABASE` unset. Services such as mail, subscriptions and AI use fakes for these checks.

```sh
export PYTHONPATH=.:tests
python -m unittest discover -s tests -v
python verify_https.py
for suite in access signup journey studio hiring workspace shared feedback
do
  python "tests/${suite}_browser.py" || exit 1
done
```

For the running stack, check `/healthz` and `/readyz`. Use `python tests/release_smoke.py https://your-host.example` against the deployed build with its own exact `web/out` artifact. Independently built Next bundles can have different build IDs. Test OTP delivery to operator-owned inboxes and provider quality separately on staging.

The backend serves the static Next export on the same origin as the API. Rebuild after edits under `web/` and restart all web processes to pick up the new content security policy hashes. To run without Compose, supply `SH_DATABASE` as a PostgreSQL URL, `SH_FILE_KEY` and `SH_SECRET_KEY` privately. Apply the settings in `.env.example` to both services. Start `python -m uvicorn asgi:app --port 3000 --no-proxy-headers` and `python worker.py` in separate terminals. These commands use exported environment variables. Only enable development on a trusted local machine.

## Railway migration on the existing volume

This procedure is specific to the single-replica Railway launcher. Use it instead of the manual import below when the old SQLite database is on the service's exclusive `/data` volume. Never run the old writer alongside this migration.

1. Record the previous deployment and preserve its volume and application keys. Attach an empty, persistent PostgreSQL service over the private network. Set `SH_DATABASE` to its private URL by reference and `SH_MIGRATE_V1=1` on the web service for the cutover only. Keep the existing keys. Check available space on both volumes.
2. Deploy the reviewed build. After Railway transfers the exclusive volume, `cutover.py` runs before starting the web listener or worker. It verifies and copies the original via the SQLite backup API to `/data/smarthire/before-postgres-*.sqlite3`. It never writes to the source database. The rehearsal uses a rolled-back PostgreSQL savepoint. The real transfer checks each table's multiset of typed row fingerprints and the archive checksum before committing and again after commit.
3. Login secrets, pending signup and recovery challenges, session API credentials, session-bound jobs and boosts, and the old worker heartbeat stay in the protected snapshot only. Users sign in again. Durable account data, applications, quotas, credit balances, saved work, reports and messages remain accessible in PostgreSQL. Original resume expiry is disabled on this launcher. Review retention terms with the operator before changing them.
4. Check the `committed and verified` event, deployment success, health, readiness and role access. Set `SH_MIGRATE_V1=0` without redeploying. The local receipt and PostgreSQL record protect against importing twice on restart. Keep the original volume, receipt, and separate copies of both keys safe. Never reuse the old SQLite writer after accepting new production requests without reconciling the databases.
5. The database contains an encrypted original backup in `smarthire_archive.original`. In an isolated recovery environment, use the original file key with `storage.unlock` on each chunk in ascending `part` order, concatenate to a new private file, compare SHA-256 with `smarthire_archive.receipt.digest`, then run SQLite integrity and foreign key checks. The archive is a point-in-time recovery copy. Arrange managed backups or independent encrypted dumps for subsequent PostgreSQL writes. Include both archives in the retention policy.

## Rehearse the manual migration

1. Use the latest SmartHire 1 schema. Save a consistent SQLite backup with the original backup command or SQLite backup API. A raw copy while WAL writes are pending can omit records. Protect this backup and preserve the original signing, encryption and integration keys separately. Never put snapshots or credentials in Git.
2. Provision a fresh, empty PostgreSQL database. Do not start the web service or worker yet. Set `SH_DATABASE` to this new target and supply the original `SH_FILE_KEY` and `SH_SECRET_KEY` via a private secret manager. Run the importer in a trusted environment with the snapshot mounted read-only.
3. Run `python migrate.py /secure/snapshot.sqlite3` for a rehearsal. It checks source integrity and foreign keys, creates empty tables, copies durable data in dependency order, reads protected files and results, and verifies record counts. Imported rows roll back. The empty schema remains. Use a different empty database for the actual import.
4. For a complete staging drill, use `python migrate.py /secure/snapshot.sqlite3 --commit` on another fresh target, then start staging with the original keys. Disable outbound mail, billing and model calls while inspecting copied records. Confirm counts, encrypted file access, roles, dashboards, interview details, historical reports, credits and subscriptions. Prefer synthetic fixtures unless you have approval for production records.
5. Sign-in sessions, incomplete registrations, recovery challenges, session API keys, pending review jobs, temporary boosts, rate-limit counters and unsent mail do not transfer. Drain background jobs and pending notifications first. Plan the restart near a quota reset. Users sign in again and reconnect personal keys. Check workspace limits before re-enabling provider traffic.

## Cut over and recover

Schedule a maintenance window. Block writes and finish the queue, then stop the old worker and web service. Take a final verified snapshot. Repeat the committed migration to a new empty production PostgreSQL database. Preserve the original keys. Configure TLS, trusted proxy and hosts, verified email, backups and retention before allowing registrations. Keep development and demos disabled. Keep external delivery and provider traffic paused until the cutover checks pass. On Railway set the new database URL privately on the new service. Keep the old deployment and its volume intact.

With public writes still disabled, check worker readiness, login, role isolation, access to a known file and a controlled signup. If verification fails, stop the new services and restore traffic to the previous service and unchanged SQLite database. Once writes have resumed on PostgreSQL, freeze traffic again and reconcile any new records before rollback. Switching blindly would lose new applications. Test PostgreSQL backups with `pg_restore` on a separate database and keep an encrypted off-site copy.
