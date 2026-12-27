# Phase 3 • GitHub Actions and CI/CD

**Chandan Kumar K · Private review · 27 December 2026**

Both drafts are ready to review. No branch, commit, push, pull request, server change or public deployment has been made. All recorded results are local.

| Repository | GitHub main used for comparison | Proposed work |
| --- | --- | --- |
| [DriveDesk](https://github.com/chandanKumar-k/DriveDesk) | [a19a51e](https://github.com/chandanKumar-k/DriveDesk/tree/a19a51e90dba57e62a7683f8ac3e515d313d227e) | 7 files for automation, staging and documentation. Application code stays unchanged. |
| [LastSeat](https://github.com/chandanKumar-k/LastSeat) | [21fcfd5](https://github.com/chandanKumar-k/LastSeat/tree/21fcfd5085ab5e133dbfe8afd44606c455b7669c) | Restore the missing project first. A separate 7-file patch adds automation, staging and documentation. |

## 1. Understand GitHub Actions

Remember running `python -m pytest` before your attendance CLI pull request? With **continuous integration (CI)**, a fresh computer called a runner does that work for each matching change. GitHub shows the commands, their output and a pass or failure for each job.

**Continuous delivery** also prepares a tested package. **Continuous deployment** can install that package on a server automatically. These drafts keep the server step off by default.

## 2. Read the YAML

Open `proposed/DriveDesk/.github/workflows/ci.yml` inside the ZIP. The corresponding LastSeat file has the same structure. This excerpt shows how to read it.

```yaml
'on':
  push:
    branches: [main, 'ci/**']
  pull_request:
    branches: [main]
```

The indentation groups settings. Under `push`, the list names branches receiving code. Under `pull_request`, the list names the destination. The full file also includes a manual trigger.

| Key | Meaning in these projects |
| --- | --- |
| `jobs` | The two jobs are `verify` and `deploy`. |
| `runs-on` | GitHub should allocate an Ubuntu runner. |
| `services` | Start a temporary PostgreSQL database for the job. |
| `steps` | Perform the listed tasks in order. A dash begins a step. |
| `uses` | Run a reusable action. The long identifier pins its code to a specific revision. |
| `run` | Execute a command. A vertical bar means a block of commands follows. |
| `needs: verify` | Deployment requires successful verification. |
| `if` | Check extra conditions, such as the repository, branch and deployment choice. |

## 3. Follow your first automated run

With approval, pushing to a new `ci/phase-3` branch in each public repository would make the changes visible and start the checks. In GitHub, open **Actions → CI and staging → Test, build and verify** for the project. A skipped deploy job is expected on this branch.

If a check fails, expand the first red step, find the first error and reproduce that command locally. A follow-up push to the same branch runs the checks again.

## 4. Know what gets tested

Both workflows install Python 3.12 and Node.js 24. Each starts PostgreSQL 16, migrates one disposable database with Alembic and uses a separate database for tests. The runner generates a temporary signing key.

| Local verification | DriveDesk | LastSeat |
| --- | --- | --- |
| Python tests | 27 passed | 13 passed, including 7 PostgreSQL cases |
| Browser and integration checks | 12 Chromium tests passed across student and officer workflows | Separate live API check passed for registration, booking, WebSocket update and retry |
| Alembic upgrade and schema check | Passed | Passed, including a separate downgrade and re-upgrade rehearsal on an empty database |
| Frontend | ESLint, TypeScript and Vite passed | TypeScript and Vite passed |
| Release archive | API, page and JavaScript matched | API, page and JavaScript matched |
| Failed service restart | Previous app restored in local simulation | Previous app restored in local simulation |

**52 automated tests passed.** This counts 27 + 12 + 13. The separate smoke checks are additional. Both workflows passed actionlint and schema validation. ShellCheck passed on the scripts. One DriveDesk test-client deprecation warning remains. The local browser run used an available Chromium executable. The hosted browser installer, GitHub runner, SSH transfer and real systemd service still need live verification.

**Why the database matters.** LastSeat originally skipped five concurrency tests when setup failed. The proposed fixture uses an isolated schema per test. Removing the test database setting with CI enabled now fails the run, which I checked separately. The 50-person race must produce exactly one reservation for the last seat. Simultaneous retries should return that same booking.

## 5. Build once and control deployment

Both workflows build the frontend, package the application, unpack a clean copy, start it on localhost and check the API, HTML and JavaScript. Successful runs on `main` retain the tested archive for seven days. The archive excludes local databases, environment files, dependency folders and test data.

The proposed **staging** server is a private place to try a release. The app listens on the host's loopback address. There is no live URL yet. Deployment requires a separately provisioned Linux host, a dedicated staging database, a protected GitHub environment and four SSH settings. See each project's `docs/CI-CD.md` for setup, recovery and the optional automatic switch. Keep that switch disabled during review.

A failed restart restores the previous application if available. Database migrations are never automatically undone. Back up existing data separately before applying migrations.

## 6. Read the badge

Each proposed README links to its own Actions workflow. The badge follows `main`. A branch run can pass while the badge is still blank. After the workflow reaches `main` and runs there, click the badge to see the actual jobs. A green check alone does not prove that deployment ran.

## Review the changes before approving

- **DriveDesk** — Read `summary/DriveDesk-01-actions.txt`, then the proposed workflow and README. The existing screenshots and project documentation remain in place.
- **LastSeat restoration** — GitHub has the frontend files at the root and lacks the backend application, migrations and tests referenced in its README. This draft uses the original LastSeat upload to restore the structure, repairs PostgreSQL status handling, corrects retries and waitlist promotion, updates API and WebSocket routing, and prompts for a local demo password. The unsafe race test now checks that the database rejects the duplicate. Two extra regression tests cover retries and seat promotion.
- **Data review** — The additional PostgreSQL migration requires eight existing columns to be non-null. An existing database with missing values needs a separate review. The public repository already tracks `lastseat.db`. Its contents were not examined. The proposals leave that file untouched and exclude it from all packages. Check its contents privately before sharing the project more widely.
- **LastSeat automation** — Read `summary/LastSeat-02-actions.txt` separately. The full checks rely on the restored code.

The `proposed/` folder contains only changed and added files. The patch files also encode moves and removals. Both ordered patch sets were applied to disposable copies and compared byte for byte with the reviewed source. A new branch would be visible publicly. Approval for that step does not authorize merging or deployment.

## Try explaining it in an interview

**What would happen if a change allowed two people to reserve the last seat?** The PostgreSQL race test would fail. The verification job would turn red, the release would not be uploaded and the deployment job would stay skipped. The failing test log would show the developer what went wrong.

Further reading from GitHub · [Workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) · [PostgreSQL services](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers) · [Deployment environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) · [Status badges](https://docs.github.com/en/actions/how-tos/monitor-workflows/add-a-status-badge)
