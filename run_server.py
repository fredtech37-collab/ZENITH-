import logging
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
log_dir = BASE / 'logs'
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    filename=str(log_dir / 'server.log'),
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    encoding='utf-8'
)

try:
    # Import after configuring the log so missing dependencies are recorded too.
    from app import app, init_db
    from waitress import serve

    init_db()
    host = os.environ.get('ZENITH_HOST', '0.0.0.0')
    port = int(os.environ.get('PORT', '5000'))
    logging.info('Démarrage ZÉNITH GESTION sur %s:%s', host, port)
    serve(app, host=host, port=port, threads=12, ident='ZenithGestion')
except Exception:
    logging.exception('Erreur fatale au démarrage de ZÉNITH GESTION')
    raise
