## Automated archive backups and retention

The scheduled backup worker is a **runtime-side** operation; GitHub Actions only
tests its behavior and does not back up a live server's files.

The one-shot worker is
`python -m scripts.run_scheduled_archive_backup`. It requires
`AUTO_ENGINE_SERVICE_NAME` to identify the systemd service running Auto Engine.
It stops that service, verifies it is no longer active, creates and verifies a
project-plus-deliverables archive, and restarts the service if it was active
before the backup. If the service cannot be stopped, the backup is refused.
If restart fails, the worker reports an error rather than claiming success.

The supplied systemd unit and timer are deployment templates, not enabled
production configuration. Before installing them, an operator must adjust
`WorkingDirectory`, the Python executable, service name, project directory,
deliverables directory, and backup destination to match the actual host.
The timer runs daily and keeps the newest 14 verified archives by default.
Configure `AUTO_ENGINE_BACKUP_RETENTION` from 1 to 365 to change retention.
Only archives that pass full verification are eligible for automatic deletion;
unverified folders are preserved for investigation.

Backups are stored separately from the live project and artifact directories,
but the default example is still on the same host. Production deployment should
copy verified backups to an encrypted, access-controlled off-host destination.
The backup manifest is integrity-checked but not digitally signed or encrypted
by this feature. Do not store backup files in a public or client-accessible path.

The scheduled stop/start creates a short maintenance interruption. This is an
intentional consistency boundary: the current project JSON and history files
are not protected by a shared cross-process read/write lock, so the scheduler
does not pretend that an online copy is safe. The service unit runs with the
privileges needed to stop and start the configured service; restrict access to
the unit, its environment, and the backup directory.

A scheduled backup is not considered successful until the created archive
passes verification. Retention is applied only after that verification.
