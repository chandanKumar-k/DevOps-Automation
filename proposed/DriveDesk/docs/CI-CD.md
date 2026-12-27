# DriveDesk checks and staging

[Workflow](../.github/workflows/ci.yml) · [Runs](https://github.com/chandanKumar-k/DriveDesk/actions/workflows/ci.yml)

## Where the checks run

| Event | Checks | Stored release | Remote staging |
| --- | --- | --- | --- |
| Push to a branch starting with `ci/` | Yes | No | Never |
| Pull request targeting `main` | Yes | No | Never |
| Push to `main` | Yes | Seven days | Only when explicitly enabled |
| Manual run on `main` | Yes | Seven days | Only with the deploy box checked |
| Manual run on another branch | Yes | No | Never |

The README badge follows the entire workflow on `main`. A green check with a skipped deployment means the checks passed. Open **Actions → CI and staging** to see which jobs ran.

## What the runner does

1. Check out the source, then set up Python 3.12, Node.js 24 and a temporary PostgreSQL 16 service.
2. Generate a fresh test signing key. Use the disposable service's `postgres` database for migration checks and `campus_test` for tests. The login shown in the workflow only belongs to this temporary container.
3. Install the backend requirements, check package compatibility, run Alembic migrations, compare the resulting schema with the ORM and run pytest.
4. Run `npm ci` to install the lockfile versions. Run `npm run build` for TypeScript and Vite.
5. [Package the app](../ci/package.sh) and start a clean copy on loopback. [Check](../ci/health.py) the API, HTML and JavaScript bundle against the release. The temporary server stops after the check.
6. On main, save `release.tar.gz` for seven days. The deploy job uses this archive from the same run and checks that the revision is still the tip of main.

ESLint checks React code. Playwright opens the built application in Chromium against a separately seeded schema. It exercises student and officer journeys, including academic verification, interview scheduling, results and Pia confirmations. The browser tests use their own disposable records. The staging service never runs the demo seed automatically.

Keep `DEMO_MODE=false` in staging. Use a new database and configure `COOKIE_SECURE=true` when serving the app over HTTPS. Use a local SSH tunnel for the loopback-only service described below.

## Private staging

CI runs without a server or deployment secrets. Leave automatic deployment disabled until the target is ready. This setup assumes an independently provisioned Linux host with Python 3.12, venv, pip, GNU tar, Bash, SSH, a user systemd manager and access to a separate PostgreSQL database. Use a dedicated unprivileged account and a dedicated database for this project. The server listens only on `127.0.0.1:8122`.

1. On the host, create `~/apps/drivedesk/` and `~/.config/systemd/user/`. Copy [the unit file](../deploy/drivedesk.service) to `~/.config/systemd/user/drivedesk.service` and run `systemctl --user daemon-reload`. Arrange for the user manager to stay active after logout.
2. Create `~/apps/drivedesk/staging.env` on the host with mode `600`. Set `DATABASE_URL` to a `postgresql+psycopg` connection URL using a dedicated database ending in `_staging`. Set `JWT_SECRET` to a fresh random key of at least 32 characters. Keep these values off GitHub. The account needs permission to migrate that one database. Keep the host's service environment free of conflicting database or JWT settings.
3. On GitHub create a **staging** environment. Restrict deployments to `main`. Configure a required reviewer where available. Add the following environment secrets.

| Secret | Value to supply |
| --- | --- |
| `STAGING_HOST` | SSH hostname or IPv4 address, port 22 |
| `STAGING_USER` | Dedicated Linux account |
| `STAGING_KNOWN_HOSTS` | Complete known-hosts entry verified independently with the host administrator |
| `STAGING_SSH_KEY` | Dedicated private deployment key for this account. Install the corresponding public key on the host. |

4. Run **Actions → CI and staging → Run workflow** on `main` with **Deploy the tested build to private staging** selected. Review the run before enabling automatic pushes. You can inspect the private site through an SSH tunnel with `ssh -N -L 8122:127.0.0.1:8122 user@host`, replacing the example user and host. Open `http://127.0.0.1:8122` locally.
5. For automatic staging after successful pushes to `main`, set the **repository variable** `AUTO_DEPLOY_STAGING` to `true`. Remove it to disable automatic staging. Leave the manual deployment box clear for a checks-only run.

## Recovery

[Activation](../deploy/activate.sh) creates a separate release directory and Python environment, applies migrations and switches the `current` symlink. If startup or the health check fails, it restores the previous application when available. The job stays red. On a first deployment without a known-good version, it stops the failed service. Database migrations are never automatically reversed. Plan backups and backwards-compatible schema changes before deployment.

For a failure, open the first red step in Actions. On the host check `journalctl --user -u drivedesk.service`. Retain the working and previous releases when clearing old build directories. Keep staging private until you review access controls, data handling and hosting security.
