# InvestTrack — Database Backup & Restoration

## 1. Why Periodic Backups Matter
Never rely on a free-tier database provider as the sole copy of your financial ledger. Export periodic backups to your local machine or encrypted cloud storage.

## 2. Logical PostgreSQL Backup (`pg_dump`)

```bash
# Export a compressed custom-format dump from Neon
pg_dump "$DATABASE_URL" -Fc --no-owner --no-acl -f investtrack_backup_$(date +%Y%m%d).dump
```

## 3. Restore from Backup (`pg_restore`)

```bash
# Restore into a fresh Neon or local PostgreSQL database
pg_restore --no-owner --no-acl --clean --if-exists -d "$NEW_DATABASE_URL" investtrack_backup_YYYYMMDD.dump
```

## 4. Application-Level Exports
In addition to `pg_dump`, you can periodically download the **7-worksheet Excel (XLSX)** report and **Transactions CSV** from `/reports` as human-readable offline archives.
