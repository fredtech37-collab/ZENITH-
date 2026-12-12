"""Sauvegarde cohérente de la base SQLite active et des fichiers nécessaires."""
import os, sqlite3, zipfile, tempfile
from pathlib import Path
from datetime import datetime, timedelta

BASE = Path(__file__).resolve().parent

def create_backup(db_path=None, backup_dir=None, keep_days=30):
    db_path = Path(db_path or os.environ.get('ZENITH_DB', BASE / 'data' / 'zenith.db'))
    backup_dir = Path(backup_dir or BASE / 'data' / 'backups')
    backup_dir.mkdir(parents=True, exist_ok=True)
    if not db_path.exists():
        raise FileNotFoundError(f'Base introuvable : {db_path}')
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    final_zip = backup_dir / f'ZENITH_BACKUP_{stamp}.zip'
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / 'zenith.db'
        src = sqlite3.connect(str(db_path), timeout=30)
        dst = sqlite3.connect(str(snapshot))
        try:
            src.execute('PRAGMA busy_timeout=30000')
            src.backup(dst)
            check = dst.execute('PRAGMA integrity_check').fetchone()[0]
            if check != 'ok':
                raise RuntimeError(f'Contrôle SQLite échoué : {check}')
        finally:
            dst.close(); src.close()
        with zipfile.ZipFile(final_zip, 'w', zipfile.ZIP_DEFLATED) as z:
            z.write(snapshot, 'data/zenith.db')
            for rel in ('data/secret.key', 'data/biometric.key'):
                p = BASE / rel
                if p.exists(): z.write(p, rel)
            employee_photos = BASE / 'data' / 'employee_photos'
            if employee_photos.exists():
                for p in employee_photos.rglob('*'):
                    if p.is_file(): z.write(p, str(Path('data/employee_photos') / p.relative_to(employee_photos)))
            uploads = BASE / 'static' / 'uploads'
            if uploads.exists():
                for p in uploads.rglob('*'):
                    if p.is_file(): z.write(p, str(Path('static/uploads') / p.relative_to(uploads)))
    cutoff = datetime.now() - timedelta(days=keep_days)
    for old in backup_dir.glob('ZENITH_BACKUP_*.zip'):
        if datetime.fromtimestamp(old.stat().st_mtime) < cutoff:
            old.unlink(missing_ok=True)
    return final_zip

if __name__ == '__main__':
    print(f'Sauvegarde créée : {create_backup()}')
