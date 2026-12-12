import os, sqlite3, secrets, hashlib, hmac, json, re, mimetypes, smtplib, ssl, ipaddress, logging, traceback, math
from datetime import datetime, date, timedelta, time
from functools import wraps
from flask import Flask, g, request, redirect, url_for, session, flash, render_template, jsonify, send_file, abort
from werkzeug.security import generate_password_hash, check_password_hash
from io import BytesIO
from email.message import EmailMessage
from urllib.parse import urlparse, quote
from werkzeug.utils import secure_filename
try:
    import requests
except ImportError:
    requests = None

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get('ZENITH_DB', os.path.join(BASE, 'data', 'zenith.db'))
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
app = Flask(__name__)
# Keep Flask sessions valid after a Windows restart. The secret key is created once
# in data/secret.key and must be included in protected backups.
_secret_env = os.environ.get('ZENITH_SECRET', '').strip()
_secret_path = os.path.join(BASE, 'data', 'secret.key')
os.makedirs(os.path.dirname(_secret_path), exist_ok=True)
if _secret_env:
    _persistent_secret = _secret_env
else:
    try:
        with open(_secret_path, 'r', encoding='utf-8') as _secret_file:
            _persistent_secret = _secret_file.read().strip()
    except FileNotFoundError:
        _persistent_secret = secrets.token_urlsafe(48)
        try:
            with open(_secret_path, 'x', encoding='utf-8') as _secret_file:
                _secret_file.write(_persistent_secret)
        except FileExistsError:
            with open(_secret_path, 'r', encoding='utf-8') as _secret_file:
                _persistent_secret = _secret_file.read().strip()
app.secret_key = _persistent_secret
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.environ.get('ZENITH_HTTPS_ONLY','0') == '1', PERMANENT_SESSION_LIFETIME=__import__('datetime').timedelta(days=30), MAX_CONTENT_LENGTH=2 * 1024 * 1024)
UPLOAD_DIR = os.path.join(BASE, 'static', 'uploads')
os.makedirs(UPLOAD_DIR, exist_ok=True)
ALLOWED_LOGO_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp'}
ALLOWED_CAMPAIGN_EXTENSIONS = {'.png', '.jpg', '.jpeg'}
WA_API_VERSION = os.environ.get('META_WA_API_VERSION', '')
SITES = ['MOBUTU I', 'MOBUTU II', 'MOBUTU III', 'LOMAMI']

def public_base_url():
    """URL publique explicite ou fournie par le tunnel temporaire."""
    configured = os.environ.get('ZENITH_PUBLIC_URL', '').strip().rstrip('/')
    if configured:
        return configured
    try:
        with open(os.path.join(BASE, 'data', 'public_url.txt'), 'r', encoding='utf-8') as handle:
            discovered = handle.read().strip().rstrip('/')
        if discovered.startswith('https://'):
            return discovered
    except OSError:
        pass
    return ''


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=30)
        g.db.execute('PRAGMA busy_timeout=30000')
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
    return g.db

@app.teardown_appcontext
def close_db(exc):
    conn = g.pop('db', None)
    if conn is not None: conn.close()



@app.before_request
def protect_technician_actions():
    protected={'invoice_settings','logo_gallery','campaigns','send_campaign','revoke_customer_consent','users','user_action','issue_qr','report_settings','reports','cash_expense','cash_close','cash_correction_request','cash_correction_review','whatsapp_connection_test','attendance_manual','attendance_scan_page','attendance_employee_qr_scan','attendance_rules_save','attendance_exception_create','attendance_exception_review','biometric_settings','biometric_test','biometric_sync','biometric_push_employee','create_manual_message_batch','manual_message_batch','inventories','inventory_detail','new_invoice','new_sale','products','stock_receipt','product_stock','transfers','void_invoice','store_settings','invoice_preview','my_profile','employee_directory','employee_detail','attendance_report_visa','employee_card_editor'}
    if request.method=='POST' and request.endpoint in protected:
        expected=session.get('csrf_token')
        supplied=request.form.get('csrf_token','') or request.headers.get('X-CSRF-Token','')
        if not expected or not hmac.compare_digest(expected,supplied):
            abort(400)

def init_db():
    # Before the first V25 additive schema change, preserve a consistent V24 snapshot.
    if os.path.exists(DB_PATH):
        probe=sqlite3.connect(DB_PATH,timeout=30)
        try:
            existing={r[1] for r in probe.execute('PRAGMA table_info(users)').fetchall()}
            if existing and 'matricule' not in existing:
                backup_dir=os.path.join(BASE,'data','backups'); os.makedirs(backup_dir,exist_ok=True)
                stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
                backup_path=os.path.join(backup_dir,f'ZENITH_AVANT_V25_{stamp}.db')
                snapshot=sqlite3.connect(backup_path)
                try: probe.backup(snapshot)
                finally: snapshot.close()
        finally: probe.close()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute('PRAGMA busy_timeout=30000')
    conn.execute('PRAGMA journal_mode=WAL')
    conn.executescript('''
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, full_name TEXT NOT NULL, role TEXT NOT NULL, site TEXT, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS user_permissions(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, permission_key TEXT NOT NULL, allowed INTEGER NOT NULL CHECK(allowed IN (0,1)), updated_by INTEGER REFERENCES users(id), updated_at TEXT NOT NULL, PRIMARY KEY(user_id,permission_key));
    CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, invoice_no TEXT UNIQUE NOT NULL, site TEXT NOT NULL, customer_name TEXT NOT NULL, customer_phone TEXT, customer_address TEXT, currency TEXT NOT NULL DEFAULT 'USD', subtotal REAL NOT NULL, tax_rate REAL NOT NULL DEFAULT 0, tax_included INTEGER NOT NULL DEFAULT 0, tax_amount REAL NOT NULL DEFAULT 0, total REAL NOT NULL, paid REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'VALIDATED', notes TEXT, created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL, voided_at TEXT, voided_by INTEGER REFERENCES users(id), void_reason TEXT, invoice_type TEXT NOT NULL DEFAULT 'FACTURE');
    CREATE TABLE IF NOT EXISTS invoice_items(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id), description TEXT NOT NULL, quantity REAL NOT NULL, unit_price REAL NOT NULL, line_total REAL NOT NULL, unit TEXT NOT NULL DEFAULT 'pièce');
    CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL, entity TEXT NOT NULL, entity_id INTEGER, details TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, sku TEXT UNIQUE NOT NULL, name TEXT NOT NULL, category TEXT, unit TEXT NOT NULL DEFAULT 'pièce', purchase_price REAL NOT NULL DEFAULT 0, sale_price REAL NOT NULL DEFAULT 0, currency TEXT NOT NULL DEFAULT 'USD', active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, barcode TEXT NOT NULL DEFAULT '');
    CREATE TABLE IF NOT EXISTS site_stock(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), site TEXT NOT NULL, quantity REAL NOT NULL DEFAULT 0 CHECK(quantity>=0), updated_at TEXT NOT NULL, UNIQUE(product_id,site));
    CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), site TEXT NOT NULL, movement_type TEXT NOT NULL CHECK(movement_type IN ('INITIAL','RECEIPT','SALE','ADJUSTMENT','TRANSFER_IN','TRANSFER_OUT','SALE_REVERSAL')), quantity REAL NOT NULL, reference TEXT, note TEXT, actor_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS cash_transactions(id INTEGER PRIMARY KEY, site TEXT NOT NULL, invoice_id INTEGER REFERENCES invoices(id), transaction_type TEXT NOT NULL CHECK(transaction_type IN ('SALE_PAYMENT','REFUND','MANUAL_IN','MANUAL_OUT')), amount REAL NOT NULL, currency TEXT NOT NULL, description TEXT, actor_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS refund_requests(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL UNIQUE REFERENCES invoices(id), amount REAL NOT NULL, currency TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING', reason TEXT NOT NULL, requested_by INTEGER REFERENCES users(id), requested_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT, email TEXT, address TEXT, tax_id TEXT, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS purchases(id INTEGER PRIMARY KEY, purchase_no TEXT UNIQUE NOT NULL, supplier_id INTEGER NOT NULL REFERENCES suppliers(id), site TEXT NOT NULL, supplier_invoice_no TEXT, currency TEXT NOT NULL, subtotal REAL NOT NULL, total REAL NOT NULL, paid REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'RECEIVED', notes TEXT, created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS purchase_items(id INTEGER PRIMARY KEY, purchase_id INTEGER NOT NULL REFERENCES purchases(id), product_id INTEGER NOT NULL REFERENCES products(id), description TEXT NOT NULL, quantity REAL NOT NULL CHECK(quantity>0), unit_cost REAL NOT NULL CHECK(unit_cost>=0), line_total REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS supplier_payments(id INTEGER PRIMARY KEY, purchase_id INTEGER NOT NULL REFERENCES purchases(id), supplier_id INTEGER NOT NULL REFERENCES suppliers(id), site TEXT NOT NULL, amount REAL NOT NULL CHECK(amount>0), currency TEXT NOT NULL, method TEXT NOT NULL, reference TEXT, note TEXT, actor_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_purchases_date ON purchases(created_at);
    CREATE INDEX IF NOT EXISTS idx_purchases_supplier ON purchases(supplier_id);
    CREATE INDEX IF NOT EXISTS idx_supplier_payments_purchase ON supplier_payments(purchase_id);
    CREATE INDEX IF NOT EXISTS idx_stock_site ON site_stock(site);
    CREATE INDEX IF NOT EXISTS idx_stock_movements_date ON stock_movements(created_at);
    CREATE INDEX IF NOT EXISTS idx_cash_site_date ON cash_transactions(site,created_at);
    CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), site TEXT NOT NULL, event TEXT NOT NULL CHECK(event IN ('ARRIVAL','DEPARTURE')), scanned_at TEXT NOT NULL, qr_token_hash TEXT NOT NULL, device_label TEXT, source TEXT NOT NULL DEFAULT 'QR', recorded_by INTEGER REFERENCES users(id), reason TEXT NOT NULL DEFAULT '', UNIQUE(user_id, site, event, scanned_at));
    CREATE TABLE IF NOT EXISTS attendance_report_visas(id INTEGER PRIMARY KEY, period_start TEXT NOT NULL, period_end TEXT NOT NULL, site_scope TEXT NOT NULL, report_hash TEXT NOT NULL, signed_by INTEGER NOT NULL REFERENCES users(id), signed_by_name TEXT NOT NULL, signed_at TEXT NOT NULL, UNIQUE(period_start,period_end,site_scope,report_hash));
    CREATE TABLE IF NOT EXISTS employee_qr(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), token_hash TEXT NOT NULL UNIQUE, active INTEGER NOT NULL DEFAULT 1, issued_at TEXT NOT NULL, revoked_at TEXT);
    CREATE TABLE IF NOT EXISTS employee_card_design(id INTEGER PRIMARY KEY CHECK(id=1), design_json TEXT NOT NULL DEFAULT '{}', updated_by INTEGER REFERENCES users(id), updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS attendance_rules(site TEXT PRIMARY KEY, start_time TEXT NOT NULL, end_time TEXT NOT NULL, grace_minutes INTEGER NOT NULL DEFAULT 0 CHECK(grace_minutes BETWEEN 0 AND 180), workdays TEXT NOT NULL, updated_by INTEGER REFERENCES users(id), updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS attendance_exceptions(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), site TEXT NOT NULL, exception_date TEXT NOT NULL, exception_type TEXT NOT NULL CHECK(exception_type IN ('ABSENCE','LEAVE','MISSION','SICK')), status TEXT NOT NULL DEFAULT 'DECLARED' CHECK(status IN ('DECLARED','APPROVED','REJECTED')), reason TEXT NOT NULL, created_by INTEGER REFERENCES users(id), reviewed_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL, reviewed_at TEXT, UNIQUE(user_id,site,exception_date));
    CREATE INDEX IF NOT EXISTS idx_attendance_exception_date ON attendance_exceptions(site,exception_date,status);
    CREATE TABLE IF NOT EXISTS invoice_profile(id INTEGER PRIMARY KEY CHECK(id=1), company_name TEXT NOT NULL DEFAULT 'ZÉNITH INFORMATIQUE ET BUREAUTIQUE', trade_name TEXT DEFAULT 'ZÉNITH', address TEXT DEFAULT '', phone TEXT DEFAULT '', email TEXT DEFAULT '', rccm TEXT DEFAULT '', id_nat TEXT DEFAULT '', nif TEXT DEFAULT '', tax_number TEXT DEFAULT '', website TEXT DEFAULT '', invoice_prefix TEXT DEFAULT 'ZEN', footer_text TEXT DEFAULT 'Merci pour votre confiance.', logo_filename TEXT DEFAULT '', primary_color TEXT DEFAULT '#17365d', design_json TEXT NOT NULL DEFAULT '{}', footer_image_filename TEXT DEFAULT '', invoice_label TEXT NOT NULL DEFAULT 'FACTURE', proforma_label TEXT NOT NULL DEFAULT 'FACTURE PROFORMA', default_tax_rate REAL NOT NULL DEFAULT 0, additional_info TEXT DEFAULT '', updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS app_branding(id INTEGER PRIMARY KEY CHECK(id=1), app_icon_filename TEXT NOT NULL DEFAULT '', watermark_filename TEXT NOT NULL DEFAULT '', watermark_opacity REAL NOT NULL DEFAULT 0.07, watermark_size INTEGER NOT NULL DEFAULT 360, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS stores(name TEXT PRIMARY KEY, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, created_by INTEGER REFERENCES users(id));
    CREATE TABLE IF NOT EXISTS offline_attendance_tokens(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, site TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, expires_at TEXT NOT NULL, created_at TEXT NOT NULL, revoked_at TEXT);
    CREATE INDEX IF NOT EXISTS idx_offline_attendance_user ON offline_attendance_tokens(user_id,site,expires_at);
    CREATE TABLE IF NOT EXISTS attendance_day_rules(site TEXT NOT NULL, weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6), enabled INTEGER NOT NULL DEFAULT 0, start_time TEXT DEFAULT '', end_time TEXT DEFAULT '', grace_minutes INTEGER NOT NULL DEFAULT 0 CHECK(grace_minutes BETWEEN 0 AND 180), updated_by INTEGER REFERENCES users(id), updated_at TEXT NOT NULL, PRIMARY KEY(site,weekday));
    CREATE TABLE IF NOT EXISTS biometric_device(id INTEGER PRIMARY KEY CHECK(id=1), label TEXT NOT NULL DEFAULT 'BIOMÉTRIQUE CENTRAL – MOBUTU II', site TEXT NOT NULL DEFAULT 'MOBUTU II', host TEXT NOT NULL DEFAULT '', port INTEGER NOT NULL DEFAULT 80, username TEXT NOT NULL DEFAULT '', password_cipher TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 0, last_sync_at TEXT, last_sync_status TEXT DEFAULT 'NON CONFIGURÉ', updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS biometric_events(id INTEGER PRIMARY KEY, event_key TEXT NOT NULL UNIQUE, employee_no TEXT NOT NULL DEFAULT '', event_time TEXT NOT NULL, attendance_status TEXT NOT NULL DEFAULT '', user_id INTEGER REFERENCES users(id), mapped_event TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'NON_ASSOCIÉ', raw_json TEXT NOT NULL, imported_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_biometric_events_time ON biometric_events(event_time);
    CREATE TABLE IF NOT EXISTS stock_transfers(id INTEGER PRIMARY KEY, transfer_no TEXT UNIQUE NOT NULL, from_site TEXT NOT NULL, to_site TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'COMPLETED', note TEXT, created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS stock_transfer_items(id INTEGER PRIMARY KEY, transfer_id INTEGER NOT NULL REFERENCES stock_transfers(id), product_id INTEGER NOT NULL REFERENCES products(id), quantity REAL NOT NULL CHECK(quantity>0));
    CREATE INDEX IF NOT EXISTS idx_transfer_date ON stock_transfers(created_at);
    CREATE INDEX IF NOT EXISTS idx_invoice_date ON invoices(created_at);
    CREATE INDEX IF NOT EXISTS idx_invoice_customer ON invoices(customer_name);
    CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(scanned_at);
    CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, phone TEXT NOT NULL UNIQUE, phone_display TEXT NOT NULL, address TEXT DEFAULT '', email TEXT DEFAULT '', marketing_opt_in INTEGER NOT NULL DEFAULT 0, first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL, last_site TEXT);
    CREATE TABLE IF NOT EXISTS customer_sites(customer_id INTEGER NOT NULL REFERENCES customers(id), site TEXT NOT NULL, first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL, PRIMARY KEY(customer_id,site));
    CREATE INDEX IF NOT EXISTS idx_customers_name ON customers(full_name);
    CREATE TABLE IF NOT EXISTS campaign_media(id INTEGER PRIMARY KEY, filename TEXT NOT NULL UNIQUE, original_name TEXT NOT NULL, uploaded_at TEXT NOT NULL, uploaded_by INTEGER REFERENCES users(id));
    CREATE TABLE IF NOT EXISTS campaigns(id INTEGER PRIMARY KEY, title TEXT NOT NULL, message TEXT NOT NULL, media_filename TEXT, status TEXT NOT NULL DEFAULT 'DRAFT', recipient_count INTEGER NOT NULL DEFAULT 0, sent_count INTEGER NOT NULL DEFAULT 0, failed_count INTEGER NOT NULL DEFAULT 0, created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL, sent_at TEXT, template_name TEXT DEFAULT '', template_language TEXT DEFAULT 'fr');
    CREATE TABLE IF NOT EXISTS campaign_deliveries(id INTEGER PRIMARY KEY, campaign_id INTEGER NOT NULL REFERENCES campaigns(id), customer_id INTEGER NOT NULL REFERENCES customers(id), phone TEXT NOT NULL, status TEXT NOT NULL, provider_message_id TEXT, error TEXT, sent_at TEXT, UNIQUE(campaign_id,customer_id));
    CREATE TABLE IF NOT EXISTS manual_message_batches(id INTEGER PRIMARY KEY, title TEXT NOT NULL, message TEXT NOT NULL, purpose TEXT NOT NULL DEFAULT 'SERVICE', created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS manual_message_recipients(id INTEGER PRIMARY KEY, batch_id INTEGER NOT NULL REFERENCES manual_message_batches(id) ON DELETE CASCADE, customer_id INTEGER NOT NULL REFERENCES customers(id), phone TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING', opened_at TEXT, processed_at TEXT, UNIQUE(batch_id,customer_id));
    CREATE INDEX IF NOT EXISTS idx_manual_message_batch ON manual_message_recipients(batch_id,status,id);
    CREATE TABLE IF NOT EXISTS inventory_sessions(id INTEGER PRIMARY KEY, site TEXT NOT NULL, period TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'OPEN', note TEXT DEFAULT '', created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL, validated_by INTEGER REFERENCES users(id), validated_at TEXT, UNIQUE(site,period));
    CREATE TABLE IF NOT EXISTS inventory_counts(id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES inventory_sessions(id) ON DELETE CASCADE, product_id INTEGER NOT NULL REFERENCES products(id), theoretical REAL NOT NULL, counted REAL NOT NULL, note TEXT DEFAULT '', counted_by INTEGER REFERENCES users(id), counted_at TEXT NOT NULL, UNIQUE(session_id,product_id));
    CREATE INDEX IF NOT EXISTS idx_campaign_delivery ON campaign_deliveries(campaign_id,status);
    CREATE TABLE IF NOT EXISTS report_settings(id INTEGER PRIMARY KEY CHECK(id=1), boss_email TEXT NOT NULL DEFAULT '', updated_by INTEGER REFERENCES users(id), updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS report_dispatches(id INTEGER PRIMARY KEY, recipient_email TEXT NOT NULL, period_start TEXT NOT NULL, period_end TEXT NOT NULL, site_scope TEXT NOT NULL, status TEXT NOT NULL, error_message TEXT, actor_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_report_dispatch_date ON report_dispatches(created_at);
    CREATE TABLE IF NOT EXISTS cash_expenses(
        id INTEGER PRIMARY KEY,
        cash_transaction_id INTEGER NOT NULL UNIQUE REFERENCES cash_transactions(id),
        site TEXT NOT NULL,
        category TEXT NOT NULL,
        description TEXT NOT NULL,
        amount REAL NOT NULL CHECK(amount>0),
        currency TEXT NOT NULL CHECK(currency IN ('USD','CDF')),
        payment_method TEXT NOT NULL,
        receipt_reference TEXT DEFAULT '',
        actor_id INTEGER REFERENCES users(id),
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_cash_expenses_site_date ON cash_expenses(site,created_at);
    CREATE TABLE IF NOT EXISTS cash_closings(
        id INTEGER PRIMARY KEY,
        site TEXT NOT NULL,
        currency TEXT NOT NULL CHECK(currency IN ('USD','CDF')),
        closing_date TEXT NOT NULL,
        opening_balance REAL NOT NULL,
        cash_in REAL NOT NULL,
        cash_out REAL NOT NULL,
        expected_balance REAL NOT NULL,
        counted_balance REAL NOT NULL,
        difference REAL NOT NULL,
        notes TEXT DEFAULT '',
        closed_by INTEGER REFERENCES users(id),
        closed_at TEXT NOT NULL,
        UNIQUE(site,currency,closing_date)
    );
    CREATE INDEX IF NOT EXISTS idx_cash_closings_date ON cash_closings(closing_date,site);
    CREATE TABLE IF NOT EXISTS cash_closing_corrections(
        id INTEGER PRIMARY KEY,
        closing_id INTEGER NOT NULL REFERENCES cash_closings(id),
        site TEXT NOT NULL,
        currency TEXT NOT NULL CHECK(currency IN ('USD','CDF')),
        amount REAL NOT NULL CHECK(amount != 0),
        reason TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','APPROVED','REJECTED')),
        requested_by INTEGER NOT NULL REFERENCES users(id),
        requested_at TEXT NOT NULL,
        reviewed_by INTEGER REFERENCES users(id),
        reviewed_at TEXT,
        decision_note TEXT DEFAULT ''
    );
    CREATE INDEX IF NOT EXISTS idx_cash_corrections_closing ON cash_closing_corrections(closing_id,status);
    CREATE TRIGGER IF NOT EXISTS trg_no_cash_after_closing
    BEFORE INSERT ON cash_transactions
    WHEN EXISTS (SELECT 1 FROM cash_closings c WHERE c.site=NEW.site AND c.currency=NEW.currency AND c.closing_date=date(NEW.created_at))
    BEGIN SELECT RAISE(ABORT,'La caisse de cette journée est déjà clôturée.'); END;
    CREATE TRIGGER IF NOT EXISTS trg_no_update_closed_cash
    BEFORE UPDATE ON cash_transactions
    WHEN EXISTS (SELECT 1 FROM cash_closings c WHERE c.site=OLD.site AND c.currency=OLD.currency AND c.closing_date=date(OLD.created_at))
    BEGIN SELECT RAISE(ABORT,'Un mouvement d’une caisse clôturée ne peut pas être modifié.'); END;
    CREATE TRIGGER IF NOT EXISTS trg_no_delete_closed_cash
    BEFORE DELETE ON cash_transactions
    WHEN EXISTS (SELECT 1 FROM cash_closings c WHERE c.site=OLD.site AND c.currency=OLD.currency AND c.closing_date=date(OLD.created_at))
    BEGIN SELECT RAISE(ABORT,'Un mouvement d’une caisse clôturée ne peut pas être supprimé.'); END;
    ''' )
    conn.execute("INSERT OR IGNORE INTO report_settings(id,boss_email,updated_at) VALUES(1,'',?)", (datetime.now().isoformat(timespec='seconds'),))
    conn.execute("INSERT OR IGNORE INTO app_branding(id,app_icon_filename,watermark_filename,watermark_opacity,watermark_size,updated_at) VALUES(1,'','',0.07,360,?)", (datetime.now().isoformat(timespec='seconds'),))
    for _site in ['MOBUTU I','MOBUTU II','MOBUTU III','LOMAMI']:
        conn.execute('INSERT OR IGNORE INTO stores(name,active,created_at) VALUES(?,1,?)',(_site,datetime.now().isoformat(timespec='seconds')))
    global SITES
    SITES=[r[0] for r in conn.execute("SELECT name FROM stores WHERE active=1 ORDER BY CASE name WHEN 'MOBUTU I' THEN 1 WHEN 'MOBUTU II' THEN 2 WHEN 'MOBUTU III' THEN 3 WHEN 'LOMAMI' THEN 4 ELSE 5 END,name").fetchall()]
    product_cols={r[1] for r in conn.execute('PRAGMA table_info(products)').fetchall()}
    if 'barcode' not in product_cols: conn.execute("ALTER TABLE products ADD COLUMN barcode TEXT NOT NULL DEFAULT ''")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_products_barcode_unique ON products(barcode) WHERE barcode<>''")
    item_cols={r[1] for r in conn.execute('PRAGMA table_info(invoice_items)').fetchall()}
    if 'unit' not in item_cols: conn.execute("ALTER TABLE invoice_items ADD COLUMN unit TEXT NOT NULL DEFAULT 'pièce'")
    user_cols={r[1] for r in conn.execute('PRAGMA table_info(users)').fetchall()}
    if 'whatsapp' not in user_cols: conn.execute("ALTER TABLE users ADD COLUMN whatsapp TEXT NOT NULL DEFAULT ''")
    # V25 — professional employee profile fields; additive migration preserves V24 accounts.
    profile_columns={
        'matricule': "TEXT NOT NULL DEFAULT ''", 'first_name': "TEXT NOT NULL DEFAULT ''",
        'last_name': "TEXT NOT NULL DEFAULT ''", 'job_title': "TEXT NOT NULL DEFAULT ''",
        'phone': "TEXT NOT NULL DEFAULT ''", 'email': "TEXT NOT NULL DEFAULT ''",
        'hired_on': "TEXT NOT NULL DEFAULT ''", 'profile_photo': "TEXT NOT NULL DEFAULT ''"
    }
    for column, definition in profile_columns.items():
        if column not in user_cols: conn.execute(f'ALTER TABLE users ADD COLUMN {column} {definition}')
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_matricule_unique ON users(matricule) WHERE matricule<>''")
    invoice_cols={r[1] for r in conn.execute('PRAGMA table_info(invoices)').fetchall()}
    if 'invoice_type' not in invoice_cols: conn.execute("ALTER TABLE invoices ADD COLUMN invoice_type TEXT NOT NULL DEFAULT 'FACTURE'")
    if 'customer_id' not in invoice_cols:
        conn.execute('ALTER TABLE invoices ADD COLUMN customer_id INTEGER REFERENCES customers(id)')
    if 'design_snapshot' not in invoice_cols: conn.execute("ALTER TABLE invoices ADD COLUMN design_snapshot TEXT NOT NULL DEFAULT ''")
    if 'profile_snapshot' not in invoice_cols: conn.execute("ALTER TABLE invoices ADD COLUMN profile_snapshot TEXT NOT NULL DEFAULT ''")
    conn.execute("INSERT OR IGNORE INTO biometric_device(id,label,site,host,port,username,password_cipher,enabled,updated_at) VALUES(1,'BIOMÉTRIQUE CENTRAL – MOBUTU II','MOBUTU II','',80,'','',0,?)",(datetime.now().isoformat(timespec='seconds'),))
    attendance_cols={r[1] for r in conn.execute('PRAGMA table_info(attendance)').fetchall()}
    if 'source' not in attendance_cols: conn.execute("ALTER TABLE attendance ADD COLUMN source TEXT NOT NULL DEFAULT 'QR'")
    if 'recorded_by' not in attendance_cols: conn.execute('ALTER TABLE attendance ADD COLUMN recorded_by INTEGER REFERENCES users(id)')
    if 'reason' not in attendance_cols: conn.execute("ALTER TABLE attendance ADD COLUMN reason TEXT NOT NULL DEFAULT ''")
    conn.execute('CREATE INDEX IF NOT EXISTS idx_attendance_user_site_date ON attendance(user_id,site,scanned_at)')
    profile_cols={r[1] for r in conn.execute('PRAGMA table_info(invoice_profile)').fetchall()}
    for col,definition in [('design_json',"TEXT NOT NULL DEFAULT '{}'"),('footer_image_filename',"TEXT DEFAULT ''"),('invoice_label',"TEXT NOT NULL DEFAULT 'FACTURE'"),('proforma_label',"TEXT NOT NULL DEFAULT 'FACTURE PROFORMA'"),('default_tax_rate','REAL NOT NULL DEFAULT 0'),('additional_info',"TEXT DEFAULT ''")]:
        if col not in profile_cols: conn.execute(f'ALTER TABLE invoice_profile ADD COLUMN {col} {definition}')
    # Carry forward legacy weekly hours to each enabled day, preserving existing schedules.
    legacy_rules=conn.execute('SELECT * FROM attendance_rules').fetchall()
    for old in legacy_rules:
        for weekday in [int(x) for x in old[4].split(',') if x!='']:
            conn.execute('INSERT OR IGNORE INTO attendance_day_rules(site,weekday,enabled,start_time,end_time,grace_minutes,updated_by,updated_at) VALUES(?,?,1,?,?,?,?,?)',(old[0],weekday,old[1],old[2],old[3],old[5],old[6]))
    campaign_cols={r[1] for r in conn.execute('PRAGMA table_info(campaigns)').fetchall()}
    if 'template_name' not in campaign_cols: conn.execute("ALTER TABLE campaigns ADD COLUMN template_name TEXT DEFAULT ''")
    if 'template_language' not in campaign_cols: conn.execute("ALTER TABLE campaigns ADD COLUMN template_language TEXT DEFAULT 'fr'")
    # Starter catalogue: generic references, no invented prices or stock quantities.
    # The technician can complete prices and add the company's exact references.
    starter = [
      ('PC-DESK-001','Ordinateur de bureau complet','Informatique','pièce'),('PC-LAP-001','Ordinateur portable','Informatique','pièce'),('PC-AIO-001','Ordinateur tout-en-un','Informatique','pièce'),('PC-MINI-001','Mini PC','Informatique','pièce'),
      ('MON-001','Écran / moniteur','Informatique','pièce'),('MON-002','Écran professionnel 24 pouces','Informatique','pièce'),('KEY-001','Clavier USB','Accessoires informatiques','pièce'),('KEY-002','Clavier sans fil','Accessoires informatiques','pièce'),('MOU-001','Souris USB','Accessoires informatiques','pièce'),('MOU-002','Souris sans fil','Accessoires informatiques','pièce'),('PAD-001','Tapis de souris','Accessoires informatiques','pièce'),
      ('PRN-001','Imprimante jet d’encre','Impression','pièce'),('PRN-002','Imprimante laser','Impression','pièce'),('PRN-003','Imprimante multifonction','Impression','pièce'),('SCAN-001','Scanner de documents','Impression','pièce'),('TON-001','Toner noir','Consommables impression','pièce'),('TON-002','Toner couleur','Consommables impression','pièce'),('INK-001','Encre noire','Consommables impression','flacon'),('INK-002','Encre cyan','Consommables impression','flacon'),('INK-003','Encre magenta','Consommables impression','flacon'),('INK-004','Encre jaune','Consommables impression','flacon'),('DRUM-001','Tambour imprimante','Consommables impression','pièce'),('PAP-A4-001','Papier A4 80 g','Papeterie','rame'),('PAP-A3-001','Papier A3','Papeterie','rame'),('PAP-PH-001','Papier photo','Papeterie','paquet'),
      ('USB-001','Clé USB 16 Go','Stockage','pièce'),('USB-002','Clé USB 32 Go','Stockage','pièce'),('USB-003','Clé USB 64 Go','Stockage','pièce'),('SSD-001','Disque SSD 256 Go','Stockage','pièce'),('SSD-002','Disque SSD 512 Go','Stockage','pièce'),('HDD-001','Disque dur externe 1 To','Stockage','pièce'),('HDD-002','Disque dur interne 1 To','Stockage','pièce'),('RAM-001','Mémoire RAM DDR4','Composants','barrette'),('RAM-002','Mémoire RAM DDR5','Composants','barrette'),('MB-001','Carte mère','Composants','pièce'),('PSU-001','Alimentation PC','Composants','pièce'),('FAN-001','Ventilateur PC','Composants','pièce'),('GPU-001','Carte graphique','Composants','pièce'),
      ('RTR-001','Routeur Wi-Fi','Réseaux','pièce'),('RTR-002','Routeur 4G/5G','Réseaux','pièce'),('SW-001','Switch 8 ports','Réseaux','pièce'),('SW-002','Switch 24 ports','Réseaux','pièce'),('AP-001','Point d’accès Wi-Fi','Réseaux','pièce'),('CAB-001','Câble réseau UTP Cat 6','Réseaux','mètre'),('RJ45-001','Connecteur RJ45','Réseaux','pièce'),('PATCH-001','Cordon patch RJ45','Réseaux','pièce'),('RACK-001','Baie réseau','Réseaux','pièce'),('UPS-001','Onduleur','Énergie et protection','pièce'),('SUR-001','Multiprise parafoudre','Énergie et protection','pièce'),
      ('CAM-001','Caméra de surveillance IP','CCTV et sécurité','pièce'),('CAM-002','Caméra de surveillance analogique','CCTV et sécurité','pièce'),('NVR-001','Enregistreur NVR','CCTV et sécurité','pièce'),('DVR-001','Enregistreur DVR','CCTV et sécurité','pièce'),('HDD-CCTV-001','Disque dur surveillance','CCTV et sécurité','pièce'),('POE-001','Switch PoE','CCTV et sécurité','pièce'),('PWR-001','Alimentation caméra','CCTV et sécurité','pièce'),
      ('CHAIR-001','Chaise de bureau','Mobilier de bureau','pièce'),('CHAIR-002','Fauteuil de direction','Mobilier de bureau','pièce'),('DESK-001','Bureau informatique','Mobilier de bureau','pièce'),('DESK-002','Bureau de direction','Mobilier de bureau','pièce'),('TABLE-001','Table de réunion','Mobilier de bureau','pièce'),('CAB-001M','Armoire de rangement','Mobilier de bureau','pièce'),('SHELF-001','Étagère de rangement','Mobilier de bureau','pièce'),('DRAW-001','Caisson à tiroirs','Mobilier de bureau','pièce'),('STAND-001','Support écran','Mobilier de bureau','pièce'),
      ('CALC-001','Calculatrice de bureau','Fournitures de bureau','pièce'),('BIND-001','Relieuse','Fournitures de bureau','pièce'),('LAM-001','Plastifieuse','Fournitures de bureau','pièce'),('CUT-001','Massicot','Fournitures de bureau','pièce'),('STAP-001','Agrafeuse','Fournitures de bureau','pièce'),('PEN-001','Stylo à bille','Papeterie','pièce'),('FILE-001','Chemise cartonnée','Papeterie','pièce'),('BINDR-001','Classeur','Papeterie','pièce'),('LABEL-001','Étiquettes adhésives','Papeterie','paquet'),('INKR-001','Ruban encreur','Consommables impression','pièce'),
      ('HDMI-001','Câble HDMI','Accessoires informatiques','pièce'),('VGA-001','Câble VGA','Accessoires informatiques','pièce'),('ADP-001','Adaptateur USB-C','Accessoires informatiques','pièce'),('HUB-001','Hub USB','Accessoires informatiques','pièce'),('SPK-001','Haut-parleurs PC','Accessoires informatiques','paire'),('HEAD-001','Casque audio','Accessoires informatiques','pièce'),('WEBCAM-001','Webcam USB','Accessoires informatiques','pièce'),('BAG-001','Sacoche ordinateur','Accessoires informatiques','pièce'),('CLEAN-001','Kit de nettoyage informatique','Consommables informatiques','kit'),('THERM-001','Pâte thermique','Consommables informatiques','tube')
    ]
    conn.executemany("INSERT OR IGNORE INTO products(sku,name,category,unit,purchase_price,sale_price,currency,created_at) VALUES(?,?,?,?,0,0,'USD',?)", [(a,b,c,d,datetime.now().isoformat(timespec='seconds')) for a,b,c,d in starter])
    for _site in SITES:
        conn.execute('INSERT OR IGNORE INTO site_stock(product_id,site,quantity,updated_at) SELECT id,?,0,? FROM products',(_site,datetime.now().isoformat(timespec='seconds')))
    conn.execute("INSERT OR IGNORE INTO invoice_profile(id,company_name,trade_name,updated_at) VALUES(1,'ZÉNITH INFORMATIQUE ET BUREAUTIQUE','ZÉNITH',?)", (datetime.now().isoformat(timespec='seconds'),))
    conn.execute('CREATE TABLE IF NOT EXISTS login_attempts(id INTEGER PRIMARY KEY, username TEXT NOT NULL, remote_key TEXT NOT NULL, attempted_at TEXT NOT NULL)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_login_attempts_lookup ON login_attempts(username,remote_key,attempted_at)')
    conn.commit(); conn.close()


def log(action, entity, entity_id=None, details=None):
    db().execute('INSERT INTO audit_log(actor_id,action,entity,entity_id,details,created_at) VALUES(?,?,?,?,?,?)',
                 (session.get('uid'), action, entity, entity_id, json.dumps(details or {}, ensure_ascii=False), datetime.now().isoformat(timespec='seconds')))
    db().commit()


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get('uid'): return redirect(url_for('login', next=request.path))
        user = db().execute('SELECT * FROM users WHERE id=? AND active=1', (session['uid'],)).fetchone()
        if not user:
            session.clear(); return redirect(url_for('login', disabled='1'))
        g.user = user
        return fn(*a, **kw)
    return wrapper


PERMISSION_LABELS = {'invoices':'Factures et proformas','sales':'Ventes','stock':'Stocks et inventaires','attendance':'Pointage et présence','messages':'Messages aux clients','reports':'Rapports et exports'}
ENDPOINT_PERMISSION = {
    'invoices':'invoices','new_invoice':'invoices','invoice_detail':'invoices','invoice_pdf':'invoices','invoice_excel':'invoices','invoice_word':'invoices','void_invoice':'invoices',
    'new_sale':'sales',
    'products':'stock','stocks':'stock','stock_receipt':'stock','product_stock':'stock','transfers':'stock','inventories':'stock','inventory_detail':'stock','inventory_export':'stock',
    'attendance':'attendance','attendance_scanner':'attendance','attendance_scan_page':'attendance','attendance_employee_qr_scan':'attendance','employee_directory_export':'attendance','attendance_reports':'attendance','attendance_export_csv':'attendance','attendance_export_word':'attendance','attendance_print':'attendance','attendance_report_visa':'attendance','attendance_rules_save':'attendance','attendance_exception_create':'attendance','attendance_exception_review':'attendance','attendance_manual':'attendance',
    'create_manual_message_batch':'messages','manual_message_batch':'messages','campaigns':'messages','send_campaign':'messages',
    'reports':'reports','export_management_report':'reports','offline_attendance_page':'attendance','purchase_export':'purchases'
}
def user_permission(user_id, key):
    row=db().execute('SELECT allowed FROM user_permissions WHERE user_id=? AND permission_key=?',(user_id,key)).fetchone()
    return None if row is None else bool(row['allowed'])

def roles(*allowed):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapper(*a, **kw):
            key=ENDPOINT_PERMISSION.get(request.endpoint)
            override=user_permission(g.user['id'],key) if key else None
            if key=='messages' and g.user['role'] not in ('TECHNICIEN','DIRECTION','RH','CHARGE_MARKETING'): abort(403)
            if override is False or (override is None and g.user['role'] not in allowed): abort(403)
            if override is True and key is None and g.user['role'] not in allowed: abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def scoped_sites():
    if g.user['role'] in ('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING'): return SITES
    return [g.user['site']] if g.user['site'] in SITES else []


def normalize_phone(value):
    raw=(value or '').strip(); digits=re.sub(r'\D','',raw)
    if raw.startswith('+'): normalized=digits
    elif digits.startswith('00'): normalized=digits[2:]
    elif digits.startswith('243'): normalized=digits
    elif digits.startswith('0') and len(digits)>=9: normalized='243'+digits[1:]
    else: normalized=digits
    if not 8 <= len(normalized) <= 15: raise ValueError('Numéro de téléphone invalide. Utilisez le format international ou le format local RDC.')
    return normalized


def upsert_customer(conn,name,phone,address,email,marketing_opt_in,site):
    display=(phone or '').strip(); normalized=normalize_phone(display); now=datetime.now().isoformat(timespec='seconds')
    existing=conn.execute('SELECT id FROM customers WHERE phone=?',(normalized,)).fetchone()
    consent=1 if str(marketing_opt_in).lower() in ('1','true','on','yes') else 0
    if existing:
        conn.execute('UPDATE customers SET full_name=?,phone_display=?,address=?,email=?,marketing_opt_in=CASE WHEN ?=1 THEN 1 ELSE marketing_opt_in END,last_seen_at=?,last_site=? WHERE id=?',(name.strip(),display,(address or '').strip(),(email or '').strip(),consent,now,site,existing['id']))
        conn.execute('INSERT OR IGNORE INTO customer_sites(customer_id,site,first_seen_at,last_seen_at) VALUES(?,?,?,?)',(existing['id'],site,now,now))
        conn.execute('UPDATE customer_sites SET last_seen_at=? WHERE customer_id=? AND site=?',(now,existing['id'],site))
        return existing['id']
    cur=conn.execute('INSERT INTO customers(full_name,phone,phone_display,address,email,marketing_opt_in,first_seen_at,last_seen_at,last_site) VALUES(?,?,?,?,?,?,?,?,?)',(name.strip(),normalized,display,(address or '').strip(),(email or '').strip(),consent,now,now,site))
    conn.execute('INSERT OR IGNORE INTO customer_sites(customer_id,site,first_seen_at,last_seen_at) VALUES(?,?,?,?)',(cur.lastrowid,site,now,now))
    return cur.lastrowid


def site_code(site):
    known={'MOBUTU I':'MB1','MOBUTU II':'MB2','MOBUTU III':'MB3','LOMAMI':'LOM'}
    return known.get(site, re.sub(r'[^A-Z0-9]','',site.upper())[:5] or 'SITE')

def invoice_number(site):
    prefix = site_code(site)
    day = date.today().strftime('%Y%m%d')
    count = db().execute("SELECT COUNT(*) n FROM invoices WHERE invoice_no LIKE ?", (f'{prefix}-{day}-%',)).fetchone()['n'] + 1
    return f'{prefix}-{day}-{count:04d}'

def purchase_number(site):
    prefix = site_code(site)
    day = date.today().strftime('%Y%m%d')
    count = db().execute("SELECT COUNT(*) n FROM purchases WHERE purchase_no LIKE ?", (f'{prefix}-ACH-{day}-%',)).fetchone()['n'] + 1
    return f'{prefix}-ACH-{day}-{count:04d}'


def can_manage_stock():
    return g.user['role'] in ('TECHNICIEN','DIRECTION','GERANT','MAGASINIER')


def get_stock(product_id, site):
    row = db().execute('SELECT quantity FROM site_stock WHERE product_id=? AND site=?', (product_id, site)).fetchone()
    return float(row['quantity']) if row else 0.0


@app.route('/manifest.webmanifest')
def pwa_manifest():
    manifest={'name':'ZÉNITH GESTION','short_name':'ZÉNITH','start_url':'/','scope':'/','display':'standalone','background_color':'#f4f6f8','theme_color':'#17365d','description':'Gestion multi-points de vente ZÉNITH','icons':[{'src':'/static/pwa-icon-192.png','sizes':'192x192','type':'image/png','purpose':'any'},{'src':'/static/pwa-icon-512.png','sizes':'512x512','type':'image/png','purpose':'any'}]}
    return app.response_class(json.dumps(manifest,ensure_ascii=False),mimetype='application/manifest+json')

@app.route('/service-worker.js')
def pwa_service_worker():
    response=send_file(os.path.join(BASE,'static','service-worker.js'),mimetype='application/javascript')
    response.headers['Service-Worker-Allowed']='/'; response.headers['Cache-Control']='no-cache'
    return response

@app.route('/')
@login_required
def home():
    sites = scoped_sites()
    marks = ','.join('?' for _ in sites) or "'__none__'"
    stats = db().execute(f'SELECT COUNT(*) n, COALESCE(SUM(total),0) total, COALESCE(SUM(paid),0) paid FROM invoices WHERE status="VALIDATED" AND site IN ({marks})', sites).fetchone()
    latest = db().execute(f'SELECT * FROM invoices WHERE site IN ({marks}) ORDER BY id DESC LIMIT 8', sites).fetchall()
    return render_template('home.html', stats=stats, latest=latest, sites=scoped_sites())

@app.route('/setup', methods=['GET','POST'])
def setup():
    if db().execute('SELECT COUNT(*) n FROM users').fetchone()['n']:
        return 'Configuration initiale déjà effectuée. Connectez-vous.', 403
    if request.method == 'POST':
        username=request.form['username'].strip(); password=request.form['password']; fullname=request.form['full_name'].strip()
        if len(password) < 12: flash('Le mot de passe doit contenir au moins 12 caractères.'); return redirect(url_for('setup'))
        db().execute('INSERT INTO users(username,password_hash,full_name,role,created_at) VALUES(?,?,?,?,?)', (username,generate_password_hash(password),fullname,'TECHNICIEN',datetime.now().isoformat(timespec='seconds')))
        db().commit(); flash('Compte technicien créé. Connectez-vous.'); return redirect(url_for('login'))
    return render_template('setup.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.args.get('disabled')=='1': flash('😅 Ton compte a pris un petit congé administratif ! Contacte le technicien pour reprendre le service.')
    if request.method=='POST':
        username=request.form.get('username','').strip()
        remote_key=(request.remote_addr or 'unknown')[:64]
        cutoff=(datetime.now()-timedelta(minutes=15)).isoformat(timespec='seconds')
        attempts=db().execute('SELECT COUNT(*) n FROM login_attempts WHERE username=? AND remote_key=? AND attempted_at>=?',(username,remote_key,cutoff)).fetchone()['n']
        if attempts >= 8:
            flash('Trop de tentatives. Réessayez dans 15 minutes.')
            setup_available = db().execute('SELECT COUNT(*) n FROM users').fetchone()['n'] == 0
            return render_template('login.html', setup_available=setup_available), 429
        u=db().execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
        if u and not u['active'] and check_password_hash(u['password_hash'],request.form.get('password','')):
            flash('🚧 Oups ! Ton compte est en pause-café administrative. Demande gentiment au technicien de le réactiver ☕🙂')
            setup_available = False
            return render_template('login.html', setup_available=setup_available), 403
        if u and u['active'] and check_password_hash(u['password_hash'],request.form.get('password','')):
            db().execute('DELETE FROM login_attempts WHERE username=? AND remote_key=?',(username,remote_key)); db().commit()
            session.clear(); session.permanent=(request.form.get('remember')=='1'); session['uid']=u['id']
            next_url=request.form.get('next') or request.args.get('next','')
            parsed=urlparse(next_url) if next_url else None
            if parsed and not parsed.netloc and next_url.startswith('/') and not next_url.startswith('//'):
                return redirect(next_url)
            return redirect(url_for('home'))
        db().execute('INSERT INTO login_attempts(username,remote_key,attempted_at) VALUES(?,?,?)',(username,remote_key,datetime.now().isoformat(timespec='seconds')))
        db().execute('DELETE FROM login_attempts WHERE attempted_at<?',((datetime.now()-timedelta(days=2)).isoformat(timespec='seconds'),)); db().commit()
        flash('Identifiants incorrects ou compte désactivé.')
    setup_available = db().execute('SELECT COUNT(*) n FROM users').fetchone()['n'] == 0
    return render_template('login.html', setup_available=setup_available)

@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('login'))

@app.route('/factures')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER')
def invoices():
    sites=scoped_sites(); params=list(sites); where='site IN ('+','.join('?' for _ in sites)+')'
    q=request.args.get('q','').strip(); start=request.args.get('start',''); end=request.args.get('end',''); site=request.args.get('site','')
    if q: where += ' AND (invoice_no LIKE ? OR customer_name LIKE ? OR customer_phone LIKE ?)'; params += [f'%{q}%']*3
    if start: where += ' AND date(created_at)>=date(?)'; params.append(start)
    if end: where += ' AND date(created_at)<=date(?)'; params.append(end)
    if site in sites: where += ' AND site=?'; params.append(site)
    rows=db().execute(f'SELECT * FROM invoices WHERE {where} ORDER BY id DESC LIMIT 500',params).fetchall()
    return render_template('invoices.html', rows=rows, sites=sites, q=q, start=start, end=end, selected_site=site)

@app.route('/factures/nouvelle', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER')
def new_invoice():
    if request.method=='POST':
        site=request.form.get('site')
        if site not in scoped_sites(): abort(403)
        customer=request.form.get('customer_name','').strip()
        phone=request.form.get('customer_phone','').strip()
        if not customer or not phone: flash('Le nom et le numéro du client sont obligatoires pour alimenter le répertoire clients.'); return redirect(url_for('new_invoice'))
        try:
            descriptions=request.form.getlist('description[]'); quantities=request.form.getlist('quantity[]'); prices=request.form.getlist('unit_price[]'); units=request.form.getlist('unit[]')
            items=[]
            for d,q,p,u in zip(descriptions,quantities,prices,units or ['pièce']*len(descriptions)):
                if d.strip() and float(q)>0 and float(p)>=0: items.append((d.strip(),float(q),float(p),float(q)*float(p),u.strip() or 'pièce'))
            if not items: raise ValueError()
            subtotal=sum(x[3] for x in items); rate=float(request.form.get('tax_rate') or 0); included=request.form.get('tax_included')=='1'
            tax=(subtotal*rate/(100+rate)) if included and rate else (subtotal*rate/100 if rate else 0)
            total=subtotal if included else subtotal+tax
            document_type=request.form.get('invoice_type','FACTURE')
            if document_type not in ('FACTURE','PROFORMA'): raise ValueError('Type de document invalide.')
            paid=float(request.form.get('paid') or 0)
            if document_type=='PROFORMA': paid=0
            if paid<0 or paid>total: raise ValueError()
            inv_no=invoice_number(site)
            customer_id=upsert_customer(db(),customer,phone,request.form.get('customer_address',''),request.form.get('customer_email',''),request.form.get('marketing_opt_in'),site)
            approved_profile=db().execute('SELECT * FROM invoice_profile WHERE id=1').fetchone()
            profile_snapshot=json.dumps(dict(approved_profile) if approved_profile else {},ensure_ascii=False)
            design_snapshot=(approved_profile['design_json'] or '{}') if approved_profile else '{}'
            cur=db().execute('INSERT INTO invoices(invoice_no,site,customer_name,customer_phone,customer_address,currency,subtotal,tax_rate,tax_included,tax_amount,total,paid,notes,created_by,created_at,customer_id,invoice_type,status,design_snapshot,profile_snapshot) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (inv_no,site,customer,phone,request.form.get('customer_address',''),request.form.get('currency','USD'),subtotal,rate,int(included),tax,total,paid,request.form.get('notes',''),g.user['id'],datetime.now().isoformat(timespec='seconds'),customer_id,document_type,'PROFORMA' if document_type=='PROFORMA' else 'VALIDATED',design_snapshot,profile_snapshot))
            iid=cur.lastrowid
            db().executemany('INSERT INTO invoice_items(invoice_id,description,quantity,unit_price,line_total,unit) VALUES(?,?,?,?,?,?)',[(iid,*x) for x in items])
            if paid > 0 and document_type=='FACTURE':
                db().execute('INSERT INTO cash_transactions(site,invoice_id,transaction_type,amount,currency,description,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(site,iid,'SALE_PAYMENT',paid,request.form.get('currency','USD'),f'Encaissement {inv_no}',g.user['id'],datetime.now().isoformat(timespec='seconds')))
            db().commit(); log('CREATE_DOCUMENT','invoice',iid,{'invoice_no':inv_no,'site':site,'total':total,'invoice_type':document_type})
            flash('Proforma enregistrée sans mouvement de caisse.' if document_type=='PROFORMA' else 'Facture enregistrée définitivement dans le registre.'); return redirect(url_for('invoice_detail', invoice_id=iid))
        except (ValueError,TypeError,sqlite3.IntegrityError) as exc:
            db().rollback(); flash(f'Facture non enregistrée : {exc}'); return redirect(url_for('new_invoice'))
    profile=db().execute('SELECT default_tax_rate FROM invoice_profile WHERE id=1').fetchone()
    return render_template('new_invoice.html', sites=scoped_sites(), default_tax_rate=profile['default_tax_rate'] if profile else 0)

@app.route('/factures/<int:invoice_id>')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER')
def invoice_detail(invoice_id):
    inv=db().execute('SELECT i.*,u.full_name creator FROM invoices i JOIN users u ON u.id=i.created_by WHERE i.id=?',(invoice_id,)).fetchone()
    if not inv or inv['site'] not in scoped_sites(): abort(404)
    items=db().execute('SELECT * FROM invoice_items WHERE invoice_id=?',(invoice_id,)).fetchall()
    return render_template('invoice_detail.html', inv=inv, items=items)

@app.route('/factures/<int:invoice_id>/annuler', methods=['POST'])
@roles('TECHNICIEN','DIRECTION')
def void_invoice(invoice_id):
    inv=db().execute('SELECT * FROM invoices WHERE id=?',(invoice_id,)).fetchone()
    if not inv: abort(404)
    if inv['status'] != 'VALIDATED':
        flash('Cette facture est déjà annulée ou ne peut plus être modifiée.')
        return redirect(url_for('invoice_detail',invoice_id=invoice_id))
    reason=request.form.get('reason','').strip()
    if not reason: flash('Un motif est obligatoire.'); return redirect(url_for('invoice_detail',invoice_id=invoice_id))
    now=datetime.now().isoformat(timespec='seconds')
    # Restore quantities for invoices that originated from tracked stock sales.
    movements=db().execute("SELECT sm.product_id, -sm.quantity quantity FROM stock_movements sm WHERE sm.reference=? AND sm.movement_type='SALE'",(inv['invoice_no'],)).fetchall()
    for movement in movements:
        db().execute('UPDATE site_stock SET quantity=quantity+?,updated_at=? WHERE product_id=? AND site=?',(movement['quantity'],now,movement['product_id'],inv['site']))
        db().execute('INSERT INTO stock_movements(product_id,site,movement_type,quantity,reference,note,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(movement['product_id'],inv['site'],'SALE_REVERSAL',movement['quantity'],inv['invoice_no'],'Annulation facture',g.user['id'],now))
    if inv['paid'] > 0:
        db().execute('INSERT OR IGNORE INTO refund_requests(invoice_id,amount,currency,reason,requested_by,requested_at) VALUES(?,?,?,?,?,?)',(invoice_id,inv['paid'],inv['currency'],reason,g.user['id'],now))
    db().execute('UPDATE invoices SET status="VOID",voided_at=?,voided_by=?,void_reason=? WHERE id=? AND status="VALIDATED"',(now,g.user['id'],reason,invoice_id)); db().commit()
    log('VOID_INVOICE','invoice',invoice_id,{'reason':reason}); flash('Facture annulée avec trace conservée.'); return redirect(url_for('invoice_detail',invoice_id=invoice_id))

@app.route('/factures/<int:invoice_id>/pdf')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER')
def invoice_pdf(invoice_id):
    inv=db().execute('SELECT * FROM invoices WHERE id=?',(invoice_id,)).fetchone()
    if not inv or inv['site'] not in scoped_sites(): abort(404)
    items=db().execute('SELECT * FROM invoice_items WHERE invoice_id=?',(invoice_id,)).fetchall()
    profile=None
    try:
        profile=json.loads(inv['profile_snapshot']) if inv['profile_snapshot'] else None
    except Exception: profile=None
    if not profile: profile=db().execute('SELECT * FROM invoice_profile WHERE id=1').fetchone()
    try:
        from reportlab.lib.pagesizes import A5
        from reportlab.pdfgen import canvas
        from reportlab.lib.utils import ImageReader
        from reportlab.lib.colors import HexColor
    except ImportError: return 'Installez reportlab avec: pip install -r requirements.txt', 500
    def read_invoice_image(path):
        try:
            from PIL import Image
            image=Image.open(path).convert('RGBA'); buffer=BytesIO(); image.save(buffer,format='PNG'); buffer.seek(0)
            return ImageReader(buffer)
        except Exception:
            return ImageReader(path)
    try: design=json.loads(inv['design_snapshot'] or profile['design_json'] or '{}') if profile else {}
    except Exception: design={}
    def number(key, default, low, high):
        try: return max(low,min(high,int(design.get(key,default))))
        except (TypeError,ValueError): return default
    def color(key,default):
        value=design.get(key,default)
        if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value): value=default
        return HexColor(value)
    font=design.get('font_family','Helvetica')
    if font not in ('Helvetica','Times-Roman','Courier'): font='Helvetica'
    font_size=number('font_size',8,6,16)
    title_size=number('title_font_size',22,14,36)
    company_size=number('company_font_size',10,7,24)
    logo_width=number('logo_width',90,30,240)
    logo_height=number('logo_height',48,20,140)
    table_size=number('table_font_size',7,6,16)
    header_size=number('table_header_font_size',7,6,18)
    unit_header_size=number('unit_header_font_size',7,6,18)
    footer_height=number('footer_image_height',28,8,100)
    company_align=design.get('company_alignment','left') if design.get('company_alignment') in ('left','center','right') else 'left'
    title_align=design.get('title_alignment','right') if design.get('title_alignment') in ('left','center','right') else 'right'
    buff=BytesIO(); c=canvas.Canvas(buff,pagesize=A5); w,h=A5
    margin=24; top=h-22; header_h=70; bottom_reserved=footer_height+42
    page_bg=color('page_bg','#ffffff'); body=color('body_color','#222222')
    branding=db().execute('SELECT watermark_filename,watermark_opacity,watermark_size FROM app_branding WHERE id=1').fetchone()
    def draw_page_base():
        c.saveState(); c.setFillColor(page_bg); c.rect(0,0,w,h,fill=1,stroke=0)
        if branding and branding['watermark_filename']:
            watermark_path=os.path.join(UPLOAD_DIR,branding['watermark_filename'])
            if os.path.isfile(watermark_path):
                try:
                    size=max(90,min(600,int(branding['watermark_size'] or 360)))*0.75
                    opacity=max(0.02,min(0.20,float(branding['watermark_opacity'] or 0.07)))
                    c.saveState()
                    if hasattr(c,'setFillAlpha'): c.setFillAlpha(opacity)
                    c.drawImage(read_invoice_image(watermark_path),(w-size)/2,(h-size)/2,width=size,height=size,preserveAspectRatio=True,anchor='c',mask='auto')
                    c.restoreState()
                except Exception: pass
        c.restoreState()
    def draw_footer():
        footer=profile['footer_text'] if profile else ''
        if footer:
            c.setFillColor(body); c.setFont(font,7); c.drawCentredString(w/2,footer_height+9,str(footer)[:150])
        footer_img=profile['footer_image_filename'] if profile else ''
        if footer_img:
            path_img=os.path.join(UPLOAD_DIR,footer_img)
            if os.path.isfile(path_img):
                try: c.drawImage(read_invoice_image(path_img),0,0,width=w,height=footer_height,preserveAspectRatio=False,mask='auto')
                except Exception: pass
        else:
            c.setFillColor(color('title_bg','#c62828')); c.rect(0,0,w,4,fill=1,stroke=0)
    def start_new_page():
        draw_footer(); c.showPage(); draw_page_base()
        return h-28
    draw_page_base()
    # Header: logo size, company title size and invoice title are all editable.
    c.setFillColor(color('title_bg','#c62828')); c.rect(w*0.55,top-header_h,w*0.45,header_h,fill=1,stroke=0)
    logo=profile['logo_filename'] if profile else ''
    if logo:
        path=os.path.join(UPLOAD_DIR,logo)
        if os.path.isfile(path):
            try: c.drawImage(read_invoice_image(path),margin,top-logo_height-3,width=logo_width,height=logo_height,preserveAspectRatio=True,anchor='c',mask='auto')
            except Exception: pass
    from reportlab.lib.utils import simpleSplit
    c.setFillColor(body); c.setFont('Helvetica-Bold',company_size)
    company=(profile['company_name'] if profile else 'ZÉNITH INFORMATIQUE ET BUREAUTIQUE') or 'ZÉNITH INFORMATIQUE ET BUREAUTIQUE'
    company_x=margin+logo_width+8 if logo else margin
    company_width=max(90,w*0.52-company_x)
    company_lines=simpleSplit(str(company),'Helvetica-Bold',company_size,company_width) or [str(company)]
    for n,line in enumerate(company_lines[:3]):
        yy_company=top-75-n*(company_size+2)
        if company_align=='center': c.drawCentredString(w*0.30,yy_company,line)
        elif company_align=='right': c.drawRightString(w*0.52,yy_company,line)
        else: c.drawString(company_x,yy_company,line)
    c.setFont(font,6.5)
    details=[]
    if profile:
        details=[profile['address'], ' · '.join(x for x in [profile['phone'],profile['email']] if x), ' · '.join(x for x in [f"RCCM : {profile['rccm']}" if profile['rccm'] else '',f"ID.NAT : {profile['id_nat']}" if profile['id_nat'] else '',f"NIF : {profile['nif']}" if profile['nif'] else '',f"N° impôt : {profile['tax_number']}" if profile['tax_number'] else ''] if x)]
    yy=top-84-len(company_lines[:3])*(company_size+2)
    for line in details:
        if line:
            for wrapped in simpleSplit(str(line),font,6.5,w*0.52-margin)[:2]:
                c.drawString(margin,yy,wrapped); yy-=8
    label=(profile['proforma_label'] if profile else 'FACTURE PROFORMA') if inv['invoice_type']=='PROFORMA' else (profile['invoice_label'] if profile else 'FACTURE')
    c.setFillColor(color('title_color','#ffffff')); c.setFont('Helvetica-Bold',title_size)
    if title_align=='center': c.drawCentredString(w*0.775,top-29,str(label)[:30])
    elif title_align=='left': c.drawString(w*0.57,top-29,str(label)[:30])
    else: c.drawRightString(w-margin,top-29,str(label)[:30])
    c.setFont(font,7.5)
    if title_align=='center': c.drawCentredString(w*0.775,top-47,f"N° {inv['invoice_no']}"); c.drawCentredString(w*0.775,top-60,f"Date : {inv['created_at'][:10]}")
    elif title_align=='left': c.drawString(w*0.57,top-47,f"N° {inv['invoice_no']}"); c.drawString(w*0.57,top-60,f"Date : {inv['created_at'][:10]}")
    else: c.drawRightString(w-margin,top-47,f"N° {inv['invoice_no']}"); c.drawRightString(w-margin,top-60,f"Date : {inv['created_at'][:10]}")
    # Customer block: long names, addresses and notes wrap instead of overlapping.
    y=min(top-125,yy-5); c.setFillColor(body); c.setFont('Helvetica-Bold',8); c.drawString(margin,y,'CLIENT')
    c.setFont(font,7.5); y-=12
    customer_lines=[inv['customer_name'] or '']
    if inv['customer_phone']: customer_lines.append('Tél. : '+inv['customer_phone'])
    if inv['customer_address']: customer_lines.append('Adresse : '+inv['customer_address'])
    for customer_line in customer_lines:
        for wrapped in simpleSplit(str(customer_line),font,7.5,w-2*margin):
            if y<bottom_reserved+70: y=start_new_page()
            c.drawString(margin,y,wrapped); y-=9
    if profile and profile['additional_info']:
        c.setFont(font,6.5); y-=2
        for wrapped in simpleSplit(str(profile['additional_info']),font,6.5,w-2*margin):
            if y<bottom_reserved+70: y=start_new_page()
            c.drawString(margin,y,wrapped); y-=8
    if inv['notes']:
        c.setFont(font,6.5)
        for wrapped in simpleSplit('Information : '+str(inv['notes']),font,6.5,w-2*margin):
            if y<bottom_reserved+70: y=start_new_page()
            c.drawString(margin,y,wrapped); y-=8
    y-=5; table_x=margin; table_w=w-2*margin; row_h=17
    # A5 columns include the actual unit of measure.
    available=table_w-20
    widths=[20,available*0.38,available*0.14,available*0.12,available*0.12,available*0.24]
    col=[table_x]
    for width in widths: col.append(col[-1]+width)
    def draw_table_header(ypos):
        c.setFillColor(color('table_header_bg','#17365d')); c.rect(table_x,ypos-row_h+4,table_w,row_h,fill=1,stroke=0)
        c.setFillColor(color('table_header_color','#ffffff')); c.setFont('Helvetica-Bold',header_size)
        c.drawString(col[0]+3,ypos-8,'N°'); c.drawString(col[1]+3,ypos-8,'DÉSIGNATION')
        c.setFont('Helvetica-Bold',unit_header_size); c.drawCentredString((col[2]+col[3])/2,ypos-8,'UNITÉ')
        c.setFont('Helvetica-Bold',header_size); c.drawRightString(col[4]-3,ypos-8,'P.U'); c.drawRightString(col[5]-3,ypos-8,'QTÉ'); c.drawRightString(col[6]-3,ypos-8,'P.T')
        c.setFillColor(body)
    from reportlab.lib.utils import simpleSplit
    draw_table_header(y); y-=row_h; c.setFont(font,table_size)
    for index,it in enumerate(items,1):
        description=str(it['description'] or '')
        desc_lines=simpleSplit(description,font,table_size,max(35,widths[1]-8)) or ['']
        unit_lines=simpleSplit(str(it['unit'] or 'pièce'),font,table_size,max(25,widths[2]-6)) or ['']
        line_count=max(len(desc_lines),len(unit_lines),1)
        dynamic_h=max(row_h,line_count*(table_size+2)+8)
        if y-dynamic_h<bottom_reserved+38:
            y=start_new_page(); draw_table_header(y); y-=row_h
        if index%2==0:
            c.setFillColor(color('table_alt_bg','#f4f4f4')); c.rect(table_x,y-dynamic_h+4,table_w,dynamic_h,fill=1,stroke=0)
        c.setStrokeColor(color('table_border','#dddddd')); c.line(table_x,y-dynamic_h+4,table_x+table_w,y-dynamic_h+4)
        c.setFillColor(body); c.setFont(font,table_size)
        base_y=y-5
        c.drawString(col[0]+3,base_y,str(index))
        for line_no,line in enumerate(desc_lines): c.drawString(col[1]+3,base_y-line_no*(table_size+2),line)
        for line_no,line in enumerate(unit_lines): c.drawCentredString((col[2]+col[3])/2,base_y-line_no*(table_size+2),line)
        c.drawRightString(col[4]-3,base_y,f"{it['unit_price']:.2f}"); c.drawRightString(col[5]-3,base_y,f"{it['quantity']:g}"); c.drawRightString(col[6]-3,base_y,f"{it['line_total']:.2f}")
        y-=dynamic_h
    y-=9
    tax_rate=float(inv['tax_rate'] or 0); c.setFont(font,7); c.setFillColor(body); c.drawString(margin,y,f'Taux TVA appliqué : {tax_rate:g}%'); y-=13
    for label_text,val,bold in [('THT',inv['subtotal'],False),(f'TVA ({tax_rate:g}%)',inv['tax_amount'],False),('TTC',inv['total'],True)]:
        if y<bottom_reserved+28: y=start_new_page()
        if bold:
            c.setFillColor(color('total_bg','#eeeeee')); c.rect(w-175,y-5,151,17,fill=1,stroke=0); c.setFillColor(body)
        c.setFont('Helvetica-Bold' if bold else font,8 if bold else 7); c.drawRightString(w-112,y,label_text); c.drawRightString(w-margin,y,f"{val:.2f} {inv['currency']}"); y-=17
    if y>=bottom_reserved+10:
        c.setFont(font,6.5); c.drawRightString(w-margin,y,f"Payé : {inv['paid']:.2f} {inv['currency']}  |  Reste : {inv['total']-inv['paid']:.2f} {inv['currency']}")
    draw_footer()
    if inv['status']=='VOID': c.setFillColor(HexColor('#c62828')); c.setFont('Helvetica-Bold',20); c.drawCentredString(w/2,h/2,'FACTURE ANNULÉE')
    c.save(); buff.seek(0)
    return send_file(buff,as_attachment=True,download_name=f"{inv['invoice_no']}.pdf",mimetype='application/pdf')

@app.route('/parametres/facture/apercu', methods=['POST'])
@roles('TECHNICIEN')
def invoice_preview():
    profile_row=db().execute('SELECT * FROM invoice_profile WHERE id=1').fetchone()
    if not profile_row: abort(503)
    profile=dict(profile_row); temp_files=[]
    fields=['company_name','trade_name','address','phone','email','rccm','id_nat','nif','tax_number','website','invoice_prefix','footer_text','invoice_label','proforma_label','additional_info']
    for key in fields:
        if key in request.form: profile[key]=request.form.get(key,'').strip()
    design_keys=['font_family','font_size','title_font_size','company_font_size','logo_width','logo_height','table_font_size','table_header_font_size','unit_header_font_size','footer_image_height','company_alignment','title_alignment','page_bg','body_color','title_bg','title_color','table_header_bg','table_header_color','table_border','table_alt_bg','total_bg']
    design={key:request.form.get(key,'') for key in design_keys}
    if design.get('font_family') not in ('Helvetica','Times-Roman','Courier'): design['font_family']='Helvetica'
    for key,default,low,high in [('font_size',9,7,16),('title_font_size',23,14,36),('company_font_size',10,7,24),('logo_width',105,30,240),('logo_height',60,20,140),('table_font_size',8,6,16),('table_header_font_size',8,6,18),('unit_header_font_size',8,6,18),('footer_image_height',28,8,100)]:
        try: design[key]=max(low,min(high,int(design.get(key) or default)))
        except (TypeError,ValueError): design[key]=default
    for key in ('company_alignment','title_alignment'):
        if design.get(key) not in ('left','center','right'): design[key]='left' if key=='company_alignment' else 'right'
    for key in ('page_bg','body_color','title_bg','title_color','table_header_bg','table_header_color','table_border','table_alt_bg','total_bg'):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',str(design.get(key,''))): design[key]='#ffffff' if key=='page_bg' else '#222222'
    def save_preview_upload(field,target):
        upload=request.files.get(field)
        if not upload or not upload.filename: return None
        ext=os.path.splitext(upload.filename.lower())[1]; signature=upload.stream.read(16); upload.stream.seek(0)
        valid=(ext=='.png' and signature.startswith(b'\x89PNG\r\n\x1a\n')) or (ext in ('.jpg','.jpeg') and signature.startswith(b'\xff\xd8\xff')) or (ext=='.webp' and signature.startswith(b'RIFF') and signature[8:12]==b'WEBP')
        if ext not in ALLOWED_LOGO_EXTENSIONS or not valid: raise ValueError('Image de prévisualisation invalide.')
        name=f'preview_{target}_{secrets.token_hex(10)}{ext}'; path=os.path.join(UPLOAD_DIR,name); upload.save(path); temp_files.append(path); return name
    try:
        new_logo=save_preview_upload('logo','logo')
        new_footer=save_preview_upload('footer_image','footer')
        new_watermark=save_preview_upload('watermark','watermark')
        if new_logo: profile['logo_filename']=new_logo
        if new_footer: profile['footer_image_filename']=new_footer
        branding=db().execute('SELECT * FROM app_branding WHERE id=1').fetchone()
        opacity=max(0.02,min(0.20,float(request.form.get('watermark_opacity') or (branding['watermark_opacity'] if branding else 0.07))))
        size=max(120,min(600,int(request.form.get('watermark_size') or (branding['watermark_size'] if branding else 360))))
        watermark=new_watermark or (branding['watermark_filename'] if branding else '')
        if request.form.get('remove_watermark')=='1': watermark=''
        db().execute('UPDATE app_branding SET watermark_filename=?,watermark_opacity=?,watermark_size=? WHERE id=1',(watermark,opacity,size))
        profile['design_json']=json.dumps(design)
        document_type=request.form.get('preview_type','FACTURE')
        if document_type not in ('FACTURE','PROFORMA'): document_type='FACTURE'
        now=datetime.now().isoformat(timespec='seconds'); site=(scoped_sites() or ['MOBUTU II'])[0]
        invoice_no='APERÇU-'+secrets.token_hex(4).upper()
        sql=("INSERT INTO invoices(invoice_no,site,customer_name,customer_phone,customer_address,currency,subtotal,tax_rate,tax_included,tax_amount,total,paid,status,notes,created_by,created_at,invoice_type,design_snapshot,profile_snapshot) "
             "VALUES(?,?,?,?,?,'USD',250,0,0,0,250,0,'VALIDATED','Document fictif de prévisualisation',?,?,?,?,?)")
        cur=db().execute(sql,(invoice_no,site,'Client exemple — Société de démonstration','+243 000 000 000','Adresse complète du client, quartier et commune',g.user['id'],now,document_type,json.dumps(design),json.dumps(profile,ensure_ascii=False)))
        iid=cur.lastrowid
        sample_items=[('Ordinateur portable professionnel — processeur et mémoire haute capacité, garantie constructeur incluse',1,200,'pièce',200),('Installation, configuration réseau et transfert des données du client',1,35,'service',35),('Câble réseau Catégorie 6 — fourniture et pose sur site',3,5,'mètre',15)]
        db().executemany('INSERT INTO invoice_items(invoice_id,description,quantity,unit_price,unit,line_total) VALUES(?,?,?,?,?,?)',[(iid,*item) for item in sample_items])
        response=invoice_pdf(iid)
        response.headers['Content-Disposition']='inline; filename=ZENITH_APERCU_FACTURE.pdf'
        response.headers['Cache-Control']='no-store'
        return response
    except (ValueError,TypeError) as exc:
        return str(exc),400
    finally:
        db().rollback()
        for path in temp_files:
            try: os.remove(path)
            except OSError: pass

@app.route('/factures/<int:invoice_id>/excel')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER')
def invoice_excel(invoice_id):
    inv=db().execute('SELECT * FROM invoices WHERE id=?',(invoice_id,)).fetchone()
    if not inv or inv['site'] not in scoped_sites(): abort(404)
    items=db().execute('SELECT * FROM invoice_items WHERE invoice_id=? ORDER BY id',(invoice_id,)).fetchall()
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment,Border,Side
    from openpyxl.utils import get_column_letter
    wb=Workbook(); ws=wb.active; ws.title='Facture'
    ws.append(['ZÉNITH INFORMATIQUE ET BUREAUTIQUE']); ws.append([inv['invoice_type']+' — '+inv['invoice_no']]); ws.append(['Date',inv['created_at'][:10],'Point de vente',inv['site']]); ws.append(['Client',inv['customer_name'],'Téléphone',inv['customer_phone'] or ''])
    ws.append([]); ws.append(['N°','Désignation','Unité','Quantité','Prix unitaire','Total'])
    for i,it in enumerate(items,1): ws.append([i,it['description'],it['unit'],it['quantity'],it['unit_price'],it['line_total']])
    ws.append([]); ws.append(['Sous-total',inv['subtotal']]); ws.append(['TVA',inv['tax_amount']]); ws.append(['Total',inv['total'],inv['currency']]); ws.append(['Payé',inv['paid']]); ws.append(['Reste',inv['total']-inv['paid']])
    ws.merge_cells('A1:F1'); ws.merge_cells('A2:F2')
    for row in (1,2):
        ws.cell(row,1).font=Font(bold=True,size=15 if row==1 else 12,color='FFFFFF'); ws.cell(row,1).fill=PatternFill('solid',fgColor='17365D'); ws.cell(row,1).alignment=Alignment(horizontal='center')
    for cell in ws[6]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='17365D'); cell.alignment=Alignment(horizontal='center',wrap_text=True)
    for row in ws.iter_rows(min_row=7,max_row=6+len(items)):
        for cell in row: cell.alignment=Alignment(vertical='top',wrap_text=True)
    for r in range(7,7+len(items)):
        for cidx in (5,6): ws.cell(r,cidx).number_format='#,##0.00'
    for col,width in {'A':8,'B':48,'C':15,'D':14,'E':18,'F':18}.items(): ws.column_dimensions[col].width=width
    ws.freeze_panes='A7'; ws.sheet_view.showGridLines=False
    buff=BytesIO(); wb.save(buff); buff.seek(0)
    return send_file(buff,as_attachment=True,download_name=f"{inv['invoice_no']}.xlsx",mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/factures/<int:invoice_id>/word')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER')
def invoice_word(invoice_id):
    inv=db().execute('SELECT * FROM invoices WHERE id=?',(invoice_id,)).fetchone()
    if not inv or inv['site'] not in scoped_sites(): abort(404)
    items=db().execute('SELECT * FROM invoice_items WHERE invoice_id=? ORDER BY id',(invoice_id,)).fetchall()
    from docx import Document
    from docx.shared import Cm,Pt,RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
    profile=None
    try: profile=json.loads(inv['profile_snapshot']) if inv['profile_snapshot'] else None
    except Exception: profile=None
    if not profile: profile=dict(db().execute('SELECT * FROM invoice_profile WHERE id=1').fetchone())
    doc=Document(); section=doc.sections[0]; section.page_width=Cm(14.8); section.page_height=Cm(21); section.left_margin=Cm(1.1); section.right_margin=Cm(1.1); section.top_margin=Cm(1.2); section.bottom_margin=Cm(1.2)
    logo_path=os.path.join(UPLOAD_DIR,profile.get('logo_filename','')) if profile.get('logo_filename') else ''
    if logo_path and os.path.isfile(logo_path):
        try:
            from PIL import Image
            logo_buffer=BytesIO(); Image.open(logo_path).convert('RGBA').save(logo_buffer,format='PNG'); logo_buffer.seek(0)
            p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.add_run().add_picture(logo_buffer,width=Cm(2.8))
        except Exception:
            pass
    title=doc.add_paragraph(); title.alignment=WD_ALIGN_PARAGRAPH.CENTER; run=title.add_run(profile.get('company_name') or 'ZÉNITH INFORMATIQUE ET BUREAUTIQUE'); run.bold=True; run.font.size=Pt(13); run.font.color.rgb=RGBColor(23,54,93)
    contact=' · '.join(x for x in [profile.get('address',''),profile.get('phone',''),profile.get('email','')] if x)
    if contact:
        p=doc.add_paragraph(contact); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; r=p.add_run(inv['invoice_type']+' — '+inv['invoice_no']); r.bold=True; r.font.size=Pt(12)
    doc.add_paragraph(f"Date : {inv['created_at'][:10]}    Point de vente : {inv['site']}")
    doc.add_paragraph(f"Client : {inv['customer_name']}    Téléphone : {inv['customer_phone'] or '—'}")
    table=doc.add_table(rows=1,cols=6); table.alignment=WD_TABLE_ALIGNMENT.CENTER; table.style='Table Grid'
    headers=['N°','Désignation','Unité','Qté','P.U','Total']
    for cell,textv in zip(table.rows[0].cells,headers): cell.text=textv
    for i,it in enumerate(items,1):
        cells=table.add_row().cells
        vals=[str(i),it['description'],it['unit'],f"{it['quantity']:g}",f"{it['unit_price']:.2f}",f"{it['line_total']:.2f}"]
        for cell,textv in zip(cells,vals): cell.text=textv; cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
    doc.add_paragraph('')
    for label,value in [('Sous-total',inv['subtotal']),('TVA',inv['tax_amount']),('TOTAL',inv['total']),('Payé',inv['paid']),('Reste',inv['total']-inv['paid'])]:
        p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.RIGHT; rr=p.add_run(f'{label} : {value:,.2f} {inv["currency"]}'); rr.bold=(label=='TOTAL')
    footer=section.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.CENTER; footer.add_run('ZÉNITH GESTION').font.color.rgb=RGBColor(160,160,160)
    buff=BytesIO(); doc.save(buff); buff.seek(0)
    return send_file(buff,as_attachment=True,download_name=f"{inv['invoice_no']}.docx",mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')

@app.route('/parametres/facture', methods=['GET','POST'])
@roles('TECHNICIEN')
def invoice_settings():
    profile=db().execute('SELECT * FROM invoice_profile WHERE id=1').fetchone()
    if request.method=='POST':
        fields={k:request.form.get(k,'').strip() for k in ['company_name','trade_name','address','phone','email','rccm','id_nat','nif','tax_number','website','invoice_prefix','footer_text','primary_color','invoice_label','proforma_label','additional_info']}
        if not fields['company_name'] or not fields['trade_name']:
            flash('La raison sociale et le nom commercial sont obligatoires.'); return redirect(url_for('invoice_settings'))
        logo_name=profile['logo_filename'] if profile else ''; footer_name=profile['footer_image_filename'] if profile else ''
        for field,target in [('logo','logo'),('footer_image','footer')]:
            upload=request.files.get(field)
            if upload and upload.filename:
                ext=os.path.splitext(upload.filename.lower())[1]; signature=upload.stream.read(16); upload.stream.seek(0)
                valid=(ext=='.png' and signature.startswith(b'\x89PNG\r\n\x1a\n')) or (ext in ('.jpg','.jpeg') and signature.startswith(b'\xff\xd8\xff')) or (ext=='.webp' and signature.startswith(b'RIFF') and signature[8:12]==b'WEBP')
                if ext not in ALLOWED_LOGO_EXTENSIONS or not valid:
                    flash('Image refusée : fournissez un vrai fichier PNG, JPG ou WEBP.'); return redirect(url_for('invoice_settings'))
                safe=f"zenith_{target}_image{ext}"; upload.save(os.path.join(UPLOAD_DIR,safe))
                if target=='logo': logo_name=safe
                else: footer_name=safe
        branding=db().execute('SELECT * FROM app_branding WHERE id=1').fetchone()
        app_icon=branding['app_icon_filename'] if branding else ''; watermark=branding['watermark_filename'] if branding else ''
        for field,target in [('app_icon','icon'),('watermark','watermark')]:
            upload=request.files.get(field)
            if upload and upload.filename:
                ext=os.path.splitext(upload.filename.lower())[1]; signature=upload.stream.read(16); upload.stream.seek(0)
                valid=(ext=='.png' and signature.startswith(b'\x89PNG\r\n\x1a\n')) or (ext in ('.jpg','.jpeg') and signature.startswith(b'\xff\xd8\xff')) or (ext=='.webp' and signature.startswith(b'RIFF') and signature[8:12]==b'WEBP')
                if ext not in ALLOWED_LOGO_EXTENSIONS or not valid:
                    flash('Image refusée : fournissez un vrai fichier PNG, JPG ou WEBP.'); return redirect(url_for('invoice_settings'))
                safe=f"zenith_{target}_{secrets.token_hex(8)}{ext}"; upload.save(os.path.join(UPLOAD_DIR,safe))
                if target=='icon': app_icon=safe
                else: watermark=safe
        if request.form.get('remove_watermark')=='1': watermark=''
        try: watermark_opacity=max(0.02,min(0.20,float(request.form.get('watermark_opacity') or 0.07)))
        except ValueError: watermark_opacity=0.07
        try: watermark_size=max(120,min(600,int(request.form.get('watermark_size') or 360)))
        except ValueError: watermark_size=360
        db().execute('UPDATE app_branding SET app_icon_filename=?,watermark_filename=?,watermark_opacity=?,watermark_size=?,updated_at=? WHERE id=1',(app_icon,watermark,watermark_opacity,watermark_size,datetime.now().isoformat(timespec='seconds')))
        design_keys=['font_family','font_size','title_font_size','company_font_size','logo_width','logo_height','table_font_size','table_header_font_size','unit_header_font_size','footer_image_height','company_alignment','title_alignment','page_bg','body_color','title_bg','title_color','table_header_bg','table_header_color','table_border','table_alt_bg','total_bg']
        design={k:request.form.get(k,'') for k in design_keys}
        if design['font_family'] not in ('Helvetica','Times-Roman','Courier'): design['font_family']='Helvetica'
        try: design['font_size']=max(7,min(16,int(design['font_size'] or 9)))
        except ValueError: design['font_size']=9
        try: design['title_font_size']=max(14,min(36,int(design['title_font_size'] or 23)))
        except ValueError: design['title_font_size']=23
        for key,default,low,high in [('company_font_size',10,7,24),('logo_width',105,30,240),('logo_height',60,20,140),('table_font_size',8,6,16),('table_header_font_size',8,6,18),('unit_header_font_size',8,6,18),('footer_image_height',28,8,100)]:
            try: design[key]=max(low,min(high,int(design.get(key) or default)))
            except ValueError: design[key]=default
        if design['company_alignment'] not in ('left','center','right'): design['company_alignment']='left'
        if design['title_alignment'] not in ('left','center','right'): design['title_alignment']='right'
        for k in ['page_bg','body_color','title_bg','title_color','table_header_bg','table_header_color','table_border','table_alt_bg','total_bg']:
            if not re.fullmatch(r'#[0-9a-fA-F]{6}',design.get(k,'') or ''): design[k]='#ffffff' if k=='page_bg' else '#222222'
        try: default_tax=max(0,min(100,float(request.form.get('default_tax_rate') or 0)))
        except ValueError: default_tax=0
        now=datetime.now().isoformat(timespec='seconds')
        db().execute("UPDATE invoice_profile SET company_name=?,trade_name=?,address=?,phone=?,email=?,rccm=?,id_nat=?,nif=?,tax_number=?,website=?,invoice_prefix=?,footer_text=?,primary_color=?,logo_filename=?,design_json=?,footer_image_filename=?,invoice_label=?,proforma_label=?,default_tax_rate=?,additional_info=?,updated_at=? WHERE id=1",(fields['company_name'],fields['trade_name'],fields['address'],fields['phone'],fields['email'],fields['rccm'],fields['id_nat'],fields['nif'],fields['tax_number'],fields['website'],fields['invoice_prefix'],fields['footer_text'],fields['primary_color'] if re.fullmatch(r'#[0-9a-fA-F]{6}',fields['primary_color'] or '') else '#17365d',logo_name,json.dumps(design),footer_name,fields['invoice_label'] or 'FACTURE',fields['proforma_label'] or 'FACTURE PROFORMA',default_tax,fields['additional_info'],now))
        db().commit(); log('UPDATE_INVOICE_DESIGN','invoice_profile',1,{'logo_updated':bool(request.files.get('logo') and request.files['logo'].filename),'footer_image_updated':bool(request.files.get('footer_image') and request.files['footer_image'].filename),'app_icon_updated':bool(request.files.get('app_icon') and request.files['app_icon'].filename),'watermark_updated':bool(request.files.get('watermark') and request.files['watermark'].filename)}); flash('Modèle de facture et identité visuelle du logiciel enregistrés durablement.'); return redirect(url_for('invoice_settings'))
    gallery=db().execute("SELECT * FROM campaign_media WHERE filename LIKE 'logo_%' ORDER BY id DESC").fetchall()
    branding=db().execute('SELECT * FROM app_branding WHERE id=1').fetchone()
    try: design=json.loads(profile['design_json'] or '{}') if profile else {}
    except Exception: design={}
    return render_template('invoice_settings.html',profile=profile,gallery=gallery,design=design,branding=branding)

@app.route('/parametres/logo/galerie', methods=['POST'])
@roles('TECHNICIEN')
def logo_gallery():
    action=request.form.get('action')
    if action=='upload':
        upload=request.files.get('gallery_image')
        if not upload or not upload.filename: flash('Choisissez une image à ajouter à la galerie.'); return redirect(url_for('invoice_settings'))
        ext=os.path.splitext(upload.filename.lower())[1]; signature=upload.stream.read(16); upload.stream.seek(0)
        valid=(ext=='.png' and signature.startswith(b'\x89PNG\r\n\x1a\n')) or (ext in ('.jpg','.jpeg') and signature.startswith(b'\xff\xd8\xff')) or (ext=='.webp' and signature.startswith(b'RIFF') and signature[8:12]==b'WEBP')
        if ext not in ALLOWED_LOGO_EXTENSIONS or not valid: flash('Image refusée : format ou contenu invalide.'); return redirect(url_for('invoice_settings'))
        filename='logo_'+secrets.token_hex(12)+ext; upload.save(os.path.join(UPLOAD_DIR,filename))
        db().execute('INSERT INTO campaign_media(filename,original_name,uploaded_at,uploaded_by) VALUES(?,?,?,?)',(filename,secure_filename(upload.filename)[:180],datetime.now().isoformat(timespec='seconds'),g.user['id']))
        db().commit(); log('UPLOAD_LOGO_GALLERY','campaign_media',None,{'filename':filename}); flash('Image ajoutée à la galerie.')
    elif action=='select':
        asset=db().execute("SELECT filename FROM campaign_media WHERE id=? AND filename LIKE 'logo_%'",(request.form.get('asset_id'),)).fetchone()
        if not asset: abort(404)
        db().execute('UPDATE invoice_profile SET logo_filename=?,updated_at=? WHERE id=1',(asset['filename'],datetime.now().isoformat(timespec='seconds'))); db().commit(); log('SELECT_LOGO_GALLERY','invoice_profile',1,{'filename':asset['filename']}); flash('Logo de la galerie appliqué aux prochaines factures.')
    elif action=='delete':
        asset=db().execute("SELECT id,filename FROM campaign_media WHERE id=? AND filename LIKE 'logo_%'",(request.form.get('asset_id'),)).fetchone()
        active=db().execute('SELECT logo_filename FROM invoice_profile WHERE id=1').fetchone()
        if not asset: abort(404)
        if active and active['logo_filename']==asset['filename']:
            flash('Impossible de supprimer le logo actuellement utilisé. Choisissez d’abord un autre logo.'); return redirect(url_for('invoice_settings'))
        db().execute('DELETE FROM campaign_media WHERE id=?',(asset['id'],)); db().commit()
        try: os.remove(os.path.join(UPLOAD_DIR,asset['filename']))
        except OSError: pass
        log('DELETE_LOGO_GALLERY','campaign_media',asset['id'],{'filename':asset['filename']}); flash('Image supprimée de la galerie.')
    else: abort(400)
    return redirect(url_for('invoice_settings'))

@app.route('/transferts', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','IGF')
def transfers():
    if request.method=='POST':
        origin=request.form.get('from_site'); destination=request.form.get('to_site')
        if origin not in scoped_sites() or destination not in SITES or origin==destination: abort(403)
        conn=db()
        try:
            conn.execute('BEGIN IMMEDIATE')
            ids=request.form.getlist('product_id[]'); qtys=request.form.getlist('quantity[]'); requested={}
            for pid,raw in zip(ids,qtys):
                if not pid: continue
                qty=float(raw)
                if qty<=0: raise ValueError('Quantité de transfert invalide.')
                requested[pid]=requested.get(pid,0)+qty
            if not requested: raise ValueError('Ajoutez au moins un article au transfert.')
            validated=[]
            for pid,qty in requested.items():
                product=conn.execute('SELECT * FROM products WHERE id=? AND active=1',(pid,)).fetchone()
                if not product: raise ValueError('Article introuvable.')
                row=conn.execute('SELECT quantity FROM site_stock WHERE product_id=? AND site=?',(pid,origin)).fetchone()
                available=float(row['quantity']) if row else 0
                if qty>available: raise ValueError(f"Stock insuffisant pour {product['name']} : {available:g} disponible(s).")
                validated.append((product,qty))
            now=datetime.now().isoformat(timespec='seconds')
            prefix=site_code(origin)
            day=date.today().strftime('%Y%m%d')
            count=conn.execute('SELECT COUNT(*) n FROM stock_transfers WHERE transfer_no LIKE ?',(f'{prefix}-TR-{day}-%',)).fetchone()['n']+1
            number=f'{prefix}-TR-{day}-{count:04d}'
            cur=conn.execute("INSERT INTO stock_transfers(transfer_no,from_site,to_site,status,note,created_by,created_at) VALUES(?,?,? ,'COMPLETED',?,?,?)",(number,origin,destination,request.form.get('note','').strip(),g.user['id'],now))
            tid=cur.lastrowid
            for product,qty in validated:
                conn.execute('UPDATE site_stock SET quantity=quantity-?,updated_at=? WHERE product_id=? AND site=?',(qty,now,product['id'],origin))
                conn.execute('INSERT INTO site_stock(product_id,site,quantity,updated_at) VALUES(?,?,?,?) ON CONFLICT(product_id,site) DO UPDATE SET quantity=quantity+excluded.quantity,updated_at=excluded.updated_at',(product['id'],destination,qty,now))
                conn.execute('INSERT INTO stock_transfer_items(transfer_id,product_id,quantity) VALUES(?,?,?)',(tid,product['id'],qty))
                conn.execute('INSERT INTO stock_movements(product_id,site,movement_type,quantity,reference,note,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(product['id'],origin,'TRANSFER_OUT',-qty,number,f'Transfert vers {destination}',g.user['id'],now))
                conn.execute('INSERT INTO stock_movements(product_id,site,movement_type,quantity,reference,note,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(product['id'],destination,'TRANSFER_IN',qty,number,f'Transfert depuis {origin}',g.user['id'],now))
            conn.commit(); log('CREATE_STOCK_TRANSFER','stock_transfer',tid,{'transfer_no':number,'from':origin,'to':destination,'lines':len(validated)}); flash(f'Transfert {number} enregistré. Les deux stocks ont été mis à jour.')
            return redirect(url_for('transfers'))
        except Exception as exc:
            conn.rollback(); flash(f'Transfert refusé : {exc}')
    sites=scoped_sites()
    rows=db().execute('SELECT t.*,u.full_name FROM stock_transfers t JOIN users u ON u.id=t.created_by WHERE t.from_site IN ('+','.join('?' for _ in sites)+') OR t.to_site IN ('+','.join('?' for _ in sites)+') ORDER BY t.id DESC LIMIT 200',sites+sites).fetchall()
    products_list=db().execute('SELECT id,sku,name,unit FROM products WHERE active=1 ORDER BY name').fetchall()
    stock_rows=db().execute('SELECT product_id,site,quantity FROM site_stock WHERE site IN ('+','.join('?' for _ in SITES)+')',SITES).fetchall()
    stock_map={site:{} for site in SITES}
    for r in stock_rows: stock_map[r['site']][str(r['product_id'])]=float(r['quantity'])
    return render_template('transfers.html',rows=rows,sites=sites,all_sites=SITES,products=products_list,stock_map=stock_map)

def normalize_whatsapp_number(raw):
    """Return a wa.me-compatible international number (digits only)."""
    value = re.sub(r"[^0-9+]", "", (raw or "").strip())
    if value.startswith('+'):
        digits = value[1:]
    else:
        digits = value
    if digits.startswith('00'):
        digits = digits[2:]
    elif digits.startswith('0'):
        # DRC national format: 0XXXXXXXXX -> 243XXXXXXXXX
        digits = '243' + digits[1:]
    elif len(digits) == 9:
        digits = '243' + digits
    if not digits.isdigit() or not (10 <= len(digits) <= 15):
        raise ValueError('Numéro WhatsApp invalide. Utilisez le format international, par exemple +243…')
    return digits


@app.route('/parametres/magasins', methods=['GET','POST'])
@roles('TECHNICIEN')
def store_settings():
    global SITES
    if request.method == 'POST':
        name=' '.join(request.form.get('name','').strip().upper().split())
        if len(name)<3 or len(name)>60:
            flash('Le nom du point de vente doit contenir entre 3 et 60 caractères.')
        elif name in SITES:
            flash('Ce point de vente existe déjà.')
        else:
            now=datetime.now().isoformat(timespec='seconds')
            db().execute('INSERT INTO stores(name,active,created_at,created_by) VALUES(?,1,?,?)',(name,now,g.user['id']))
            db().execute('INSERT OR IGNORE INTO site_stock(product_id,site,quantity,updated_at) SELECT id,?,0,? FROM products',(name,now))
            db().commit(); SITES=[r[0] for r in db().execute('SELECT name FROM stores WHERE active=1 ORDER BY name').fetchall()]
            log('CREATE_STORE','store',None,{'name':name}); flash('Nouveau point de vente ajouté. Les utilisateurs peuvent maintenant y être affectés.')
        return redirect(url_for('store_settings'))
    rows=db().execute('SELECT s.*,u.full_name created_by_name FROM stores s LEFT JOIN users u ON u.id=s.created_by ORDER BY s.active DESC,s.name').fetchall()
    return render_template('stores.html',rows=rows)

@app.route('/acces-distant')
@roles('TECHNICIEN')
def remote_access():
    url=public_base_url()
    return render_template('remote_access.html', public_url=url, tunnel_active=bool(url))


@app.route('/mon-profil', methods=['GET','POST'])
@login_required
def my_profile():
    current=db().execute('SELECT * FROM users WHERE id=?',(g.user['id'],)).fetchone()
    if request.method=='POST':
        try:
            phone=request.form.get('phone','').strip()[:40]
            email=request.form.get('email','').strip()[:160]
            if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
                raise ValueError('Adresse e-mail invalide.')
            photo_name=current['profile_photo'] or ''
            upload=request.files.get('photo')
            if upload and upload.filename:
                ext=os.path.splitext(upload.filename.lower())[1]
                if ext not in ('.jpg','.jpeg','.png','.webp'):
                    raise ValueError('Format photo accepté : JPG, PNG ou WEBP.')
                raw=upload.read(2*1024*1024+1)
                if not raw or len(raw)>2*1024*1024:
                    raise ValueError('La photo doit peser au maximum 2 Mo.')
                try:
                    from PIL import Image
                    check=Image.open(BytesIO(raw)); check.verify()
                except Exception:
                    raise ValueError('Le fichier choisi n’est pas une image valide.')
                photo_dir=os.path.join(BASE,'data','employee_photos'); os.makedirs(photo_dir,exist_ok=True)
                photo_name=secrets.token_hex(18)+ext
                with open(os.path.join(photo_dir,photo_name),'wb') as handle: handle.write(raw)
            if g.user['role']=='TECHNICIEN':
                full_name=request.form.get('full_name','').strip()[:120]
                matricule=request.form.get('matricule','').strip()[:40]
                job_title=request.form.get('job_title','').strip()[:100]
                site=request.form.get('site') or None
                hired_on=request.form.get('hired_on','').strip()
                if not full_name: raise ValueError('Le nom complet est obligatoire.')
                if site and site not in SITES: raise ValueError('Point de vente inconnu.')
                parts=full_name.split(' ',1)
                first_name=parts[0]; last_name=parts[1] if len(parts)>1 else ''
                db().execute('UPDATE users SET full_name=?,first_name=?,last_name=?,matricule=?,job_title=?,site=?,phone=?,email=?,hired_on=?,profile_photo=? WHERE id=?',
                    (full_name,first_name,last_name,matricule,job_title,site,phone,email,hired_on,photo_name,g.user['id']))
            else:
                db().execute('UPDATE users SET phone=?,email=?,profile_photo=? WHERE id=?',(phone,email,photo_name,g.user['id']))
            db().commit(); log('UPDATE_OWN_PROFILE','user',g.user['id'],{'photo_updated':bool(upload and upload.filename)})
            flash('Profil enregistré.')
        except sqlite3.IntegrityError:
            db().rollback(); flash('Ce matricule est déjà attribué à un autre employé.')
        except Exception as exc:
            db().rollback(); flash(str(exc))
        return redirect(url_for('my_profile'))
    return render_template('my_profile.html', employee=current, sites=SITES)


@app.route('/cartes/editeur', methods=['GET','POST'])
@roles('TECHNICIEN')
def employee_card_editor():
    defaults={
        'company':'ZÉNITH INFORMATIQUE ET BUREAUTIQUE','subtitle':'CARTE PROFESSIONNELLE',
        'primary':'#17365d','secondary':'#0f766e','text':'#172033','background':'#ffffff',
        'accent':'#d6a84f','orientation':'landscape','width_mm':86,'height_mm':54,
        'show_phone':True,'show_site':True,'show_role':True,'show_hired':False,
        'watermark_opacity':0.08,'logo':'','watermark':'','background_image':''
    }
    row=db().execute('SELECT design_json FROM employee_card_design WHERE id=1').fetchone()
    try: design={**defaults,**(json.loads(row['design_json']) if row else {})}
    except Exception: design=defaults.copy()
    if request.method=='POST':
        def color(name,default):
            value=request.form.get(name,default).strip()
            return value if re.fullmatch(r'#[0-9a-fA-F]{6}',value) else default
        design.update({
            'company':request.form.get('company','').strip()[:100] or defaults['company'],
            'subtitle':request.form.get('subtitle','').strip()[:80] or defaults['subtitle'],
            'primary':color('primary',defaults['primary']),'secondary':color('secondary',defaults['secondary']),
            'text':color('text',defaults['text']),'background':color('background',defaults['background']),
            'accent':color('accent',defaults['accent']),
            'orientation':'portrait' if request.form.get('orientation')=='portrait' else 'landscape',
            'width_mm':max(45,min(120,int(request.form.get('width_mm','86') or 86))),
            'height_mm':max(45,min(120,int(request.form.get('height_mm','54') or 54))),
            'show_phone':request.form.get('show_phone')=='1','show_site':request.form.get('show_site')=='1',
            'show_role':request.form.get('show_role')=='1','show_hired':request.form.get('show_hired')=='1',
            'watermark_opacity':max(0,min(.35,float(request.form.get('watermark_opacity','0.08') or .08)))
        })
        for field in ('logo','watermark','background_image'):
            upload=request.files.get(field)
            if upload and upload.filename:
                ext=os.path.splitext(upload.filename.lower())[1]
                if ext not in ('.png','.jpg','.jpeg','.webp'):
                    flash('Images acceptées : PNG, JPG ou WEBP.'); return redirect(url_for('employee_card_editor'))
                raw=upload.read(2*1024*1024+1)
                if not raw or len(raw)>2*1024*1024:
                    flash('Chaque image doit peser au maximum 2 Mo.'); return redirect(url_for('employee_card_editor'))
                try:
                    from PIL import Image
                    im=Image.open(BytesIO(raw)); im.verify()
                except Exception:
                    flash('Une image fournie est invalide.'); return redirect(url_for('employee_card_editor'))
                filename='card_'+field+'_'+secrets.token_hex(10)+ext
                with open(os.path.join(UPLOAD_DIR,filename),'wb') as f: f.write(raw)
                design[field]=filename
        now=datetime.now().isoformat(timespec='seconds')
        db().execute('INSERT INTO employee_card_design(id,design_json,updated_by,updated_at) VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET design_json=excluded.design_json,updated_by=excluded.updated_by,updated_at=excluded.updated_at',(json.dumps(design,ensure_ascii=False),g.user['id'],now))
        db().commit(); log('UPDATE_EMPLOYEE_CARD_DESIGN','employee_card_design',1,{'orientation':design['orientation']})
        flash('Design des cartes enregistré. Les prochaines cartes utiliseront ce modèle.')
        return redirect(url_for('employee_card_editor'))
    return render_template('employee_card_editor.html',design=design)

@app.route('/employes')
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','GERANT')
def employee_directory():
    q=request.args.get('q','').strip()[:100]
    site=request.args.get('site','').strip()
    role=request.args.get('role','').strip()
    status=request.args.get('status','').strip()
    title=request.args.get('title','').strip()
    clauses=[]; args=[]
    if g.user['role']=='GERANT':
        clauses.append('site=?'); args.append(g.user['site'] or '')
    elif site and site in SITES:
        clauses.append('site=?'); args.append(site)
    if q:
        clauses.append('(full_name LIKE ? OR username LIKE ? OR matricule LIKE ?)'); args.extend([f'%{q}%']*3)
    if role:
        clauses.append('role=?'); args.append(role)
    if status in ('0','1'):
        clauses.append('active=?'); args.append(int(status))
    if title:
        clauses.append('job_title LIKE ?'); args.append(f'%{title}%')
    where=(' WHERE '+' AND '.join(clauses)) if clauses else ''
    rows=db().execute('SELECT id,username,full_name,role,site,active,matricule,job_title,phone,email,hired_on,profile_photo FROM users'+where+' ORDER BY full_name',args).fetchall()
    return render_template('employee_directory.html',rows=rows,sites=SITES,q=q,site=site,role=role,status=status,title=title)


@app.route('/employes/<int:user_id>', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','GERANT')
def employee_detail(user_id):
    target=db().execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
    if not target: abort(404)
    if g.user['role']=='GERANT' and target['site']!=g.user['site']: abort(403)
    if request.method=='POST':
        if g.user['role']!='TECHNICIEN': abort(403)
        full_name=request.form.get('full_name','').strip()[:120]
        matricule=request.form.get('matricule','').strip()[:40]
        job_title=request.form.get('job_title','').strip()[:100]
        site=request.form.get('site') or None
        phone=request.form.get('phone','').strip()[:40]
        email=request.form.get('email','').strip()[:160]
        hired_on=request.form.get('hired_on','').strip()
        active=(target['active'] if user_id==g.user['id'] else (1 if request.form.get('active')=='1' else 0))
        photo_name=target['profile_photo'] or ''
        upload=request.files.get('photo')
        if upload and upload.filename:
            ext=os.path.splitext(upload.filename.lower())[1]
            if ext not in ('.jpg','.jpeg','.png','.webp'):
                flash('Format photo accepté : JPG, PNG ou WEBP.'); return redirect(url_for('employee_detail',user_id=user_id))
            raw=upload.read(2*1024*1024+1)
            if not raw or len(raw)>2*1024*1024:
                flash('La photo doit peser au maximum 2 Mo.'); return redirect(url_for('employee_detail',user_id=user_id))
            try:
                from PIL import Image
                check=Image.open(BytesIO(raw)); check.verify()
            except Exception:
                flash('Le fichier choisi n’est pas une image valide.'); return redirect(url_for('employee_detail',user_id=user_id))
            photo_dir=os.path.join(BASE,'data','employee_photos'); os.makedirs(photo_dir,exist_ok=True)
            photo_name=secrets.token_hex(18)+ext
            with open(os.path.join(photo_dir,photo_name),'wb') as handle: handle.write(raw)
        if not full_name or (site and site not in SITES):
            flash('Nom ou point de vente invalide.'); return redirect(url_for('employee_detail',user_id=user_id))
        if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
            flash('Adresse e-mail invalide.'); return redirect(url_for('employee_detail',user_id=user_id))
        parts=full_name.split(' ',1)
        try:
            db().execute('UPDATE users SET full_name=?,first_name=?,last_name=?,matricule=?,job_title=?,site=?,phone=?,email=?,hired_on=?,profile_photo=?,active=? WHERE id=?',
                (full_name,parts[0],parts[1] if len(parts)>1 else '',matricule,job_title,site,phone,email,hired_on,photo_name,active,user_id))
            db().commit(); log('UPDATE_EMPLOYEE_PROFILE','user',user_id,{'matricule':matricule,'site':site,'active':active})
            flash('Fiche professionnelle mise à jour.')
        except sqlite3.IntegrityError:
            db().rollback(); flash('Ce matricule est déjà utilisé.')
        return redirect(url_for('employee_detail',user_id=user_id))
    return render_template('employee_detail.html',employee=target,sites=SITES)


@app.route('/employes/photo/<int:user_id>')
@login_required
def employee_photo(user_id):
    row=db().execute('SELECT profile_photo,site FROM users WHERE id=?',(user_id,)).fetchone()
    if not row or not row['profile_photo']: abort(404)
    if g.user['role'] not in ('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','GERANT') and user_id!=g.user['id']: abort(403)
    if g.user['role']=='GERANT' and row['site']!=g.user['site']: abort(403)
    photo_dir=os.path.realpath(os.path.join(BASE,'data','employee_photos'))
    path=os.path.realpath(os.path.join(photo_dir,row['profile_photo']))
    if os.path.commonpath([photo_dir,path])!=photo_dir or not os.path.isfile(path): abort(404)
    response=send_file(path,conditional=True,max_age=0)
    response.headers['Cache-Control']='private, no-store'
    return response


@app.route('/utilisateurs', methods=['GET','POST'])
@roles('TECHNICIEN')
def users():
    if request.method=='POST':
        try:
            username=request.form.get('username','').strip()
            full_name=request.form.get('full_name','').strip()
            role=request.form.get('role','')
            site=request.form.get('site') or None
            pwd=request.form.get('password','')
            whatsapp=normalize_whatsapp_number(request.form.get('whatsapp',''))
            allowed_roles=('DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING','GERANT','MAGASINIER','CAISSIER')
            if not username or not full_name or role not in allowed_roles or len(pwd)<12:
                raise ValueError('Champs invalides')
            if role in ('GERANT','MAGASINIER','CAISSIER') and site not in SITES:
                raise ValueError('Un point de vente doit être attribué')
            if role in ('DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING') and site is not None:
                raise ValueError('Les rôles centraux ne sont pas affectés à un magasin')
            cur=db().execute('INSERT INTO users(username,password_hash,full_name,role,site,created_at,whatsapp) VALUES(?,?,?,?,?,?,?)',(username,generate_password_hash(pwd),full_name,role,site,datetime.now().isoformat(timespec='seconds'),whatsapp))
            db().commit()
            public_base=public_base_url()
            login_url=(public_base + url_for('login')) if public_base else url_for('login', _external=True)
            share_message=(f"Bonjour {full_name},\n\nVotre compte ZÉNITH GESTION a été créé.\nLien de connexion : {login_url}\nIdentifiant : {username}\nMot de passe initial : {pwd}\n\nConnectez-vous puis changez immédiatement ce mot de passe et gardez vos identifiants confidentiels.\n\n— ZÉNITH INFORMATIQUE ET BUREAUTIQUE")
            share_url=f"https://wa.me/{whatsapp}?text={quote(share_message)}"
            log('CREATE_USER','user',cur.lastrowid,{'username':username,'role':role,'site':site})
            if request.form.get('send_biometric') == '1':
                try:
                    created=db().execute('SELECT * FROM users WHERE id=?',(cur.lastrowid,)).fetchone()
                    biometric_send_employee_record(created)
                    flash(f'Compte créé et transmis au terminal. Enregistrez maintenant son empreinte sur le lecteur avec le numéro {cur.lastrowid}.')
                except Exception as exc:
                    flash(f'Compte créé, mais non transmis au terminal : {exc}. Vous pourrez réessayer depuis la liste des utilisateurs.')
            else:
                flash('Compte créé. Vous pouvez maintenant partager ses accès sur WhatsApp.')
        except sqlite3.IntegrityError:
            db().rollback(); flash('Cet identifiant existe déjà. Choisissez un autre identifiant.')
        except Exception:
            db().rollback(); flash('Création impossible : vérifiez le nom, le rôle, le magasin et le mot de passe (12 caractères minimum).')
    rows=db().execute('SELECT id,username,full_name,role,site,active,created_at,whatsapp FROM users ORDER BY id').fetchall()
    permission_rows=db().execute('SELECT user_id,permission_key,allowed FROM user_permissions').fetchall()
    permission_map={(r['user_id'],r['permission_key']):r['allowed'] for r in permission_rows}
    return render_template('users.html', rows=rows, sites=SITES, permission_keys=list(PERMISSION_LABELS), permission_map=permission_map, share_url=locals().get('share_url'), share_name=locals().get('full_name',''))

@app.route('/utilisateurs/<int:user_id>/action', methods=['POST'])
@roles('TECHNICIEN')
def user_action(user_id):
    target=db().execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
    if not target: abort(404)
    action=request.form.get('action','')
    try:
        if action=='set_permission':
            key=request.form.get('permission_key','')
            value=request.form.get('allowed','default')
            if key not in PERMISSION_LABELS or value not in ('default','0','1'):
                raise ValueError('Autorisation inconnue.')
            if key=='messages' and value=='1' and target['role'] not in ('TECHNICIEN','DIRECTION','RH','CHARGE_MARKETING'):
                raise ValueError('Les messages aux clients sont réservés au DG, au RH, au chargé de marketing et au technicien.')
            if value=='default':
                db().execute('DELETE FROM user_permissions WHERE user_id=? AND permission_key=?',(user_id,key))
            else:
                db().execute('INSERT INTO user_permissions(user_id,permission_key,allowed,updated_by,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(user_id,permission_key) DO UPDATE SET allowed=excluded.allowed,updated_by=excluded.updated_by,updated_at=excluded.updated_at',(user_id,key,int(value),g.user['id'],datetime.now().isoformat(timespec='seconds')))
            db().commit(); log('SET_USER_PERMISSION','user',user_id,{'permission':key,'value':value})
            flash('Autorisation mise à jour : '+PERMISSION_LABELS[key]+'.')
        elif action=='update_access':
            role=request.form.get('role',''); site=request.form.get('site') or None
            if target['role']=='TECHNICIEN':
                if role!='TECHNICIEN' or (site is not None and site not in SITES): raise ValueError('Le compte technicien conserve son rôle ; seule son affectation opérationnelle peut être modifiée.')
            else:
                allowed_roles=('DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING','GERANT','MAGASINIER','CAISSIER')
                if role not in allowed_roles: raise ValueError('Rôle non autorisé')
                if role in ('GERANT','MAGASINIER','CAISSIER') and site not in SITES: raise ValueError('Magasin obligatoire')
                if role in ('DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING') and site is not None: raise ValueError('Rôle central sans magasin')
            db().execute('UPDATE users SET role=?,site=? WHERE id=?',(role,site,user_id)); db().commit()
            log('UPDATE_USER_ACCESS','user',user_id,{'role':role,'site':site})
            flash('Rôle et affectation mis à jour.')
        elif action=='toggle_active':
            new_state=0 if target['active'] else 1
            if user_id==g.user['id'] and new_state==0: raise ValueError('Vous ne pouvez pas désactiver votre propre compte.')
            if target['role']=='TECHNICIEN' and new_state==0:
                active_tech=db().execute("SELECT COUNT(*) n FROM users WHERE role='TECHNICIEN' AND active=1").fetchone()['n']
                if active_tech<=1: raise ValueError('Impossible de désactiver le dernier technicien actif.')
            db().execute('UPDATE users SET active=? WHERE id=?',(new_state,user_id))
            if not new_state:
                db().execute('UPDATE employee_qr SET active=0,revoked_at=? WHERE user_id=? AND active=1',(datetime.now().isoformat(timespec='seconds'),user_id))
            db().commit(); log('TOGGLE_USER_ACTIVE','user',user_id,{'active':new_state})
            flash('Compte activé.' if new_state else 'Compte désactivé ; ses QR actifs ont été révoqués.')
        elif action=='reset_password':
            pwd=request.form.get('new_password','')
            if len(pwd)<12: raise ValueError('Le nouveau mot de passe doit contenir au moins 12 caractères.')
            db().execute('UPDATE users SET password_hash=? WHERE id=?',(generate_password_hash(pwd),user_id)); db().commit()
            log('RESET_USER_PASSWORD','user',user_id,{'username':target['username']})
            flash('Mot de passe réinitialisé. Transmettez-le au titulaire par un canal sûr.')
        else:
            abort(400)
    except ValueError as exc:
        db().rollback(); flash(str(exc))
    return redirect(url_for('users'))

@app.route('/employes/export/<fmt>')
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','GERANT')
def employee_directory_export(fmt):
    if fmt not in ('pdf','docx'): abort(404)
    q=request.args.get('q','').strip()[:100]
    selected=request.args.get('site','').strip()
    role=request.args.get('role','').strip()
    status=request.args.get('status','').strip()
    title=request.args.get('title','').strip()
    clauses=[]; args=[]; allowed_sites=scoped_sites()
    if g.user['role']=='GERANT':
        clauses.append('site=?'); args.append(g.user['site'] or '')
    elif selected:
        if selected not in allowed_sites: abort(403)
        clauses.append('site=?'); args.append(selected)
    else:
        clauses.append('(site IN ('+','.join('?' for _ in allowed_sites)+') OR site IS NULL)') if allowed_sites else clauses.append('1=0')
        args.extend(allowed_sites)
    if q: clauses.append('(full_name LIKE ? OR username LIKE ? OR matricule LIKE ?)'); args.extend([f'%{q}%']*3)
    if role: clauses.append('role=?'); args.append(role)
    if status in ('0','1'): clauses.append('active=?'); args.append(int(status))
    if title: clauses.append('job_title LIKE ?'); args.append(f'%{title}%')
    rows=db().execute('SELECT id,username,full_name,role,site,active,matricule,job_title,phone,email,hired_on,profile_photo FROM users WHERE '+' AND '.join(clauses)+' ORDER BY site,full_name',args).fetchall()
    def photo_bytes(row):
        name=row['profile_photo'] or ''
        if not name: return None
        root=os.path.realpath(os.path.join(BASE,'data','employee_photos'))
        path=os.path.realpath(os.path.join(root,name))
        try:
            if os.path.commonpath([root,path])==root and os.path.isfile(path):
                with open(path,'rb') as f: raw=f.read()
                # Normalize JPG/PNG/WEBP to PNG so both PDF and Word can embed it reliably.
                from PIL import Image
                image=Image.open(BytesIO(raw)); image.load()
                if image.mode not in ('RGB','RGBA'): image=image.convert('RGB')
                normalized=BytesIO(); image.save(normalized,format='PNG'); return normalized.getvalue()
        except (OSError,ValueError,ImportError): pass
        return None
    label=f"{selected or ('Magasin '+g.user['site'] if g.user['role']=='GERANT' else 'Tous les magasins')}"
    stamp=datetime.now().strftime('%d/%m/%Y à %H:%M')
    if fmt=='docx':
        from docx import Document
        from docx.shared import Cm,Pt,RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
        doc=Document(); section=doc.sections[0]; section.orientation=1
        section.page_width=Cm(29.7); section.page_height=Cm(21.0)
        section.left_margin=Cm(1.2); section.right_margin=Cm(1.2); section.top_margin=Cm(1.2); section.bottom_margin=Cm(1.2)
        title_p=doc.add_paragraph(); title_p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        run=title_p.add_run('ZÉNITH INFORMATIQUE ET BUREAUTIQUE'); run.bold=True; run.font.size=Pt(17); run.font.color.rgb=RGBColor(23,54,93)
        sub=doc.add_paragraph(); sub.alignment=WD_ALIGN_PARAGRAPH.CENTER
        r=sub.add_run('ANNUAIRE PROFESSIONNEL DU PERSONNEL'); r.bold=True; r.font.size=Pt(13)
        meta=doc.add_paragraph(f'{label}  •  {len(rows)} employé(s)  •  Édité le {stamp}'); meta.alignment=WD_ALIGN_PARAGRAPH.CENTER
        table=doc.add_table(rows=1,cols=8); table.style='Table Grid'; table.alignment=WD_TABLE_ALIGNMENT.CENTER
        headers=['Photo','Matricule','Nom complet','Fonction / rôle','Magasin','Téléphone','E-mail','Statut']
        for cell,val in zip(table.rows[0].cells,headers):
            cell.text=val; cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for run in cell.paragraphs[0].runs: run.bold=True; run.font.color.rgb=RGBColor(255,255,255); run.font.size=Pt(8)
            from docx.oxml import OxmlElement
            from docx.oxml.ns import qn
            shd=OxmlElement('w:shd'); shd.set(qn('w:fill'),'17365D'); cell._tc.get_or_add_tcPr().append(shd)
        for row in rows:
            cells=table.add_row().cells
            for cell in cells: cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            raw=photo_bytes(row)
            if raw:
                try: cells[0].paragraphs[0].add_run().add_picture(BytesIO(raw),width=Cm(1.35),height=Cm(1.35))
                except Exception: cells[0].text='—'
            else: cells[0].text='—'
            vals=[row['matricule'] or '—',row['full_name'],(row['job_title'] or row['role']),row['site'] or 'Central',row['phone'] or '—',row['email'] or '—','Actif' if row['active'] else 'Inactif']
            for cell,val in zip(cells[1:],vals):
                cell.text=str(val)
                for run in cell.paragraphs[0].runs: run.font.size=Pt(7.5)
            cells[0].width=Cm(1.6)
        for row in table.rows:
            row.height=Cm(1.55)
        footer=section.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
        rr=footer.add_run('Document interne — ZÉNITH GESTION'); rr.font.size=Pt(8); rr.font.color.rgb=RGBColor(100,115,130)
        buff=BytesIO(); doc.save(buff); buff.seek(0)
        return send_file(buff,as_attachment=True,download_name='annuaire_personnel_zenith.docx',mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    from reportlab.lib.pagesizes import landscape,A4
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image as RLImage
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.utils import ImageReader
    styles=getSampleStyleSheet(); title_style=ParagraphStyle('ZenTitle',parent=styles['Title'],fontName='Helvetica-Bold',fontSize=16,textColor=colors.HexColor('#17365d'),alignment=TA_CENTER,spaceAfter=4)
    sub_style=ParagraphStyle('ZenSub',parent=styles['Heading2'],fontSize=11,alignment=TA_CENTER,textColor=colors.HexColor('#3b536d'))
    cell_style=ParagraphStyle('ZenCell',parent=styles['BodyText'],fontSize=7,leading=8)
    buff=BytesIO(); pdf=SimpleDocTemplate(buff,pagesize=landscape(A4),rightMargin=22,leftMargin=22,topMargin=22,bottomMargin=22)
    story=[Paragraph('ZÉNITH INFORMATIQUE ET BUREAUTIQUE',title_style),Paragraph('ANNUAIRE PROFESSIONNEL DU PERSONNEL',sub_style),Paragraph(f'{label} • {len(rows)} employé(s) • Édité le {stamp}',styles['Normal']),Spacer(1,12)]
    data=[[Paragraph(x,cell_style) for x in ['Photo','Matricule','Nom complet','Fonction / rôle','Magasin','Téléphone','E-mail','Statut']]]
    for row in rows:
        photo=photo_bytes(row)
        if photo:
            try: pic=RLImage(BytesIO(photo),width=34,height=34); pic.hAlign='CENTER'
            except Exception: pic='—'
        else: pic='—'
        vals=[row['matricule'] or '—',row['full_name'],row['job_title'] or row['role'],row['site'] or 'Central',row['phone'] or '—',row['email'] or '—','Actif' if row['active'] else 'Inactif']
        data.append([pic]+[Paragraph(str(v).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;'),cell_style) for v in vals])
    table=Table(data,colWidths=[44,66,125,90,75,82,130,48],repeatRows=1)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#17365d')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#d6dee7')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f3f6f9')]),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(0,0),(0,-1),'CENTER'),('FONTSIZE',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story.append(table); story.append(Spacer(1,12)); story.append(Paragraph('Document interne — diffusion réservée aux personnes autorisées.',styles['Italic']))
    pdf.build(story); buff.seek(0)
    return send_file(buff,as_attachment=True,download_name='annuaire_personnel_zenith.pdf',mimetype='application/pdf')


def attendance_period_summary(start, end, sites):
    if not sites:
        return [], [], {'days_present': 0, 'late_count': 0, 'early_count': 0, 'absence_count': 0, 'hours': 0.0}
    marks=','.join('?' for _ in sites)
    user_cols={r[1] for r in db().execute('PRAGMA table_info(users)').fetchall()}
    profile_select=','.join((col if col in user_cols else f"'' AS {col}") for col in ('matricule','job_title','profile_photo'))
    employees=db().execute("SELECT id,full_name,username,role,COALESCE(site,'MOBUTU II') site,created_at,"+profile_select+" FROM users WHERE active=1 AND (site IN ("+marks+") OR (site IS NULL AND role IN ('DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING'))) ORDER BY site,full_name",sites).fetchall()
    events=db().execute("SELECT * FROM attendance WHERE site IN ("+marks+") AND date(scanned_at) BETWEEN ? AND ? ORDER BY user_id,scanned_at",(*sites,start.isoformat(),end.isoformat())).fetchall()
    exceptions=db().execute("SELECT * FROM attendance_exceptions WHERE site IN ("+marks+") AND exception_date BETWEEN ? AND ? ORDER BY exception_date",(*sites,start.isoformat(),end.isoformat())).fetchall()
    legacy_rules={r['site']:r for r in db().execute("SELECT * FROM attendance_rules WHERE site IN ("+marks+")",sites).fetchall()}
    day_rules={(r['site'],r['weekday']):r for r in db().execute("SELECT * FROM attendance_day_rules WHERE site IN ("+marks+")",sites).fetchall()}
    evmap={}; exmap={}
    for e in events: evmap.setdefault((e['user_id'],e['site'],e['scanned_at'][:10]),[]).append(e)
    for x in exceptions: exmap[(x['user_id'],x['site'],x['exception_date'])]=x
    daily=[]; employee_rows=[]
    totals={'days_present':0,'late_count':0,'early_count':0,'absence_count':0,'hours':0.0}
    today=date.today()
    for emp in employees:
        try: created=date.fromisoformat(emp['created_at'][:10])
        except Exception: created=start
        days_present=late_count=early_count=absence_count=0; hours=0.0
        current=max(start,created)
        while current<=min(end,today):
            key=(emp['id'],emp['site'],current.isoformat())
            day_events=evmap.get(key,[])
            arrivals=[e for e in day_events if e['event']=='ARRIVAL']
            departures=[e for e in day_events if e['event']=='DEPARTURE']
            rule=day_rules.get((emp['site'],current.weekday()))
            legacy=legacy_rules.get(emp['site'])
            enabled=bool(rule['enabled']) if rule else bool(legacy and current.weekday() in [int(x) for x in legacy['workdays'].split(',') if x!=''])
            if arrivals:
                days_present+=1
                arrival_dt=datetime.fromisoformat(arrivals[0]['scanned_at'])
                if enabled:
                    expected_start=(rule['start_time'] if rule else legacy['start_time'])
                    grace=(rule['grace_minutes'] if rule else legacy['grace_minutes'])
                    start_dt=datetime.combine(current,time.fromisoformat(expected_start))+timedelta(minutes=int(grace))
                    if arrival_dt>start_dt: late_count+=1
                    if departures and datetime.fromisoformat(departures[-1]['scanned_at']).time()<time.fromisoformat(rule['end_time'] if rule else legacy['end_time']): early_count+=1
                open_arrival=None
                for event_row in day_events:
                    event_dt=datetime.fromisoformat(event_row['scanned_at'])
                    if event_row['event']=='ARRIVAL':
                        open_arrival=event_dt
                    elif event_row['event']=='DEPARTURE' and open_arrival and event_dt>open_arrival:
                        hours+=(event_dt-open_arrival).total_seconds()/3600
                        open_arrival=None
            elif enabled:
                ex=exmap.get(key)
                if ex and ex['status']=='APPROVED':
                    pass
                elif ex and ex['status']=='DECLARED':
                    daily.append({'employee':emp['full_name'],'site':emp['site'],'date':current.isoformat(),'status':'À valider','reason':ex['reason'],'exception_id':ex['id']})
                else:
                    absence_count+=1
                    daily.append({'employee':emp['full_name'],'site':emp['site'],'date':current.isoformat(),'status':'Absence à justifier','reason':ex['reason'] if ex else '', 'exception_id':ex['id'] if ex else None})
            current+=timedelta(days=1)
        employee_rows.append({'id':emp['id'],'full_name':emp['full_name'],'username':emp['username'],'role':emp['role'],'site':emp['site'],'matricule':emp['matricule'] or '', 'job_title':emp['job_title'] or '', 'profile_photo':emp['profile_photo'] or '', 'days_present':days_present,'late_count':late_count,'early_count':early_count,'absence_count':absence_count,'hours':round(hours,2),'schedule_configured':emp['site'] in legacy_rules or any(k[0]==emp['site'] for k in day_rules)})
        totals['days_present']+=days_present; totals['late_count']+=late_count; totals['early_count']+=early_count; totals['absence_count']+=absence_count; totals['hours']+=hours
    totals['hours']=round(totals['hours'],2)
    return employee_rows,daily,totals


def employee_photo_bytes(profile_photo):
    """Return a normalized PNG for embedding in exported HR documents."""
    if not profile_photo:
        return None
    root=os.path.realpath(os.path.join(BASE,'data','employee_photos'))
    path=os.path.realpath(os.path.join(root,profile_photo))
    try:
        if os.path.commonpath([root,path]) != root or not os.path.isfile(path):
            return None
        with open(path,'rb') as handle:
            raw=handle.read(5*1024*1024)
        from PIL import Image
        image=Image.open(BytesIO(raw)); image.load()
        image.thumbnail((500,500))
        if image.mode not in ('RGB','RGBA'):
            image=image.convert('RGB')
        out=BytesIO(); image.save(out,format='PNG',optimize=True)
        return out.getvalue()
    except Exception:
        return None


def attendance_scope_key(sites):
    return '|'.join(sorted(set(sites))) if sites else 'NONE'


def attendance_report_hash(start,end,sites,employees,daily,totals):
    payload={
        'start':start.isoformat(),'end':end.isoformat(),'sites':attendance_scope_key(sites),
        'employees':[{k:e.get(k) for k in ('id','full_name','username','site','matricule','job_title','profile_photo','days_present','late_count','early_count','absence_count','hours')} for e in employees],
        'daily':daily,'totals':totals
    }
    encoded=json.dumps(payload,ensure_ascii=False,sort_keys=True,default=str,separators=(',',':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def get_attendance_visa(start,end,sites,employees,daily,totals):
    digest=attendance_report_hash(start,end,sites,employees,daily,totals)
    return db().execute('SELECT v.*,u.username FROM attendance_report_visas v JOIN users u ON u.id=v.signed_by WHERE period_start=? AND period_end=? AND site_scope=? AND report_hash=?',(start.isoformat(),end.isoformat(),attendance_scope_key(sites),digest)).fetchone()


@app.route('/rh/presences/visa', methods=['POST'])
@roles('GERANT_GENERAL')
def attendance_report_visa():
    if g.user['role'] != 'GERANT_GENERAL': abort(403)
    try:
        start=date.fromisoformat(request.form.get('start',''))
        end=date.fromisoformat(request.form.get('end',''))
        if start>end or (end-start).days>92 or end>date.today():
            raise ValueError('Période invalide pour le visa.')
        sites=scoped_sites(); selected=request.form.get('site','').strip()
        if selected:
            if selected not in sites: abort(403)
            sites=[selected]
        employees,daily,totals=attendance_period_summary(start,end,sites)
        password=request.form.get('password','')
        if not check_password_hash(g.user['password_hash'],password):
            flash('Mot de passe incorrect : le visa n’a pas été enregistré.','error')
            return redirect(url_for('attendance_reports',start=start.isoformat(),end=end.isoformat(),site=selected))
        digest=attendance_report_hash(start,end,sites,employees,daily,totals)
        stamp=datetime.now().isoformat(timespec='seconds')
        db().execute('INSERT INTO attendance_report_visas(period_start,period_end,site_scope,report_hash,signed_by,signed_by_name,signed_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(period_start,period_end,site_scope,report_hash) DO UPDATE SET signed_by=excluded.signed_by,signed_by_name=excluded.signed_by_name,signed_at=excluded.signed_at',(start.isoformat(),end.isoformat(),attendance_scope_key(sites),digest,g.user['id'],g.user['full_name'],stamp))
        db().commit()
        log('ATTENDANCE_REPORT_VISA','attendance_report',None,{'period_start':start.isoformat(),'period_end':end.isoformat(),'sites':sites,'report_hash':digest})
        flash('Visa du Gérant général enregistré et lié à cette version précise du rapport.')
    except ValueError as exc:
        flash(str(exc))
    return redirect(url_for('attendance_reports',start=request.form.get('start',''),end=request.form.get('end',''),site=request.form.get('site','')))


@app.route('/rh/presences')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','RH')
def attendance_reports():

    today=date.today(); default_start=today.replace(day=1)
    try:
        start=date.fromisoformat(request.args.get('start',default_start.isoformat()))
        end=date.fromisoformat(request.args.get('end',today.isoformat()))
        if start>end or (end-start).days>92: raise ValueError()
    except ValueError:
        flash('Période invalide : maximum 93 jours.'); return redirect(url_for('attendance_reports'))
    all_sites=scoped_sites(); selected=request.args.get('site','')
    if selected:
        if selected not in all_sites: abort(403)
        report_sites=[selected]
    else:
        report_sites=all_sites
    employees,daily,totals=attendance_period_summary(start,end,report_sites)
    rules=db().execute('SELECT * FROM attendance_day_rules WHERE site IN ('+','.join('?' for _ in all_sites)+') ORDER BY site,weekday',all_sites).fetchall() if all_sites else []
    rule_map={(r['site'],r['weekday']):r for r in rules}
    exceptions=db().execute('SELECT x.*,u.full_name employee_name,creator.full_name creator_name,reviewer.full_name reviewer_name FROM attendance_exceptions x JOIN users u ON u.id=x.user_id LEFT JOIN users creator ON creator.id=x.created_by LEFT JOIN users reviewer ON reviewer.id=x.reviewed_by WHERE x.site IN ('+','.join('?' for _ in report_sites)+') AND x.exception_date BETWEEN ? AND ? ORDER BY x.exception_date DESC LIMIT 200',(*report_sites,start.isoformat(),end.isoformat())).fetchall() if report_sites else []
    employees_for_form=db().execute('SELECT id,full_name,site FROM users WHERE active=1 AND site IN ('+','.join('?' for _ in report_sites)+') ORDER BY full_name',report_sites).fetchall() if report_sites else []
    visa=get_attendance_visa(start,end,report_sites,employees,daily,totals)
    return render_template('attendance_reports.html',sites=all_sites,form_sites=report_sites,selected_site=selected,start=start.isoformat(),end=end.isoformat(),employees=employees,daily=daily,totals=totals,rules=rules,exceptions=exceptions,employees_for_form=employees_for_form,days=[('0','Lundi'),('1','Mardi'),('2','Mercredi'),('3','Jeudi'),('4','Vendredi'),('5','Samedi'),('6','Dimanche')],rule_map=rule_map,can_manage=g.user['role'] in ('TECHNICIEN','RH'),visa=visa)


@app.route('/rh/regles-presence', methods=['POST'])
@roles('TECHNICIEN','RH')
def attendance_rules_save():
    site=request.form.get('site','')
    try:
        if site not in SITES: raise ValueError('Magasin invalide.')
        now=datetime.now().isoformat(timespec='seconds'); saved=[]
        for weekday in range(7):
            enabled=request.form.get(f'enabled_{weekday}')=='1'
            start_time=request.form.get(f'start_{weekday}','').strip(); end_time=request.form.get(f'end_{weekday}','').strip()
            grace=int(request.form.get(f'grace_{weekday}','0') or 0)
            if enabled:
                if not start_time or not end_time: raise ValueError('Chaque jour ouvrable doit avoir une heure de début et de fin.')
                time.fromisoformat(start_time); time.fromisoformat(end_time)
                if time.fromisoformat(end_time)<=time.fromisoformat(start_time): raise ValueError('L’heure de sortie doit être postérieure à l’heure de début.')
            if not 0<=grace<=180: raise ValueError('La tolérance doit être comprise entre 0 et 180 minutes.')
            db().execute('INSERT INTO attendance_day_rules(site,weekday,enabled,start_time,end_time,grace_minutes,updated_by,updated_at) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(site,weekday) DO UPDATE SET enabled=excluded.enabled,start_time=excluded.start_time,end_time=excluded.end_time,grace_minutes=excluded.grace_minutes,updated_by=excluded.updated_by,updated_at=excluded.updated_at',(site,weekday,int(enabled),start_time,end_time,grace,g.user['id'],now))
            if enabled: saved.append(weekday)
        db().commit(); log('ATTENDANCE_WEEKLY_SCHEDULE_UPDATE','attendance_day_rules',None,{'site':site,'workdays':saved}); flash('Horaires hebdomadaires enregistrés pour chaque jour. Les rapports utiliseront ces heures.')
    except (ValueError,sqlite3.IntegrityError) as exc:
        db().rollback(); flash(str(exc))
    return redirect(url_for('attendance_reports',site=site))

@app.route('/rh/absence', methods=['POST'])
@roles('TECHNICIEN','RH')
def attendance_exception_create():
    try:
        user_id=int(request.form.get('user_id','0')); site=request.form.get('site',''); day=date.fromisoformat(request.form.get('exception_date','')); kind=request.form.get('exception_type',''); reason=request.form.get('reason','').strip()
        employee=db().execute('SELECT id,site,active FROM users WHERE id=?',(user_id,)).fetchone()
        if site not in SITES or not employee or not employee['active'] or employee['site']!=site: raise ValueError('Employé ou magasin invalide.')
        if day>date.today() or day<date.today()-timedelta(days=93): raise ValueError('La date doit être passée et rester dans les 93 derniers jours.')
        if kind not in ('ABSENCE','LEAVE','MISSION','SICK') or len(reason)<10: raise ValueError('Type invalide ou justification trop courte (10 caractères minimum).')
        cur=db().execute("INSERT INTO attendance_exceptions(user_id,site,exception_date,exception_type,status,reason,created_by,created_at) VALUES(?,?,?,?,'DECLARED',?,?,?)",(user_id,site,day.isoformat(),kind,reason,g.user['id'],datetime.now().isoformat(timespec='seconds')))
        db().commit(); log('ATTENDANCE_EXCEPTION_CREATE','attendance_exception',cur.lastrowid,{'user_id':user_id,'site':site,'date':day.isoformat(),'type':kind,'reason':reason}); flash('Déclaration enregistrée. Elle attend une validation.')
    except sqlite3.IntegrityError:
        db().rollback(); flash('Une déclaration existe déjà pour cet employé à cette date.')
    except (ValueError,TypeError) as exc:
        db().rollback(); flash(str(exc))
    return redirect(url_for('attendance_reports',site=request.form.get('site','')))


@app.route('/rh/absence/<int:exception_id>/decision', methods=['POST'])
@roles('TECHNICIEN','DIRECTION','RH')
def attendance_exception_review(exception_id):
    status=request.form.get('status',''); note=request.form.get('note','').strip()
    if status not in ('APPROVED','REJECTED'): abort(400)
    row=db().execute('SELECT * FROM attendance_exceptions WHERE id=?',(exception_id,)).fetchone()
    if not row: abort(404)
    if row['created_by']==g.user['id']:
        flash('Une personne ne peut pas valider sa propre déclaration.'); return redirect(url_for('attendance_reports',site=row['site']))
    db().execute("UPDATE attendance_exceptions SET status=?,reviewed_by=?,reviewed_at=?,reason=reason||? WHERE id=? AND status='DECLARED'",(status,g.user['id'],datetime.now().isoformat(timespec='seconds'),(' | Décision : '+note) if note else '',exception_id)); db().commit()
    log('ATTENDANCE_EXCEPTION_'+status,'attendance_exception',exception_id,{'note':note}); flash('Décision enregistrée.')
    return redirect(url_for('attendance_reports',site=row['site']))


@app.route('/rh/presences/export.xlsx')
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL')
def attendance_export_csv():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        from openpyxl.drawing.image import Image as XLImage
    except ImportError: return 'Installez openpyxl avec: pip install -r requirements.txt',500
    try:
        start=date.fromisoformat(request.args.get('start','')); end=date.fromisoformat(request.args.get('end',''))
        if start>end or (end-start).days>92: raise ValueError()
    except ValueError: abort(400)
    sites=scoped_sites(); selected=request.args.get('site','')
    if selected:
        if selected not in sites: abort(403)
        sites=[selected]
    employees,daily,totals=attendance_period_summary(start,end,sites)
    visa=get_attendance_visa(start,end,sites,employees,daily,totals)
    wb=Workbook(); ws=wb.active; ws.title='Présences et paie'
    ws.append(['ZÉNITH INFORMATIQUE ET BUREAUTIQUE'])
    ws.append([f'LISTE DE PRÉSENCE ET PRÉPARATION DE LA PAIE — du {start:%d/%m/%Y} au {end:%d/%m/%Y}'])
    ws.append([f'Magasin : {selected or "Tous les magasins"}'])
    ws.append([f"Visa Gérant général : {visa['signed_by_name']} — {visa['signed_at']}" if visa else 'Visa Gérant général : NON VALIDÉ'])
    headers=['Photo','Employé','Matricule','Identifiant','Magasin','Fonction','Jours présents','Retards','Sorties anticipées','Absences à justifier','Heures pointées','Salaire de base','Primes','Retenues','Avances','Net à payer']
    ws.append(headers)
    for e in employees:
        row=ws.max_row+1
        ws.append(['',e['full_name'],e.get('matricule') or '—',e['username'],e['site'],e.get('job_title') or e['role'],e['days_present'],e['late_count'],e['early_count'],e['absence_count'],e['hours'],None,None,None,None,f'=IF(COUNTA(L{row}:O{row})=0,"",L{row}+M{row}-N{row}-O{row})'])
        photo=employee_photo_bytes(e.get('profile_photo'))
        if photo:
            try:
                pic=XLImage(BytesIO(photo)); pic.width=42; pic.height=42
                ws.add_image(pic,f'A{row}'); ws.row_dimensions[row].height=36
            except Exception: pass
    last=ws.max_row
    ws.freeze_panes='B6'; ws.auto_filter.ref=f'A5:P{max(5,last)}'
    ws.sheet_view.showGridLines=False; ws.page_setup.orientation='landscape'; ws.page_setup.paperSize=ws.PAPERSIZE_A3; ws.page_setup.fitToWidth=1; ws.page_setup.fitToHeight=0; ws.sheet_properties.pageSetUpPr.fitToPage=True; ws.print_title_rows='1:5'
    for cell in ws[5]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='17365D'); cell.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
    for row in ws.iter_rows(min_row=6,max_row=last):
        for cell in row: cell.alignment=Alignment(vertical='center',wrap_text=True)
        for idx in (12,13,14,15,16): row[idx-1].number_format='#,##0.00'
    widths=[12,28,16,18,18,20,14,11,17,19,15,18,14,14,14,18]
    for i,width in enumerate(widths,1): ws.column_dimensions[get_column_letter(i)].width=width
    ws.row_dimensions[5].height=36
    for row_num in range(1,5): ws.merge_cells(start_row=row_num,start_column=1,end_row=row_num,end_column=16)
    ws['A1'].font=Font(bold=True,size=16,color='17365D'); ws['A2'].font=Font(bold=True,size=12,color='24476A'); ws['A4'].font=Font(bold=True,color='16734A' if visa else 'A33A3A')
    detail=wb.create_sheet('Détail quotidien'); detail.append(['Date','Employé','Magasin','Statut','Justification'])
    for d in daily: detail.append([d['date'],d['employee'],d['site'],d['status'],d.get('reason','')])
    for cell in detail[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='17365D')
    for col,width in {'A':14,'B':28,'C':18,'D':24,'E':55}.items(): detail.column_dimensions[col].width=width
    detail.freeze_panes='A2'; detail.auto_filter.ref=f'A1:E{max(1,detail.max_row)}'; detail.page_setup.orientation='landscape'; detail.page_setup.fitToWidth=1; detail.sheet_properties.pageSetUpPr.fitToPage=True
    cal=wb.create_sheet('Calendrier quotidien')
    period_days=[]; cursor=start
    while cursor<=end:
        period_days.append(cursor); cursor+=timedelta(days=1)
    cal.append(['Employé','Magasin']+[d.strftime('%d/%m') for d in period_days])
    if sites:
        raw_events=db().execute('SELECT user_id,site,event,scanned_at FROM attendance WHERE site IN ('+','.join('?' for _ in sites)+') AND date(scanned_at) BETWEEN ? AND ? ORDER BY scanned_at',(*sites,start.isoformat(),end.isoformat())).fetchall()
    else: raw_events=[]
    event_map={}
    for ev in raw_events: event_map.setdefault((ev['user_id'],ev['site'],ev['scanned_at'][:10]),[]).append(ev)
    for e in employees:
        vals=[e['full_name'],e['site']]
        for day in period_days:
            evs=event_map.get((e['id'],e['site'],day.isoformat()),[])
            arr=[x['scanned_at'][11:16] for x in evs if x['event']=='ARRIVAL']; dep=[x['scanned_at'][11:16] for x in evs if x['event']=='DEPARTURE']
            vals.append(('E '+', '.join(arr)+' | S '+', '.join(dep)) if arr or dep else '')
        cal.append(vals)
    for cell in cal[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='17365D'); cell.alignment=Alignment(text_rotation=45,wrap_text=True)
    cal.column_dimensions['A'].width=28; cal.column_dimensions['B'].width=18
    for col_idx in range(3,3+len(period_days)): cal.column_dimensions[get_column_letter(col_idx)].width=15
    cal.freeze_panes='C2'; cal.auto_filter.ref=f'A1:{get_column_letter(2+len(period_days))}{max(1,cal.max_row)}'; cal.page_setup.orientation='landscape'; cal.page_setup.fitToWidth=1; cal.page_setup.fitToHeight=0; cal.sheet_properties.pageSetUpPr.fitToPage=True
    notes=wb.create_sheet('Instructions paie')
    for row in [['Préparation de la paie'],['Les présences, retards, absences et heures sont issus du registre ZÉNITH.'],['Compléter le salaire de base, les primes, retenues et avances selon les décisions de la Direction.'],['Le net à payer est calculé par formule : salaire de base + primes - retenues - avances.'],['Ce fichier est une base de préparation et de vérification, pas un bulletin de paie légal validé.']]: notes.append(row)
    notes.column_dimensions['A'].width=115
    buff=BytesIO(); wb.save(buff); buff.seek(0)
    return send_file(buff,mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',as_attachment=True,download_name=f'fiche_presence_paie_{start:%Y%m}_{selected.replace(" ","_") if selected else "tous"}.xlsx')

@app.route('/rh/presences/export.docx')
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL')
def attendance_export_word():
    try:
        start=date.fromisoformat(request.args.get('start','')); end=date.fromisoformat(request.args.get('end',''))
        if start>end or (end-start).days>92: raise ValueError()
    except ValueError: abort(400)
    sites=scoped_sites(); selected=request.args.get('site','')
    if selected:
        if selected not in sites: abort(403)
        sites=[selected]
    employees,daily,totals=attendance_period_summary(start,end,sites)
    visa=get_attendance_visa(start,end,sites,employees,daily,totals)
    from docx import Document
    from docx.shared import Cm,Pt,RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
    doc=Document(); section=doc.sections[0]; section.orientation=WD_ORIENT.LANDSCAPE; section.page_width=Cm(42); section.page_height=Cm(29.7)
    section.left_margin=Cm(1.1); section.right_margin=Cm(1.1); section.top_margin=Cm(1.1); section.bottom_margin=Cm(1.1)
    header=section.header.paragraphs[0]; header.alignment=WD_ALIGN_PARAGRAPH.RIGHT; rr=header.add_run('ZÉNITH GESTION  •  DOCUMENT INTERNE CONFIDENTIEL'); rr.font.size=Pt(8); rr.font.color.rgb=RGBColor(100,115,130)
    title=doc.add_paragraph(); title.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=title.add_run('ZÉNITH INFORMATIQUE ET BUREAUTIQUE'); r.bold=True; r.font.size=Pt(19); r.font.color.rgb=RGBColor(23,54,93)
    sub=doc.add_paragraph(); sub.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=sub.add_run('ÉTAT DES PRÉSENCES & PRÉPARATION DE LA PAIE'); r.bold=True; r.font.size=Pt(14); r.font.color.rgb=RGBColor(36,71,106)
    meta=doc.add_paragraph(f'Période : {start:%d/%m/%Y} au {end:%d/%m/%Y}     •     Périmètre : {selected or "Tous les magasins"}     •     Édité le : {datetime.now():%d/%m/%Y %H:%M}')
    meta.alignment=WD_ALIGN_PARAGRAPH.CENTER
    summary=doc.add_paragraph(f"Jours avec arrivée : {totals['days_present']}   |   Retards : {totals['late_count']}   |   Sorties anticipées : {totals['early_count']}   |   Absences à justifier : {totals['absence_count']}   |   Heures complètes : {totals['hours']:.2f} h")
    summary.alignment=WD_ALIGN_PARAGRAPH.CENTER
    table=doc.add_table(rows=1,cols=16); table.style='Table Grid'; table.alignment=WD_TABLE_ALIGNMENT.CENTER; table.autofit=False
    column_widths=[Cm(1.8),Cm(2.3),Cm(3.6),Cm(2.5),Cm(3.0),Cm(1.4),Cm(1.4),Cm(2.4),Cm(1.6),Cm(1.5),Cm(2.4),Cm(1.9),Cm(1.9),Cm(1.9),Cm(2.4),Cm(3.4)]
    headers=['Photo','Matricule','Employé','Magasin','Fonction','Jours','Retards','Sorties anticipées','Absences','Heures','Salaire base','Primes','Retenues','Avances','Net à payer','Visa / observation']
    for cell,value,width in zip(table.rows[0].cells,headers,column_widths):
        cell.width=width; cell.text=value; cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for run in cell.paragraphs[0].runs: run.bold=True; run.font.size=Pt(8); run.font.color.rgb=RGBColor(255,255,255)
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        shd=OxmlElement('w:shd'); shd.set(qn('w:fill'),'17365D'); cell._tc.get_or_add_tcPr().append(shd)
    for e in employees:
        cells=table.add_row().cells
        for cell,width in zip(cells,column_widths): cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER; cell.width=width
        photo=employee_photo_bytes(e.get('profile_photo'))
        if photo:
            try: cells[0].paragraphs[0].add_run().add_picture(BytesIO(photo),width=Cm(1.25),height=Cm(1.25))
            except Exception: cells[0].text='—'
        else: cells[0].text='—'
        vals=[e.get('matricule') or '—',e['full_name'],e['site'],e.get('job_title') or e['role'],e['days_present'],e['late_count'],e['early_count'],e['absence_count'],f"{e['hours']:.2f}",'','','','','','']
        for cell,value in zip(cells[1:],vals):
            cell.text=str(value)
            for run in cell.paragraphs[0].runs: run.font.size=Pt(7.5)
    doc.add_paragraph('')
    if visa:
        sign=doc.add_paragraph(); sign.alignment=WD_ALIGN_PARAGRAPH.RIGHT
        rr=sign.add_run(f"VISA DU GÉRANT GÉNÉRAL — VALIDATION ÉLECTRONIQUE DE LA LISTE DE PRÉSENCE\n{visa['signed_by_name']}  •  {visa['signed_at']}  •  Référence : {visa['report_hash'][:16].upper()}")
        rr.bold=True; rr.font.size=Pt(10); rr.font.color.rgb=RGBColor(22,115,74)
    else:
        sign=doc.add_paragraph('VISA DU GÉRANT GÉNÉRAL : NON VALIDÉ — liste de présence non approuvée.'); sign.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    doc.add_heading('Absences et déclarations à vérifier',2)
    absence_table=doc.add_table(rows=1,cols=5); absence_table.style='Table Grid'
    for cell,value in zip(absence_table.rows[0].cells,['Date','Employé','Magasin','État','Motif']): cell.text=value
    for d in daily:
        cells=absence_table.add_row().cells
        for cell,value in zip(cells,[d['date'],d['employee'],d['site'],d['status'],d.get('reason','')]): cell.text=str(value)
    note=doc.add_paragraph('Cette fiche est une base de contrôle pour la préparation de la paie. Les montants doivent être complétés et vérifiés par les personnes habilitées avant paiement.')
    for run in note.runs: run.italic=True; run.font.size=Pt(8)
    footer=section.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
    rr=footer.add_run('ZÉNITH GESTION  •  Ressources humaines et paie  •  Document confidentiel'); rr.font.size=Pt(8); rr.font.color.rgb=RGBColor(100,115,130)
    buff=BytesIO(); doc.save(buff); buff.seek(0)
    return send_file(buff,mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',as_attachment=True,download_name=f'fiche_presence_paie_{start:%Y%m}.docx')


@app.route('/rh/presences/imprimer')
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL')
def attendance_print():
    try:
        start=date.fromisoformat(request.args.get('start','')); end=date.fromisoformat(request.args.get('end',''))
        if start>end or (end-start).days>92: raise ValueError()
    except ValueError: abort(400)
    sites=scoped_sites(); selected=request.args.get('site','')
    if selected:
        if selected not in sites: abort(403)
        sites=[selected]
    employees,daily,totals=attendance_period_summary(start,end,sites)
    visa=get_attendance_visa(start,end,sites,employees,daily,totals)
    try:
        from reportlab.lib.pagesizes import landscape,A3
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image as RLImage,KeepTogether
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
        from reportlab.lib.enums import TA_CENTER,TA_RIGHT
    except ImportError: return 'Installez reportlab avec: pip install -r requirements.txt',500
    styles=getSampleStyleSheet()
    title_style=ParagraphStyle('ZenAttendanceTitle',parent=styles['Title'],fontSize=18,textColor=colors.HexColor('#17365D'),alignment=TA_CENTER,spaceAfter=5)
    sub_style=ParagraphStyle('ZenAttendanceSub',parent=styles['Heading2'],fontSize=12,textColor=colors.HexColor('#24476A'),alignment=TA_CENTER,spaceAfter=8)
    cell=ParagraphStyle('ZenAttendanceCell',parent=styles['BodyText'],fontSize=7,leading=8)
    head=ParagraphStyle('ZenAttendanceHead',parent=cell,textColor=colors.white,fontName='Helvetica-Bold',alignment=TA_CENTER)
    buff=BytesIO(); doc=SimpleDocTemplate(buff,pagesize=landscape(A3),rightMargin=24,leftMargin=24,topMargin=26,bottomMargin=26)
    story=[Paragraph('ZÉNITH INFORMATIQUE ET BUREAUTIQUE',title_style),Paragraph('ÉTAT DES PRÉSENCES & PRÉPARATION DE LA PAIE',sub_style),Paragraph(f'Période : {start:%d/%m/%Y} au {end:%d/%m/%Y}  •  Périmètre : {selected or "Tous les magasins"}  •  Édité le : {datetime.now():%d/%m/%Y %H:%M}',styles['Normal']),Spacer(1,7),Paragraph(f"Jours avec arrivée : {totals['days_present']}  |  Retards : {totals['late_count']}  |  Sorties anticipées : {totals['early_count']}  |  Absences à justifier : {totals['absence_count']}  |  Heures complètes : {totals['hours']:.2f} h",styles['Normal']),Spacer(1,10)]
    headers=['Photo','Matricule','Employé','Magasin','Fonction','Jours','Retards','Sorties anticipées','Absences','Heures','Salaire base','Primes','Retenues','Avances','Net à payer','Visa / observation']
    data=[[Paragraph(h,head) for h in headers]]
    for e in employees:
        photo=employee_photo_bytes(e.get('profile_photo'))
        if photo:
            try: pic=RLImage(BytesIO(photo),width=34,height=34); pic.hAlign='CENTER'
            except Exception: pic=Paragraph('—',cell)
        else: pic=Paragraph('—',cell)
        vals=[e.get('matricule') or '—',e['full_name'],e['site'],e.get('job_title') or e['role'],str(e['days_present']),str(e['late_count']),str(e['early_count']),str(e['absence_count']),f"{e['hours']:.2f}",'','','','','','']
        data.append([pic]+[Paragraph(str(v).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;'),cell) for v in vals])
    widths=[52,70,134,79,98,41,41,62,50,50,70,52,58,52,70,94]
    table=Table(data,repeatRows=1,colWidths=widths)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#17365D')),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#CAD4DF')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F2F5F8')]),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(0,0),(0,-1),'CENTER'),('FONTSIZE',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story.append(table); story.append(Spacer(1,14))
    if visa:
        visa_text=f"VISA DU GÉRANT GÉNÉRAL — VALIDATION ÉLECTRONIQUE DE LA LISTE DE PRÉSENCE : {visa['signed_by_name']} • {visa['signed_at']} • Réf. {visa['report_hash'][:16].upper()}"
        story.append(Paragraph(visa_text,ParagraphStyle('VisaOk',parent=styles['Normal'],textColor=colors.HexColor('#16734A'),fontName='Helvetica-Bold',alignment=TA_RIGHT)))
    else:
        story.append(Paragraph('VISA DU GÉRANT GÉNÉRAL : NON VALIDÉ — liste de présence non approuvée.',ParagraphStyle('VisaPending',parent=styles['Normal'],textColor=colors.HexColor('#A33A3A'),fontName='Helvetica-Bold',alignment=TA_RIGHT)))
    story.extend([Spacer(1,12),Paragraph('ABSENCES ET DÉCLARATIONS À VÉRIFIER',styles['Heading2'])])
    abs_data=[[Paragraph(x,head) for x in ['Date','Employé','Magasin','État','Motif']]]
    for d in daily:
        abs_data.append([Paragraph(str(v).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;'),cell) for v in [d['date'],d['employee'],d['site'],d['status'],d.get('reason','')]])
    at=Table(abs_data,repeatRows=1,colWidths=[65,140,90,90,360]); at.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#17365D')),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#CAD4DF')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F2F5F8')]),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('FONTSIZE',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)])); story.append(at)
    story.append(Spacer(1,8)); story.append(Paragraph('Document interne confidentiel. Cette fiche prépare le contrôle de la paie ; les montants doivent être complétés et vérifiés avant paiement.',styles['Italic']))
    doc.build(story); buff.seek(0)
    return send_file(buff,mimetype='application/pdf',as_attachment=True,download_name=f'fiche_presence_paie_{start:%Y%m}.pdf')

@app.route('/pointage')
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING','GERANT','MAGASINIER','CAISSIER')
def attendance():
    sites=scoped_sites()
    if not sites:
        rows=[]
    else:
        params=list(sites)
        rows=db().execute('SELECT a.*,u.full_name,u.username,actor.full_name recorder_name FROM attendance a JOIN users u ON u.id=a.user_id LEFT JOIN users actor ON actor.id=a.recorded_by WHERE a.site IN ('+','.join('?' for _ in sites)+') ORDER BY a.id DESC LIMIT 500',params).fetchall()
    employees=db().execute('SELECT id,full_name,username,site FROM users WHERE active=1 ORDER BY full_name').fetchall() if g.user['role']=='TECHNICIEN' else []
    today=date.today().isoformat()
    summary=db().execute("SELECT site,COUNT(DISTINCT user_id) people,SUM(CASE WHEN event='ARRIVAL' THEN 1 ELSE 0 END) arrivals,SUM(CASE WHEN event='DEPARTURE' THEN 1 ELSE 0 END) departures FROM attendance WHERE date(scanned_at)=? AND site IN ("+','.join('?' for _ in sites)+") GROUP BY site",(today,*sites)).fetchall() if sites else []
    return render_template('attendance.html', rows=rows, sites=sites, employees=employees, summary=summary, today=today)


def attendance_public_base():
    configured=public_base_url()
    return configured or request.url_root.rstrip('/')

@app.route('/pointage/scanner')
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','GERANT')
def attendance_scanner():
    return render_template('attendance_scanner.html')


@app.route('/api/pointage/qr-employe', methods=['POST'])
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','GERANT')
def attendance_employee_qr_scan():
    token=str(request.form.get('token','')).strip()
    if not token or len(token)>160:
        return jsonify(ok=False,error='QR personnel invalide.'),400
    digest=hashlib.sha256(token.encode()).hexdigest()
    employee=db().execute('''SELECT q.user_id,q.token_hash,u.full_name,u.username,u.site,u.active,u.matricule,u.job_title
        FROM employee_qr q JOIN users u ON u.id=q.user_id
        WHERE q.token_hash=? AND q.active=1''',(digest,)).fetchone()
    if not employee or not employee['active']:
        return jsonify(ok=False,error='QR révoqué, inconnu ou compte désactivé.'),403
    site=employee['site'] or ''
    if site not in SITES:
        return jsonify(ok=False,error='Cet employé doit être affecté à un magasin avant le pointage.'),409
    if g.user['role']=='GERANT' and site!=g.user['site']:
        abort(403)
    now_dt=datetime.now(); now=now_dt.isoformat(timespec='seconds')
    prior=db().execute('''SELECT event,scanned_at FROM attendance
        WHERE user_id=? AND site=? AND date(scanned_at)=? ORDER BY scanned_at DESC,id DESC LIMIT 1''',
        (employee['user_id'],site,now_dt.date().isoformat())).fetchone()
    # Avoid a second accidental scan being interpreted as the opposite event.
    if prior:
        try: elapsed=(now_dt-datetime.fromisoformat(prior['scanned_at'])).total_seconds()
        except ValueError: elapsed=9999
        if elapsed<90:
            return jsonify(ok=False,error='QR déjà lu récemment. Attendez 90 secondes avant un nouveau pointage.',employee=employee['full_name']),409
    event='DEPARTURE' if prior and prior['event']=='ARRIVAL' else 'ARRIVAL'
    device=(request.headers.get('User-Agent','Responsable')[:120])
    event_digest=hashlib.sha256((digest+'|'+str(g.user['id'])+'|'+event+'|'+now).encode()).hexdigest()
    cur=db().execute('''INSERT INTO attendance(user_id,site,event,scanned_at,qr_token_hash,device_label,source,recorded_by,reason)
        VALUES(?,?,?,?,?,?,?,?,?)''',(employee['user_id'],site,event,now,event_digest,device,'MANAGER_QR',g.user['id'],''))
    db().commit()
    log('ATTENDANCE_MANAGER_QR_'+event,'attendance',cur.lastrowid,{'employee_id':employee['user_id'],'site':site,'scanner_id':g.user['id'],'time':now})
    return jsonify(ok=True,message=('Arrivée' if event=='ARRIVAL' else 'Départ')+' enregistrée.',employee=employee['full_name'],matricule=employee['matricule'] or '',job_title=employee['job_title'] or '',event=event,time=now,site=site,recorded_by=g.user['full_name'])

@app.route('/pointage/qr/<path:site>')
@roles('TECHNICIEN')
def attendance_qr(site):
    if site not in SITES: abort(404)
    flash('Les anciens QR communs de magasin sont remplacés par les badges QR individuels du personnel.')
    return redirect(url_for('employee_directory'))

@app.route('/pointage/qr/<path:site>/image')
@roles('TECHNICIEN')
def attendance_qr_image(site):
    if site not in SITES: abort(404)
    abort(410,description='Les QR communs de magasin ne sont plus utilisés. Émettez un badge QR individuel depuis l’annuaire du personnel.')

@app.route('/pointage/scan/<path:site>', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING','GERANT','MAGASINIER','CAISSIER')
def attendance_scan_page(site):
    if site not in SITES: abort(404)
    abort(410,description='Le pointage par QR commun et validation individuelle est remplacé par le scan du badge personnel par un responsable.')

@app.route('/pointage/hors-ligne')
@roles('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','GERANT')
def offline_attendance_page():
    site=request.args.get('site') or g.user['site'] or ''
    if site not in scoped_sites(): abort(403)
    today=date.today().isoformat()
    prior=db().execute('SELECT event,scanned_at FROM attendance WHERE user_id=? AND site=? AND date(scanned_at)=? ORDER BY scanned_at DESC,id DESC LIMIT 1',(g.user['id'],site,today)).fetchone()
    now=datetime.now(); expiry=(now+timedelta(days=7)).isoformat(timespec='seconds')
    raw=secrets.token_urlsafe(40); digest=hashlib.sha256(raw.encode()).hexdigest()
    db().execute('DELETE FROM offline_attendance_tokens WHERE expires_at<?',(now.isoformat(timespec='seconds'),))
    db().execute('INSERT INTO offline_attendance_tokens(user_id,site,token_hash,expires_at,created_at) VALUES(?,?,?,?,?)',(g.user['id'],site,digest,expiry,now.isoformat(timespec='seconds'))); db().commit()
    return render_template('offline_attendance.html',site=site,offline_token=raw,offline_expires=expiry,prior=prior)

@app.route('/api/pointage/synchroniser', methods=['POST'])
def sync_offline_attendance():
    data=request.get_json(silent=True) or {}
    token=str(data.get('token','')); events=data.get('events',[])
    if not token or not isinstance(events,list) or not events or len(events)>100: return jsonify(ok=False,error='Lot de pointages invalide.'),400
    digest=hashlib.sha256(token.encode()).hexdigest(); now=datetime.now().isoformat(timespec='seconds')
    credential=db().execute('SELECT t.*,u.active,u.site user_site,u.role user_role FROM offline_attendance_tokens t JOIN users u ON u.id=t.user_id WHERE t.token_hash=? AND t.revoked_at IS NULL AND t.expires_at>?',(digest,now)).fetchone()
    if not credential or not credential['active']: return jsonify(ok=False,error='Autorisation hors connexion expirée ou révoquée. Reconnectez-vous.'),403
    if credential['user_site'] and credential['user_site']!=credential['site']: return jsonify(ok=False,error='Affectation du point de vente modifiée.'),403
    if not credential['user_site'] and credential['user_role'] not in ('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING'): return jsonify(ok=False,error='Affectation de pointage non autorisée.'),403
    accepted=[]; rejected=[]
    for item in events:
        try:
            if not isinstance(item,dict): raise ValueError('Événement mal formé.')
            event=item.get('event'); stamp=datetime.fromisoformat(str(item.get('scanned_at','')).replace('Z','+00:00')).replace(tzinfo=None)
            if event not in ('ARRIVAL','DEPARTURE') or stamp>datetime.now()+timedelta(minutes=10) or stamp<datetime.now()-timedelta(days=7): raise ValueError('Événement ou date invalide.')
            stamp_text=stamp.isoformat(timespec='seconds')
            prior=db().execute('SELECT event FROM attendance WHERE user_id=? AND site=? AND date(scanned_at)=date(?) ORDER BY scanned_at DESC,id DESC LIMIT 1',(credential['user_id'],credential['site'],stamp_text)).fetchone()
            if event=='ARRIVAL' and prior and prior['event']=='ARRIVAL': raise ValueError('Arrivée déjà enregistrée pour cette journée.')
            if event=='DEPARTURE' and (not prior or prior['event']!='ARRIVAL'): raise ValueError('Départ sans arrivée préalable.')
            digest_event=hashlib.sha256((token+'|'+event+'|'+stamp_text).encode()).hexdigest()
            db().execute('INSERT INTO attendance(user_id,site,event,scanned_at,qr_token_hash,device_label,source,recorded_by,reason) VALUES(?,?,?,?,?,?,?,?,?)',(credential['user_id'],credential['site'],event,stamp_text,digest_event,'Application hors connexion','OFFLINE_SYNC',credential['user_id'],'Heure déclarée par l’appareil puis synchronisée; à contrôler.'))
            accepted.append({'event':event,'scanned_at':stamp_text})
        except (ValueError,TypeError,sqlite3.IntegrityError) as exc:
            rejected.append({'event':item.get('event','?') if isinstance(item,dict) else '?','error':str(exc)})
    db().commit()
    if accepted: log('OFFLINE_ATTENDANCE_SYNC','attendance',None,{'user_id':credential['user_id'],'site':credential['site'],'accepted':len(accepted),'rejected':len(rejected)})
    return jsonify(ok=True,accepted=accepted,rejected=rejected,site=credential['site'])

@app.route('/pointage/manuel', methods=['POST'])
@roles('TECHNICIEN')
def attendance_manual():
    user_id=request.form.get('user_id',''); site=request.form.get('site',''); event=request.form.get('event',''); reason=request.form.get('reason','').strip()
    try:
        if site not in SITES or event not in ('ARRIVAL','DEPARTURE') or not reason or len(reason)<10:
            raise ValueError('Sélectionnez un employé, un magasin, un événement et une justification détaillée (10 caractères minimum).')
        employee=db().execute('SELECT id,full_name,site,active FROM users WHERE id=?',(user_id,)).fetchone()
        if not employee or not employee['active']: raise ValueError('Employé introuvable ou compte désactivé.')
        if employee['site'] and employee['site']!=site: raise ValueError('Le magasin choisi ne correspond pas à l’affectation de cet employé.')
        raw_time=request.form.get('scanned_at','').strip()
        when=datetime.strptime(raw_time,'%Y-%m-%dT%H:%M') if raw_time else datetime.now()
        now=datetime.now()
        if when>now or when < now-timedelta(days=7): raise ValueError('La date doit être passée et ne peut pas remonter à plus de 7 jours.')
        prior=db().execute('SELECT event FROM attendance WHERE user_id=? AND site=? AND date(scanned_at)=date(?) ORDER BY id DESC LIMIT 1',(employee['id'],site,when.isoformat())).fetchone()
        if event=='ARRIVAL' and prior and prior['event']=='ARRIVAL': raise ValueError('Une arrivée est déjà enregistrée pour cette journée.')
        if event=='DEPARTURE' and (not prior or prior['event']!='ARRIVAL'): raise ValueError('Impossible d’enregistrer un départ sans arrivée préalable.')
        timestamp=when.isoformat(timespec='seconds')
        digest=hashlib.sha256(('MANUAL|'+str(g.user['id'])+'|'+str(employee['id'])+'|'+timestamp).encode()).hexdigest()
        cur=db().execute('INSERT INTO attendance(user_id,site,event,scanned_at,qr_token_hash,device_label,source,recorded_by,reason) VALUES(?,?,?,?,?,?,?,?,?)',(employee['id'],site,event,timestamp,digest,'Saisie manuelle','MANUAL',g.user['id'],reason))
        db().commit(); log('ATTENDANCE_MANUAL_'+event,'attendance',cur.lastrowid,{'employee_id':employee['id'],'site':site,'time':timestamp,'reason':reason})
        flash('Pointage manuel enregistré et inscrit au journal d’audit.')
    except (ValueError,sqlite3.IntegrityError) as exc:
        db().rollback(); flash(str(exc) or 'Pointage manuel impossible.')
    return redirect(url_for('attendance'))

@app.route('/qr/<int:user_id>', methods=['POST'])
@roles('TECHNICIEN')
def issue_qr(user_id):
    user=db().execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
    if not user: abort(404)
    if not user['active']: abort(409,description='Impossible d’émettre un QR pour un compte inactif.')
    if not user['site'] or user['site'] not in SITES: abort(409,description='Affectez d’abord cet employé à un magasin.')
    token=secrets.token_urlsafe(32); digest=hashlib.sha256(token.encode()).hexdigest()
    now=datetime.now().isoformat(timespec='seconds')
    db().execute('UPDATE employee_qr SET active=0,revoked_at=? WHERE user_id=? AND active=1',(now,user_id))
    db().execute('INSERT INTO employee_qr(user_id,token_hash,issued_at) VALUES(?,?,?)',(user_id,digest,now)); db().commit(); log('ISSUE_QR','user',user_id,{'site':user['site']})
    try:
        import qrcode
        from base64 import b64encode
        qr=qrcode.make(token); image=BytesIO(); qr.save(image,format='PNG')
        qr_data_uri='data:image/png;base64,'+b64encode(image.getvalue()).decode('ascii')
    except ImportError:
        abort(503,description='Le module QR est indisponible. Installez les dépendances du projet.')
    return render_template('qr.html', user=user, token=token, qr_data_uri=qr_data_uri, issued_at=now)

@app.route('/scan', methods=['POST'])
@login_required
def scan():
    abort(410,description='Ancien pointage QR retiré. Utilisez le scanner responsable des badges individuels.')

@app.route('/articles', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER','IGF')
def products():
    if request.method == 'POST':
        if g.user['role'] not in ('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','IGF'): abort(403)
        try:
            sku=request.form['sku'].strip().upper(); name=request.form['name'].strip(); barcode=request.form.get('barcode','').strip()
            purchase=float(request.form.get('purchase_price') or 0); sale=float(request.form.get('sale_price') or 0)
            if not sku or not name or purchase < 0 or sale < 0: raise ValueError()
            cur=db().execute('INSERT INTO products(sku,name,category,unit,purchase_price,sale_price,currency,created_at,barcode) VALUES(?,?,?,?,?,?,?,?,?)',
                (sku,name,request.form.get('category',''),request.form.get('unit','pièce'),purchase,sale,request.form.get('currency','USD'),datetime.now().isoformat(timespec='seconds'),barcode))
            now_stock=datetime.now().isoformat(timespec='seconds')
            db().executemany('INSERT OR IGNORE INTO site_stock(product_id,site,quantity,updated_at) VALUES(?,?,0,?)',[(cur.lastrowid,site,now_stock) for site in SITES])
            db().commit(); log('CREATE_PRODUCT','product',None,{'sku':sku,'name':name,'barcode':barcode}); flash('Article créé dans le catalogue.')
        except Exception:
            db().rollback(); flash('Création impossible : référence déjà utilisée ou données invalides.')
    q=request.args.get('q','').strip()
    category=request.args.get('category','').strip()
    where=['active=1']; params=[]
    if q:
        where.append('(sku LIKE ? OR name LIKE ? OR category LIKE ? OR barcode LIKE ?)'); params.extend([f'%{q}%']*4)
    if category:
        where.append('category=?'); params.append(category)
    rows=db().execute('SELECT * FROM products WHERE '+' AND '.join(where)+' ORDER BY category,name',params).fetchall()
    categories=db().execute("SELECT DISTINCT category FROM products WHERE active=1 AND category IS NOT NULL AND category<>'' ORDER BY category").fetchall()
    return render_template('products.html', rows=rows, categories=categories, q=q, selected_category=category, can_create=g.user['role'] in ('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','IGF'))


@app.route('/api/articles/code/<path:barcode>')
@login_required
def product_by_barcode(barcode):
    row=db().execute('SELECT id,sku,name,category,unit,purchase_price,sale_price,currency,barcode FROM products WHERE (barcode=? OR sku=?) AND active=1',(barcode.strip(),barcode.strip().upper())).fetchone()
    if not row: return jsonify(ok=False,error='Code-barres non enregistré dans le catalogue'),404
    return jsonify(ok=True,product=dict(row))

@app.route('/stocks')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER','IGF')
def stocks():
    sites=scoped_sites(); params=list(sites)
    q=request.args.get('q','').strip()
    sql='SELECT p.id,p.sku,p.name,p.unit,p.currency,s.site,COALESCE(s.quantity,0) quantity FROM products p LEFT JOIN site_stock s ON s.product_id=p.id AND s.site IN ('+','.join('?' for _ in sites)+') WHERE p.active=1'
    if q:
        sql+=' AND (p.sku LIKE ? OR p.name LIKE ?)'; params += [f'%{q}%',f'%{q}%']
    rows=db().execute(sql+' ORDER BY p.category,p.name,s.site',params).fetchall()
    return render_template('stocks.html', rows=rows, sites=sites, q=q)


@app.route('/stocks/entree', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','IGF')
def stock_receipt():
    if request.method == 'POST':
        site=request.form.get('site'); product_id=request.form.get('product_id')
        if site not in scoped_sites(): abort(403)
        try:
            qty=float(request.form.get('quantity') or 0)
            product=db().execute('SELECT * FROM products WHERE id=? AND active=1',(product_id,)).fetchone()
            if not product or qty <= 0: raise ValueError()
            now=datetime.now().isoformat(timespec='seconds')
            db().execute('INSERT INTO site_stock(product_id,site,quantity,updated_at) VALUES(?,?,?,?) ON CONFLICT(product_id,site) DO UPDATE SET quantity=quantity+excluded.quantity,updated_at=excluded.updated_at',(product['id'],site,qty,now))
            db().execute('INSERT INTO stock_movements(product_id,site,movement_type,quantity,reference,note,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(product['id'],site,'RECEIPT',qty,request.form.get('reference',''),request.form.get('note',''),g.user['id'],now))
            db().commit(); log('STOCK_RECEIPT','product',product['id'],{'site':site,'quantity':qty}); flash('Entrée de stock enregistrée.')
        except Exception:
            db().rollback(); flash('Entrée refusée : vérifiez l’article et la quantité.')
        return redirect(url_for('stocks'))
    products_list=db().execute('SELECT id,sku,name,unit FROM products WHERE active=1 ORDER BY name').fetchall()
    return render_template('stock_receipt.html', products=products_list, sites=scoped_sites())


@app.route('/stocks/article/<int:product_id>', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','IGF')
def product_stock(product_id):
    product=db().execute('SELECT * FROM products WHERE id=? AND active=1',(product_id,)).fetchone()
    if not product: abort(404)
    if request.method=='POST':
        site=request.form.get('site')
        if site not in scoped_sites(): abort(403)
        movement=request.form.get('movement_type')
        reason=request.form.get('note','').strip()
        reference=request.form.get('reference','').strip()
        try:
            qty=float(request.form.get('quantity') or 0)
            if qty<=0 or movement not in ('RECEIPT','ADJUSTMENT') or not reason: raise ValueError()
            now=datetime.now().isoformat(timespec='seconds')
            row=db().execute('SELECT quantity FROM site_stock WHERE product_id=? AND site=?',(product_id,site)).fetchone()
            current=float(row['quantity']) if row else 0.0
            new_qty=current+qty if movement=='RECEIPT' else current-qty
            if new_qty<0: raise ValueError('Le stock disponible est insuffisant.')
            db().execute('INSERT INTO site_stock(product_id,site,quantity,updated_at) VALUES(?,?,?,?) ON CONFLICT(product_id,site) DO UPDATE SET quantity=excluded.quantity,updated_at=excluded.updated_at',(product_id,site,new_qty,now))
            signed=qty if movement=='RECEIPT' else -qty
            db().execute('INSERT INTO stock_movements(product_id,site,movement_type,quantity,reference,note,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(product_id,site,movement,signed,reference,reason,g.user['id'],now))
            db().commit(); log('STOCK_'+movement, 'product',product_id,{'site':site,'quantity':signed,'reference':reference,'reason':reason})
            flash('Mouvement enregistré. Le stock du magasin a été actualisé.')
        except (ValueError,TypeError) as exc:
            db().rollback(); flash(str(exc) or 'Mouvement refusé : quantité ou motif invalide.')
        return redirect(url_for('product_stock',product_id=product_id))
    stocks_rows=db().execute('SELECT site,quantity FROM site_stock WHERE product_id=? AND site IN ('+','.join('?' for _ in scoped_sites())+') ORDER BY site',[product_id]+scoped_sites()).fetchall()
    history=db().execute('SELECT sm.*,u.full_name FROM stock_movements sm LEFT JOIN users u ON u.id=sm.actor_id WHERE sm.product_id=? AND sm.site IN ('+','.join('?' for _ in scoped_sites())+') ORDER BY sm.id DESC LIMIT 50',[product_id]+scoped_sites()).fetchall()
    return render_template('product_stock.html',product=product,stocks=stocks_rows,history=history,sites=scoped_sites())


@app.route('/inventaires', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','IGF')
def inventories():
    sites = scoped_sites()
    if request.method == 'POST':
        site = (request.form.get('site') or '').strip()
        period = (request.form.get('period') or '').strip()
        note = (request.form.get('note') or '').strip()
        if site not in sites:
            abort(403)
        try:
            datetime.strptime(period, '%Y-%m')
            now = datetime.now().isoformat(timespec='seconds')
            cur = db().execute(
                "INSERT INTO inventory_sessions(site,period,status,note,created_by,created_at) VALUES(?,?,'OPEN',?,?,?)",
                (site, period, note, g.user['id'], now)
            )
            db().commit()
            log('INVENTORY_OPEN', 'inventory_session', cur.lastrowid, {'site': site, 'period': period})
            flash('Session d’inventaire ouverte.')
        except sqlite3.IntegrityError:
            db().rollback()
            flash('Un inventaire existe déjà pour ce magasin et ce mois.')
        except (ValueError, TypeError):
            db().rollback()
            flash('Période invalide. Sélectionnez un mois valide.')
        return redirect(url_for('inventories'))

    if sites:
        marks = ','.join('?' for _ in sites)
        rows = db().execute(
            f'''SELECT s.*, COUNT(c.id) AS counted, u.full_name AS creator
                FROM inventory_sessions s
                LEFT JOIN inventory_counts c ON c.session_id=s.id
                LEFT JOIN users u ON u.id=s.created_by
                WHERE s.site IN ({marks})
                GROUP BY s.id
                ORDER BY s.period DESC, s.site
                LIMIT 120''', sites
        ).fetchall()
    else:
        rows = []
    return render_template('inventories.html', rows=rows, sites=sites,
                           period=date.today().strftime('%Y-%m'))


@app.route('/inventaires/<int:session_id>', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','IGF')
def inventory_detail(session_id):
    inv = db().execute('SELECT * FROM inventory_sessions WHERE id=?', (session_id,)).fetchone()
    if not inv or inv['site'] not in scoped_sites():
        abort(404)

    if request.method == 'POST':
        if inv['status'] != 'OPEN':
            flash('Cet inventaire est déjà validé et ne peut plus être modifié.')
            return redirect(url_for('inventory_detail', session_id=session_id))

        action = (request.form.get('action') or 'count').strip()
        now = datetime.now().isoformat(timespec='seconds')
        if action == 'validate':
            if g.user['role'] not in ('TECHNICIEN','DIRECTION','GERANT_GENERAL'):
                abort(403)
            cur = db().execute(
                "UPDATE inventory_sessions SET status='VALIDATED', validated_by=?, validated_at=? WHERE id=? AND status='OPEN'",
                (g.user['id'], now, session_id)
            )
            db().commit()
            if cur.rowcount:
                log('INVENTORY_VALIDATE', 'inventory_session', session_id, {'site': inv['site'], 'period': inv['period']})
                flash('Inventaire validé. Les écarts sont figés ; le stock n’a pas été modifié automatiquement.')
            else:
                flash('Cette session a déjà été validée.')
            return redirect(url_for('inventory_detail', session_id=session_id))

        if not can_permission('stock'):
            abort(403)
        try:
            product_id = int(request.form.get('product_id') or 0)
            counted = float(request.form.get('counted') or '')
            note = (request.form.get('note') or '').strip()
            if not math.isfinite(counted) or counted < 0:
                raise ValueError('La quantité comptée doit être un nombre fini positif ou égal à zéro.')
            product = db().execute('SELECT id FROM products WHERE id=? AND active=1', (product_id,)).fetchone()
            if not product:
                raise ValueError('Article introuvable ou désactivé.')
            existing = db().execute(
                'SELECT id FROM inventory_counts WHERE session_id=? AND product_id=?',
                (session_id, product_id)
            ).fetchone()
            if existing:
                db().execute(
                    'UPDATE inventory_counts SET counted=?,note=?,counted_by=?,counted_at=? WHERE id=?',
                    (counted, note, g.user['id'], now, existing['id'])
                )
            else:
                theoretical = get_stock(product_id, inv['site'])
                db().execute(
                    'INSERT INTO inventory_counts(session_id,product_id,theoretical,counted,note,counted_by,counted_at) VALUES(?,?,?,?,?,?,?)',
                    (session_id, product_id, theoretical, counted, note, g.user['id'], now)
                )
            db().commit()
            log('INVENTORY_COUNT', 'inventory_session', session_id,
                {'product_id': product_id, 'counted': counted, 'site': inv['site']})
            flash('Comptage enregistré. Le stock théorique reste inchangé.')
        except (ValueError, TypeError, sqlite3.IntegrityError) as exc:
            db().rollback()
            flash(str(exc) or 'Comptage refusé : vérifiez l’article et la quantité.')
        return redirect(url_for('inventory_detail', session_id=session_id))

    counts = db().execute(
        '''SELECT c.*, p.sku, p.name, p.unit, u.full_name AS counter
           FROM inventory_counts c
           JOIN products p ON p.id=c.product_id
           LEFT JOIN users u ON u.id=c.counted_by
           WHERE c.session_id=? ORDER BY p.name''', (session_id,)
    ).fetchall()
    products_list = db().execute(
        'SELECT id,sku,name,unit,barcode FROM products WHERE active=1 ORDER BY name'
    ).fetchall() if inv['status'] == 'OPEN' else []
    return render_template(
        'inventory_detail.html', inv=inv, counts=counts, products=products_list,
        can_validate=g.user['role'] in ('TECHNICIEN','DIRECTION','GERANT_GENERAL')
    )


@app.route('/inventaires/<int:session_id>/export/<fmt>')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','IGF')
def inventory_export(session_id,fmt):
    if fmt not in ('pdf','xlsx','docx'): abort(404)
    inv=db().execute('SELECT * FROM inventory_sessions WHERE id=?',(session_id,)).fetchone()
    if not inv or inv['site'] not in scoped_sites(): abort(404)
    counts=db().execute('SELECT p.sku,p.name,p.unit,c.theoretical,c.counted,(c.counted-c.theoretical) difference,c.note FROM inventory_counts c JOIN products p ON p.id=c.product_id WHERE c.session_id=? ORDER BY p.name',(session_id,)).fetchall()
    headers=['Référence','Article','Unité','Théorique','Compté','Écart','Observation']
    rows=[(r['sku'],r['name'],r['unit'],r['theoretical'],r['counted'],r['difference'],r['note'] or '') for r in counts]
    filename=f"inventaire_{inv['site'].replace(' ','_')}_{inv['period']}"
    if fmt=='xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        wb=Workbook(); ws=wb.active; ws.title='Inventaire'; ws.append(['ZÉNITH GESTION']); ws.append([f"Inventaire {inv['site']} — {inv['period']} — {inv['status']}"]); ws.append(headers)
        for row in rows: ws.append(list(row))
        for cell in ws[3]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='17365D'); cell.alignment=Alignment(wrap_text=True)
        ws.freeze_panes='A4'; ws.auto_filter.ref=ws.dimensions; ws.sheet_view.showGridLines=False
        for col,width in {'A':18,'B':42,'C':14,'D':16,'E':16,'F':16,'G':48}.items(): ws.column_dimensions[col].width=width
        buff=BytesIO(); wb.save(buff); buff.seek(0); return send_file(buff,as_attachment=True,download_name=filename+'.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    if fmt=='docx':
        from docx import Document
        doc=Document(); doc.add_heading('ZÉNITH INFORMATIQUE ET BUREAUTIQUE',0); doc.add_heading('Rapport d’inventaire physique',1); doc.add_paragraph(f"Point de vente : {inv['site']} | Période : {inv['period']} | Statut : {inv['status']}")
        table=doc.add_table(rows=1,cols=len(headers)); table.style='Table Grid'
        for cell,value in zip(table.rows[0].cells,headers): cell.text=value
        for row in rows:
            cells=table.add_row().cells
            for cell,value in zip(cells,row): cell.text=str(value)
        doc.add_paragraph('Les écarts constatés ne modifient pas automatiquement le stock théorique.')
        buff=BytesIO(); doc.save(buff); buff.seek(0); return send_file(buff,as_attachment=True,download_name=filename+'.docx',mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    from reportlab.lib.pagesizes import landscape,A4
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from xml.sax.saxutils import escape
    buff=BytesIO(); doc=SimpleDocTemplate(buff,pagesize=landscape(A4)); styles=getSampleStyleSheet(); story=[Paragraph('ZÉNITH INFORMATIQUE ET BUREAUTIQUE',styles['Title']),Paragraph('Rapport d’inventaire physique',styles['Heading2']),Paragraph(f"Point de vente : {inv['site']} — Période : {inv['period']} — Statut : {inv['status']}",styles['Normal']),Spacer(1,12)]
    data=[headers]+[[Paragraph(escape(str(x)),styles['BodyText']) for x in row] for row in rows]
    table=Table(data,repeatRows=1)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#17365d')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.4,colors.grey),('FONTSIZE',(0,0),(-1,-1),7),('VALIGN',(0,0),(-1,-1),'TOP')])); story.extend([table,Spacer(1,10),Paragraph('Les écarts ne modifient pas automatiquement le stock théorique.',styles['Italic'])]); doc.build(story); buff.seek(0)
    return send_file(buff,as_attachment=True,download_name=filename+'.pdf',mimetype='application/pdf')

@app.route('/historiques')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','IGF','RH')
def activity_history():
    sites = scoped_sites()
    sales = movements = transfer_rows = []
    if sites:
        marks = ','.join('?' for _ in sites)
        if g.user['role'] != 'IGF':
            sales = db().execute(
                f'''SELECT i.*, u.full_name AS actor
                    FROM invoices i LEFT JOIN users u ON u.id=i.created_by
                    WHERE i.site IN ({marks})
                    ORDER BY i.id DESC LIMIT 250''', sites
            ).fetchall()
        movements = db().execute(
            f'''SELECT sm.*, p.sku, p.name AS product_name, u.full_name AS actor
                FROM stock_movements sm
                JOIN products p ON p.id=sm.product_id
                LEFT JOIN users u ON u.id=sm.actor_id
                WHERE sm.site IN ({marks})
                ORDER BY sm.id DESC LIMIT 300''', sites
        ).fetchall()
        transfer_rows = db().execute(
            f'''SELECT t.*, u.full_name AS actor
                FROM stock_transfers t LEFT JOIN users u ON u.id=t.created_by
                WHERE t.from_site IN ({marks}) OR t.to_site IN ({marks})
                ORDER BY t.id DESC LIMIT 200''', sites + sites
        ).fetchall()
    return render_template('activity_history.html', sales=sales,
                           movements=movements, transfers=transfer_rows)


@app.route('/ventes/nouvelle', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER')
def new_sale():
    if request.method == 'POST':
        site=request.form.get('site')
        if site not in scoped_sites(): abort(403)
        customer=request.form.get('customer_name','').strip()
        phone=request.form.get('customer_phone','').strip()
        if not customer or not phone: flash('Le nom et le numéro du client sont obligatoires pour alimenter le répertoire clients.'); return redirect(url_for('new_sale'))
        conn=db()
        try:
            conn.execute('BEGIN IMMEDIATE')
            product_ids=request.form.getlist('product_id[]'); quantities=request.form.getlist('quantity[]')
            requested={}
            for pid, raw_qty in zip(product_ids,quantities):
                if not pid: continue
                qty=float(raw_qty)
                if qty <= 0: raise ValueError('Quantité invalide')
                requested[pid]=requested.get(pid,0)+qty
            items=[]
            for pid, qty in requested.items():
                product=conn.execute('SELECT * FROM products WHERE id=? AND active=1',(pid,)).fetchone()
                if not product: raise ValueError('Article introuvable ou désactivé')
                stock=conn.execute('SELECT quantity FROM site_stock WHERE product_id=? AND site=?',(pid,site)).fetchone()
                available=float(stock['quantity']) if stock else 0
                if qty > available: raise ValueError(f"Stock insuffisant pour {product['name']} : disponible {available:g}")
                items.append((product,qty,qty*float(product['sale_price'])))
            if not items: raise ValueError('Aucun article')
            if len({x[0]['currency'] for x in items}) != 1: raise ValueError('Une facture ne peut contenir qu’une seule devise')
            subtotal=sum(x[2] for x in items)
            rate=float(request.form.get('tax_rate') or 0); included=request.form.get('tax_included')=='1'
            if rate < 0 or rate > 100: raise ValueError('TVA invalide')
            tax=(subtotal*rate/(100+rate)) if included and rate else (subtotal*rate/100 if rate else 0)
            total=subtotal if included else subtotal+tax
            paid=float(request.form.get('paid') or 0)
            if paid < 0 or paid > total: raise ValueError('Paiement invalide')
            inv_no=invoice_number(site); now=datetime.now().isoformat(timespec='seconds')
            customer_id=upsert_customer(conn,customer,phone,request.form.get('customer_address',''),request.form.get('customer_email',''),request.form.get('marketing_opt_in'),site)
            cur=conn.execute('INSERT INTO invoices(invoice_no,site,customer_name,customer_phone,customer_address,currency,subtotal,tax_rate,tax_included,tax_amount,total,paid,notes,created_by,created_at,customer_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (inv_no,site,customer,phone,request.form.get('customer_address',''),items[0][0]['currency'],subtotal,rate,int(included),tax,total,paid,request.form.get('notes',''),g.user['id'],now,customer_id))
            iid=cur.lastrowid
            for product,qty,line_total in items:
                conn.execute('INSERT INTO invoice_items(invoice_id,description,quantity,unit_price,line_total,unit) VALUES(?,?,?,?,?,?)',(iid,product['name'],qty,product['sale_price'],line_total,product['unit']))
                conn.execute('UPDATE site_stock SET quantity=quantity-?,updated_at=? WHERE product_id=? AND site=?',(qty,now,product['id'],site))
                conn.execute('INSERT INTO stock_movements(product_id,site,movement_type,quantity,reference,note,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(product['id'],site,'SALE',-qty,inv_no,'Sortie liée à la vente',g.user['id'],now))
            if paid > 0:
                conn.execute('INSERT INTO cash_transactions(site,invoice_id,transaction_type,amount,currency,description,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(site,iid,'SALE_PAYMENT',paid,items[0][0]['currency'],f'Encaissement {inv_no}',g.user['id'],now))
            conn.commit(); log('CREATE_SALE','invoice',iid,{'invoice_no':inv_no,'site':site,'total':total,'paid':paid,'customer_id':customer_id})
            flash('Vente validée : facture archivée, stock décrémenté et encaissement enregistré.')
            return redirect(url_for('invoice_detail',invoice_id=iid))
        except Exception as exc:
            conn.rollback(); flash(f'Vente non enregistrée : {exc}')
            return redirect(url_for('new_sale'))
    sites=scoped_sites()
    products_list=db().execute('SELECT id,sku,name,unit,sale_price,currency,category,barcode FROM products WHERE active=1 ORDER BY name').fetchall()
    stock_rows=db().execute('SELECT product_id,site,quantity FROM site_stock WHERE site IN ('+','.join('?' for _ in sites)+')',sites).fetchall()
    stock_map={site:{} for site in sites}
    for stock_row in stock_rows: stock_map[stock_row['site']][str(stock_row['product_id'])]=float(stock_row['quantity'])
    return render_template('new_sale.html', products=products_list, sites=sites, stock_map=stock_map)


@app.route('/clients')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','CAISSIER','MAGASINIER','RH','CHARGE_MARKETING')
def customers():
    q=request.args.get('q','').strip(); params=[]; where='1=1'
    sites=scoped_sites()
    site_marks=','.join('?' for _ in sites)
    where+=f' AND EXISTS (SELECT 1 FROM customer_sites cs WHERE cs.customer_id=c.id AND cs.site IN ({site_marks}))'
    params.extend(sites)
    if q: where+=' AND (c.full_name LIKE ? OR c.phone LIKE ? OR c.phone_display LIKE ?)'; params.extend([f'%{q}%']*3)
    invoice_marks=','.join('?' for _ in sites)
    sql=f"SELECT c.*,COUNT(DISTINCT i.id) invoice_count,COALESCE(SUM(CASE WHEN i.status='VALIDATED' THEN i.total ELSE 0 END),0) total_billed FROM customers c LEFT JOIN invoices i ON i.customer_id=c.id AND i.site IN ({invoice_marks}) WHERE {where} GROUP BY c.id ORDER BY c.last_seen_at DESC LIMIT 500"
    rows=db().execute(sql,sites+params).fetchall()
    return render_template('customers.html',rows=rows,q=q)


@app.route('/clients/messages/creer', methods=['POST'])
@roles('TECHNICIEN','DIRECTION','RH','CHARGE_MARKETING')
def create_manual_message_batch():
    ids=[]
    for raw in request.form.getlist('customer_ids'):
        try: ids.append(int(raw))
        except ValueError: continue
    ids=list(dict.fromkeys(ids)); message=request.form.get('message','').strip(); title=request.form.get('title','Message clients').strip() or 'Message clients'
    purpose=request.form.get('purpose','SERVICE')
    if purpose not in ('SERVICE','MARKETING') or not message or not ids:
        flash('Sélectionnez au moins un client et rédigez un message.'); return redirect(url_for('customers'))
    if purpose=='MARKETING':
        placeholders=','.join('?' for _ in ids)
        recipients=db().execute(f'SELECT id,phone FROM customers WHERE id IN ({placeholders}) AND marketing_opt_in=1 ORDER BY full_name',ids).fetchall()
    else:
        placeholders=','.join('?' for _ in ids)
        recipients=db().execute(f'SELECT id,phone FROM customers WHERE id IN ({placeholders}) ORDER BY full_name',ids).fetchall()
    if not recipients:
        flash('Aucun destinataire valide. Pour une campagne commerciale, seuls les clients ayant donné leur accord sont retenus.'); return redirect(url_for('customers'))
    now=datetime.now().isoformat(timespec='seconds')
    cur=db().execute('INSERT INTO manual_message_batches(title,message,purpose,created_by,created_at) VALUES(?,?,?,?,?)',(title,message,purpose,g.user['id'],now))
    bid=cur.lastrowid
    db().executemany('INSERT INTO manual_message_recipients(batch_id,customer_id,phone) VALUES(?,?,?)',[(bid,r['id'],r['phone']) for r in recipients])
    db().commit(); log('CREATE_MANUAL_WHATSAPP_BATCH','message_batch',bid,{'recipients':len(recipients),'purpose':purpose})
    return redirect(url_for('manual_message_batch',batch_id=bid))

@app.route('/clients/messages/<int:batch_id>', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','RH','CHARGE_MARKETING')
def manual_message_batch(batch_id):
    batch=db().execute('SELECT * FROM manual_message_batches WHERE id=?',(batch_id,)).fetchone()
    if not batch: abort(404)
    if request.method=='POST':
        rid=request.form.get('recipient_id','')
        db().execute("UPDATE manual_message_recipients SET status='PROCESSED',processed_at=? WHERE id=? AND batch_id=?",(datetime.now().isoformat(timespec='seconds'),rid,batch_id)); db().commit()
    recipients=db().execute('SELECT r.*,c.full_name FROM manual_message_recipients r JOIN customers c ON c.id=r.customer_id WHERE r.batch_id=? ORDER BY r.id',(batch_id,)).fetchall()
    pending=next((r for r in recipients if r['status']!='PROCESSED'),None)
    wa_url=('https://wa.me/'+pending['phone']+'?text='+quote(batch['message'])) if pending else ''
    return render_template('manual_message_batch.html',batch=batch,recipients=recipients,pending=pending,wa_url=wa_url)

@app.route('/clients/<int:customer_id>/revoquer-accord', methods=['POST'])
@roles('TECHNICIEN')
def revoke_customer_consent(customer_id):
    customer=db().execute('SELECT id,full_name FROM customers WHERE id=?',(customer_id,)).fetchone()
    if not customer: abort(404)
    db().execute('UPDATE customers SET marketing_opt_in=0 WHERE id=?',(customer_id,)); db().commit()
    log('REVOKE_MARKETING_CONSENT','customer',customer_id,{'name':customer['full_name']})
    flash('Accord de communication retiré. Ce client sera exclu des prochaines campagnes.')
    return redirect(url_for('customers'))


@app.route('/parametres/whatsapp')
@roles('TECHNICIEN')
def whatsapp_settings():
    flash('Aucune API WhatsApp n’est nécessaire pour les messages manuels de la V20. Utilisez le Répertoire clients.')
    return redirect(url_for('customers'))


@app.route('/parametres/whatsapp/test', methods=['POST'])
@roles('TECHNICIEN')
def whatsapp_connection_test():
    flash('Le parcours WhatsApp API est désactivé dans V20. Aucun appel à Meta n’a été effectué. Utilisez le Répertoire clients.')
    return redirect(url_for('customers'))


@app.route('/clients/campagnes', methods=['GET','POST'])
@roles('TECHNICIEN')
def campaigns():
    flash('V20 utilise la file WhatsApp manuelle sans API. Sélectionnez les clients dans le Répertoire clients.')
    return redirect(url_for('customers'))


@app.route('/clients/campagnes/<int:campaign_id>/envoyer', methods=['POST'])
@roles('TECHNICIEN')
def send_campaign(campaign_id):
    flash('L’envoi via API est désactivé dans V20. Utilisez la file WhatsApp manuelle du Répertoire clients.')
    return redirect(url_for('customers'))


@app.route('/clients/campagnes/<int:campaign_id>')
@roles('TECHNICIEN')
def campaign_detail(campaign_id):
    campaign=db().execute('SELECT * FROM campaigns WHERE id=?',(campaign_id,)).fetchone()
    if not campaign: abort(404)
    deliveries=db().execute('SELECT d.*,c.full_name FROM campaign_deliveries d JOIN customers c ON c.id=d.customer_id WHERE d.campaign_id=? ORDER BY d.id',(campaign_id,)).fetchall()
    return render_template('campaign_detail.html',campaign=campaign,deliveries=deliveries)


@app.route('/fournisseurs', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER')
def suppliers():
    if request.method == 'POST':
        if g.user['role'] != 'TECHNICIEN': abort(403)
        name = request.form.get('name','').strip()
        if not name:
            flash('Le nom du fournisseur est obligatoire.')
            return redirect(url_for('suppliers'))
        try:
            cur=db().execute('INSERT INTO suppliers(name,phone,email,address,tax_id,created_at) VALUES(?,?,?,?,?,?)',
                (name,request.form.get('phone','').strip(),request.form.get('email','').strip(),request.form.get('address','').strip(),request.form.get('tax_id','').strip(),datetime.now().isoformat(timespec='seconds')))
            db().commit(); log('CREATE_SUPPLIER','supplier',cur.lastrowid,{'name':name}); flash('Fournisseur enregistré.')
        except sqlite3.IntegrityError:
            db().rollback(); flash('Impossible d’enregistrer ce fournisseur.')
        return redirect(url_for('suppliers'))
    rows=db().execute("SELECT s.*,COUNT(p.id) purchase_count FROM suppliers s LEFT JOIN purchases p ON p.supplier_id=s.id AND p.status='RECEIVED' WHERE s.active=1 GROUP BY s.id ORDER BY s.name").fetchall()
    return render_template('suppliers.html',rows=rows,can_create=g.user['role'] in ('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','IGF'))


@app.route('/achats')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER')
def purchases():
    sites=scoped_sites(); params=list(sites)
    q=request.args.get('q','').strip()
    sql="SELECT p.*,s.name supplier_name FROM purchases p JOIN suppliers s ON s.id=p.supplier_id WHERE p.site IN ("+','.join('?' for _ in sites)+')'
    if q:
        sql+=' AND (p.purchase_no LIKE ? OR p.supplier_invoice_no LIKE ? OR s.name LIKE ?)'
        params += [f'%{q}%']*3
    rows=db().execute(sql+' ORDER BY p.id DESC LIMIT 500',params).fetchall()
    return render_template('purchases.html',rows=rows,q=q)


@app.route('/achats/nouveau', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER')
def new_purchase():
    if request.method=='POST':
        site=request.form.get('site','')
        if site not in scoped_sites(): abort(403)
        try:
            supplier_id=int(request.form.get('supplier_id') or 0)
            supplier=db().execute('SELECT id FROM suppliers WHERE id=? AND active=1',(supplier_id,)).fetchone()
            currency=request.form.get('currency','USD')
            if not supplier or currency not in ('USD','CDF'): raise ValueError('Fournisseur ou devise invalide.')
            product_ids=request.form.getlist('product_id[]'); quantities=request.form.getlist('quantity[]'); costs=request.form.getlist('unit_cost[]')
            items=[]
            if not (len(product_ids)==len(quantities)==len(costs)): raise ValueError('Lignes d’achat incomplètes.')
            for raw_id,raw_qty,raw_cost in zip(product_ids,quantities,costs):
                pid=int(raw_id); qty=float(raw_qty); cost=float(raw_cost)
                product=db().execute('SELECT * FROM products WHERE id=? AND active=1',(pid,)).fetchone()
                if not product or qty<=0 or cost<0: raise ValueError('Article, quantité ou coût invalide.')
                items.append((product,qty,cost,qty*cost))
            if not items: raise ValueError('Ajoutez au moins un article.')
            subtotal=sum(row[3] for row in items)
            conn=db(); conn.execute('BEGIN IMMEDIATE')
            now=datetime.now().isoformat(timespec='seconds'); number=purchase_number(site)
            cur=conn.execute('INSERT INTO purchases(purchase_no,supplier_id,site,supplier_invoice_no,currency,subtotal,total,notes,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(number,supplier_id,site,request.form.get('supplier_invoice_no','').strip(),currency,subtotal,subtotal,request.form.get('notes','').strip(),g.user['id'],now))
            purchase_id=cur.lastrowid
            for product,qty,cost,line_total in items:
                conn.execute('INSERT INTO purchase_items(purchase_id,product_id,description,quantity,unit_cost,line_total) VALUES(?,?,?,?,?,?)',(purchase_id,product['id'],product['name'],qty,cost,line_total))
                conn.execute('INSERT INTO site_stock(product_id,site,quantity,updated_at) VALUES(?,?,?,?) ON CONFLICT(product_id,site) DO UPDATE SET quantity=site_stock.quantity+excluded.quantity,updated_at=excluded.updated_at',(product['id'],site,qty,now))
                conn.execute('INSERT INTO stock_movements(product_id,site,movement_type,quantity,reference,note,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(product['id'],site,'RECEIPT',qty,number,'Réception achat fournisseur',g.user['id'],now))
            conn.commit(); log('RECEIVE_PURCHASE','purchase',purchase_id,{'purchase_no':number,'site':site,'total':subtotal,'currency':currency,'lines':len(items)})
            flash('Achat enregistré : facture d’achat archivée et stock augmenté dans le magasin sélectionné.')
            return redirect(url_for('purchase_detail',purchase_id=purchase_id))
        except (ValueError,TypeError,sqlite3.IntegrityError) as exc:
            db().rollback(); flash(f'Achat non enregistré : {exc}')
            return redirect(url_for('new_purchase'))
    suppliers_list=db().execute('SELECT id,name FROM suppliers WHERE active=1 ORDER BY name').fetchall()
    products_list=db().execute('SELECT id,sku,name,unit,purchase_price,currency FROM products WHERE active=1 ORDER BY name').fetchall()
    return render_template('new_purchase.html',suppliers=suppliers_list,products=products_list,sites=scoped_sites())


@app.route('/achats/<int:purchase_id>')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER')
def purchase_detail(purchase_id):
    purchase=db().execute('SELECT p.*,s.name supplier_name,s.phone supplier_phone,s.address supplier_address,u.full_name creator FROM purchases p JOIN suppliers s ON s.id=p.supplier_id JOIN users u ON u.id=p.created_by WHERE p.id=?',(purchase_id,)).fetchone()
    if not purchase or purchase['site'] not in scoped_sites(): abort(404)
    items=db().execute('SELECT * FROM purchase_items WHERE purchase_id=? ORDER BY id',(purchase_id,)).fetchall()
    payments=db().execute('SELECT sp.*,u.full_name FROM supplier_payments sp LEFT JOIN users u ON u.id=sp.actor_id WHERE sp.purchase_id=? ORDER BY sp.id DESC',(purchase_id,)).fetchall()
    balance=max(0.0,float(purchase['total'])-float(purchase['paid']))
    return render_template('purchase_detail.html',purchase=purchase,items=items,payments=payments,balance=balance)


@app.route('/achats/<int:purchase_id>/export/<fmt>')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER')
def purchase_export(purchase_id,fmt):
    if fmt not in ('pdf','xlsx','docx'): abort(404)
    purchase=db().execute('SELECT p.*,s.name supplier_name,s.phone supplier_phone,s.address supplier_address,u.full_name creator FROM purchases p JOIN suppliers s ON s.id=p.supplier_id JOIN users u ON u.id=p.created_by WHERE p.id=?',(purchase_id,)).fetchone()
    if not purchase or purchase['site'] not in scoped_sites(): abort(404)
    items=db().execute('SELECT * FROM purchase_items WHERE purchase_id=? ORDER BY id',(purchase_id,)).fetchall()
    payments=db().execute('SELECT sp.*,u.full_name FROM supplier_payments sp LEFT JOIN users u ON u.id=sp.actor_id WHERE sp.purchase_id=? ORDER BY sp.id',(purchase_id,)).fetchall()
    balance=max(0.0,float(purchase['total'])-float(purchase['paid'])); filename=purchase['purchase_no']
    if fmt=='xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        wb=Workbook(); ws=wb.active; ws.title='Fiche achat'
        ws.append(['ZÉNITH INFORMATIQUE ET BUREAUTIQUE']); ws.append(['FICHE ACHAT '+purchase['purchase_no']]); ws.append(['Fournisseur',purchase['supplier_name'],'Point de vente',purchase['site']]); ws.append(['Date',purchase['created_at'],'Facture fournisseur',purchase['supplier_invoice_no'] or '']); ws.append([]); ws.append(['Article','Quantité','Coût unitaire','Total'])
        for it in items: ws.append([it['description'],it['quantity'],it['unit_cost'],it['line_total']])
        ws.append([]); ws.append(['Total',purchase['total'],purchase['currency']]); ws.append(['Payé',purchase['paid']]); ws.append(['Solde',balance])
        for cell in ws[6]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='17365D')
        for col,width in {'A':55,'B':16,'C':20,'D':20}.items(): ws.column_dimensions[col].width=width
        ws.freeze_panes='A7'; ws.sheet_view.showGridLines=False
        buff=BytesIO(); wb.save(buff); buff.seek(0); return send_file(buff,as_attachment=True,download_name=filename+'.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    if fmt=='docx':
        from docx import Document
        doc=Document(); doc.add_heading('ZÉNITH INFORMATIQUE ET BUREAUTIQUE',0); doc.add_heading('Fiche achat '+purchase['purchase_no'],1); doc.add_paragraph(f"Fournisseur : {purchase['supplier_name']} | Point de vente : {purchase['site']}"); doc.add_paragraph(f"Date : {purchase['created_at']} | Facture fournisseur : {purchase['supplier_invoice_no'] or '—'}")
        table=doc.add_table(rows=1,cols=4); table.style='Table Grid'
        for cell,value in zip(table.rows[0].cells,['Article','Quantité','Coût unitaire','Total']): cell.text=value
        for it in items:
            cells=table.add_row().cells
            for cell,value in zip(cells,[it['description'],it['quantity'],it['unit_cost'],it['line_total']]): cell.text=str(value)
        doc.add_paragraph(f"Total : {purchase['total']:.2f} {purchase['currency']} | Payé : {purchase['paid']:.2f} | Solde : {balance:.2f}")
        if payments:
            doc.add_heading('Historique des paiements',2); t=doc.add_table(rows=1,cols=4); t.style='Table Grid'
            for cell,value in zip(t.rows[0].cells,['Date','Montant','Moyen','Référence']): cell.text=value
            for pay in payments:
                cells=t.add_row().cells
                for cell,value in zip(cells,[pay['created_at'],pay['amount'],pay['method'],pay['reference'] or '']): cell.text=str(value)
        buff=BytesIO(); doc.save(buff); buff.seek(0); return send_file(buff,as_attachment=True,download_name=filename+'.docx',mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from xml.sax.saxutils import escape
    buff=BytesIO(); doc=SimpleDocTemplate(buff,pagesize=A4); styles=getSampleStyleSheet(); story=[Paragraph('ZÉNITH INFORMATIQUE ET BUREAUTIQUE',styles['Title']),Paragraph('Fiche achat '+purchase['purchase_no'],styles['Heading2']),Paragraph(f"Fournisseur : {purchase['supplier_name']} — Point de vente : {purchase['site']}",styles['Normal']),Paragraph(f"Date : {purchase['created_at']} — Facture fournisseur : {purchase['supplier_invoice_no'] or '—'}",styles['Normal']),Spacer(1,12)]
    data=[['Article','Quantité','Coût unitaire','Total']]+[[Paragraph(escape(str(it['description'])),styles['BodyText']),str(it['quantity']),f"{it['unit_cost']:.2f}",f"{it['line_total']:.2f}"] for it in items]
    table=Table(data,repeatRows=1); table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#17365d')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.4,colors.grey),('FONTSIZE',(0,0),(-1,-1),8),('VALIGN',(0,0),(-1,-1),'TOP')])); story.extend([table,Spacer(1,12),Paragraph(f"Total : {purchase['total']:.2f} {purchase['currency']} — Payé : {purchase['paid']:.2f} — Solde : {balance:.2f}",styles['Heading3'])]); doc.build(story); buff.seek(0)
    return send_file(buff,as_attachment=True,download_name=filename+'.pdf',mimetype='application/pdf')

@app.route('/achats/<int:purchase_id>/paiement', methods=['POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT')
def pay_purchase(purchase_id):
    purchase=db().execute('SELECT * FROM purchases WHERE id=?',(purchase_id,)).fetchone()
    if not purchase or purchase['site'] not in scoped_sites(): abort(404)
    try:
        amount=float(request.form.get('amount') or 0); method=request.form.get('method','').strip()
        if amount<=0 or not method: raise ValueError('Montant et moyen de paiement obligatoires.')
        conn=db(); conn.execute('BEGIN IMMEDIATE')
        fresh=conn.execute('SELECT * FROM purchases WHERE id=?',(purchase_id,)).fetchone()
        balance=round(float(fresh['total'])-float(fresh['paid']),2)
        if amount>balance+0.001: raise ValueError('Le paiement dépasse le solde restant dû.')
        now=datetime.now().isoformat(timespec='seconds')
        conn.execute('INSERT INTO supplier_payments(purchase_id,supplier_id,site,amount,currency,method,reference,note,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(purchase_id,fresh['supplier_id'],fresh['site'],amount,fresh['currency'],method,request.form.get('reference','').strip(),request.form.get('note','').strip(),g.user['id'],now))
        conn.execute('UPDATE purchases SET paid=paid+? WHERE id=?',(amount,purchase_id))
        conn.execute("INSERT INTO cash_transactions(site,invoice_id,transaction_type,amount,currency,description,actor_id,created_at) VALUES(?,NULL,'MANUAL_OUT',?,?,?,?,?)",(fresh['site'],amount,fresh['currency'],f'Paiement fournisseur — {fresh["purchase_no"]} — {method}',g.user['id'],now))
        conn.commit(); log('PAY_SUPPLIER','purchase',purchase_id,{'amount':amount,'currency':fresh['currency'],'method':method})
        flash('Paiement fournisseur enregistré et sortie inscrite dans la caisse.')
    except (ValueError,TypeError,sqlite3.IntegrityError) as exc:
        db().rollback(); flash(f'Paiement refusé : {exc}')
    return redirect(url_for('purchase_detail',purchase_id=purchase_id))


@app.route('/caisse')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','CAISSIER')
def cashbook():
    sites=scoped_sites()
    if not sites: abort(403)
    selected=request.args.get('site','')
    if selected not in sites: selected=sites[0] if g.user['role'] not in ('TECHNICIEN','DIRECTION') else ''
    visible_sites=[selected] if selected else sites
    marks=','.join('?' for _ in visible_sites)
    rows=db().execute('SELECT c.*,u.full_name FROM cash_transactions c LEFT JOIN users u ON u.id=c.actor_id WHERE c.site IN ('+marks+') ORDER BY c.id DESC LIMIT 500',visible_sites).fetchall()
    totals=db().execute("SELECT site,currency,SUM(CASE WHEN transaction_type IN ('SALE_PAYMENT','MANUAL_IN') THEN amount ELSE -amount END) balance FROM cash_transactions WHERE site IN ("+marks+") GROUP BY site,currency ORDER BY site,currency",visible_sites).fetchall()
    expenses=db().execute('SELECT e.*,u.full_name FROM cash_expenses e LEFT JOIN users u ON u.id=e.actor_id WHERE e.site IN ('+marks+') ORDER BY e.id DESC LIMIT 100',visible_sites).fetchall()
    closings=db().execute('''SELECT c.*,u.full_name,COALESCE(x.adjustment_total,0) adjustment_total,
        c.counted_balance+COALESCE(x.adjustment_total,0) effective_balance
        FROM cash_closings c LEFT JOIN users u ON u.id=c.closed_by
        LEFT JOIN (SELECT closing_id,SUM(amount) adjustment_total FROM cash_closing_corrections WHERE status='APPROVED' GROUP BY closing_id) x ON x.closing_id=c.id
        WHERE c.site IN ('''+marks+''') ORDER BY c.closing_date DESC,c.id DESC LIMIT 60''',visible_sites).fetchall()
    corrections=db().execute('''SELECT x.*,c.closing_date,u.full_name requester,r.full_name reviewer FROM cash_closing_corrections x
        JOIN cash_closings c ON c.id=x.closing_id LEFT JOIN users u ON u.id=x.requested_by LEFT JOIN users r ON r.id=x.reviewed_by
        WHERE x.site IN ('''+marks+''') ORDER BY x.id DESC LIMIT 100''',visible_sites).fetchall()
    return render_template('cashbook.html', rows=rows, totals=totals, expenses=expenses, closings=closings, corrections=corrections, sites=sites, selected_site=selected, today=date.today().isoformat(), can_expense=g.user['role'] in ('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT'), can_close=g.user['role'] in ('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT'), can_request_correction=g.user['role'] in ('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT'), can_review_correction=g.user['role'] in ('TECHNICIEN','DIRECTION','GERANT_GENERAL'))


@app.route('/caisse/depense', methods=['POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT')
def cash_expense():
    site=request.form.get('site','')
    if site not in scoped_sites(): abort(403)
    category=request.form.get('category','').strip()
    description=request.form.get('description','').strip()
    method=request.form.get('payment_method','').strip()
    currency=request.form.get('currency','USD')
    try:
        amount=round(float(request.form.get('amount') or 0),2)
        if amount<=0 or currency not in ('USD','CDF') or not category or not description or not method:
            raise ValueError('Complétez la catégorie, le motif, le montant, la devise et le moyen de paiement.')
        now=datetime.now().isoformat(timespec='seconds')
        conn=db(); conn.execute('BEGIN IMMEDIATE')
        cur=conn.execute("INSERT INTO cash_transactions(site,invoice_id,transaction_type,amount,currency,description,actor_id,created_at) VALUES(?,NULL,'MANUAL_OUT',?,?,?,?,?)",(site,amount,currency,f'Dépense — {category} — {description}',g.user['id'],now))
        conn.execute('INSERT INTO cash_expenses(cash_transaction_id,site,category,description,amount,currency,payment_method,receipt_reference,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(cur.lastrowid,site,category,description,amount,currency,method,request.form.get('receipt_reference','').strip(),g.user['id'],now))
        conn.commit(); log('RECORD_CASH_EXPENSE','cash_expense',cur.lastrowid,{'site':site,'amount':amount,'currency':currency,'category':category})
        flash('Dépense enregistrée dans le registre et déduite de la caisse.')
    except (ValueError,TypeError,sqlite3.IntegrityError) as exc:
        db().rollback(); flash(f'Dépense refusée : {exc}')
    return redirect(url_for('cashbook',site=site))


@app.route('/caisse/cloture', methods=['POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT')
def cash_close():
    site=request.form.get('site','')
    if site not in scoped_sites(): abort(403)
    currency=request.form.get('currency','USD')
    closing_date=request.form.get('closing_date','')
    try:
        if currency not in ('USD','CDF'): raise ValueError('Devise incorrecte.')
        parsed=date.fromisoformat(closing_date)
        if parsed != date.today(): raise ValueError('La clôture doit être effectuée pour la journée en cours.')
        counted=round(float(request.form.get('counted_balance') or 0),2)
        if counted<0: raise ValueError('Le montant compté ne peut pas être négatif.')
        conn=db(); conn.execute('BEGIN IMMEDIATE')
        already=conn.execute('SELECT id FROM cash_closings WHERE site=? AND currency=? AND closing_date=?',(site,currency,closing_date)).fetchone()
        if already: raise ValueError('Cette caisse est déjà clôturée pour cette journée.')
        previous=conn.execute('SELECT id,closing_date,counted_balance FROM cash_closings WHERE site=? AND currency=? AND date(closing_date)<date(?) ORDER BY closing_date DESC,id DESC LIMIT 1',(site,currency,closing_date)).fetchone()
        if previous:
            approved_adjustment=conn.execute("SELECT COALESCE(SUM(amount),0) v FROM cash_closing_corrections WHERE closing_id=? AND status='APPROVED'",(previous['id'],)).fetchone()['v']
            opening_base=float(previous['counted_balance'])+float(approved_adjustment)
            opening_delta=conn.execute("SELECT COALESCE(SUM(CASE WHEN transaction_type IN ('SALE_PAYMENT','MANUAL_IN') THEN amount ELSE -amount END),0) v FROM cash_transactions WHERE site=? AND currency=? AND date(created_at)>date(?) AND date(created_at)<date(?)",(site,currency,previous['closing_date'],closing_date)).fetchone()['v']
            opening=round(opening_base+float(opening_delta),2)
        else:
            opening=conn.execute("SELECT COALESCE(SUM(CASE WHEN transaction_type IN ('SALE_PAYMENT','MANUAL_IN') THEN amount ELSE -amount END),0) v FROM cash_transactions WHERE site=? AND currency=? AND date(created_at)<date(?)",(site,currency,closing_date)).fetchone()['v']
        movement=conn.execute("SELECT COALESCE(SUM(CASE WHEN transaction_type IN ('SALE_PAYMENT','MANUAL_IN') THEN amount ELSE 0 END),0) cash_in, COALESCE(SUM(CASE WHEN transaction_type IN ('REFUND','MANUAL_OUT') THEN amount ELSE 0 END),0) cash_out FROM cash_transactions WHERE site=? AND currency=? AND date(created_at)=date(?)",(site,currency,closing_date)).fetchone()
        expected=round(float(opening)+float(movement['cash_in'])-float(movement['cash_out']),2)
        difference=round(counted-expected,2)
        now=datetime.now().isoformat(timespec='seconds')
        conn.execute('INSERT INTO cash_closings(site,currency,closing_date,opening_balance,cash_in,cash_out,expected_balance,counted_balance,difference,notes,closed_by,closed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(site,currency,closing_date,opening,movement['cash_in'],movement['cash_out'],expected,counted,difference,request.form.get('notes','').strip(),g.user['id'],now))
        conn.commit(); log('CLOSE_CASH_REGISTER','cash_closing',None,{'site':site,'currency':currency,'date':closing_date,'expected':expected,'counted':counted,'difference':difference})
        flash(f'Caisse clôturée. Solde théorique : {expected:.2f} {currency} ; écart : {difference:.2f} {currency}.')
    except (ValueError,TypeError,sqlite3.IntegrityError) as exc:
        db().rollback(); flash(f'Clôture refusée : {exc}')
    return redirect(url_for('cashbook',site=site))



@app.route('/caisse/correction/demander', methods=['POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT')
def cash_correction_request():
    site=request.form.get('site','')
    if site not in scoped_sites(): abort(403)
    reason=request.form.get('reason','').strip()
    try:
        closing_id=int(request.form.get('closing_id') or 0)
        amount=round(float(request.form.get('amount') or 0),2)
        if amount==0 or not reason or len(reason)>500:
            raise ValueError('Indiquez un montant signé non nul et un motif précis (500 caractères maximum).')
        closing=db().execute('SELECT * FROM cash_closings WHERE id=? AND site=?',(closing_id,site)).fetchone()
        if not closing: raise ValueError('Clôture introuvable pour ce magasin.')
        pending=db().execute("SELECT id FROM cash_closing_corrections WHERE closing_id=? AND status='PENDING'",(closing_id,)).fetchone()
        if pending: raise ValueError('Une demande est déjà en attente pour cette clôture.')
        now=datetime.now().isoformat(timespec='seconds')
        cur=db().execute("INSERT INTO cash_closing_corrections(closing_id,site,currency,amount,reason,status,requested_by,requested_at) VALUES(?,?,?,?,?,'PENDING',?,?)",(closing_id,site,closing['currency'],amount,reason,g.user['id'],now))
        db().commit(); log('REQUEST_CASH_CLOSING_CORRECTION','cash_closing_correction',cur.lastrowid,{'closing_id':closing_id,'amount':amount,'reason':reason})
        flash('Demande de correction transmise. Elle ne sera appliquée qu’après validation par une autre personne habilitée.')
    except (ValueError,TypeError,sqlite3.IntegrityError) as exc:
        db().rollback(); flash(f'Demande refusée : {exc}')
    return redirect(url_for('cashbook',site=site))


@app.route('/caisse/correction/<int:correction_id>/decision', methods=['POST'])
@roles('TECHNICIEN','DIRECTION')
def cash_correction_review(correction_id):
    correction=db().execute('SELECT * FROM cash_closing_corrections WHERE id=?',(correction_id,)).fetchone()
    if not correction: abort(404)
    if correction['site'] not in scoped_sites(): abort(403)
    decision=request.form.get('decision','').upper()
    note=request.form.get('decision_note','').strip()
    if decision not in ('APPROVED','REJECTED'):
        flash('Décision invalide.'); return redirect(url_for('cashbook',site=correction['site']))
    if correction['requested_by']==g.user['id']:
        flash('Une personne ne peut pas valider sa propre demande de correction.'); return redirect(url_for('cashbook',site=correction['site']))
    if correction['status']!='PENDING':
        flash('Cette demande a déjà été traitée.'); return redirect(url_for('cashbook',site=correction['site']))
    now=datetime.now().isoformat(timespec='seconds')
    db().execute("UPDATE cash_closing_corrections SET status=?,reviewed_by=?,reviewed_at=?,decision_note=? WHERE id=? AND status='PENDING'",(decision,g.user['id'],now,note,correction_id)); db().commit()
    log('REVIEW_CASH_CLOSING_CORRECTION','cash_closing_correction',correction_id,{'decision':decision,'note':note})
    flash('Correction approuvée : elle sera intégrée au solde reporté.' if decision=='APPROVED' else 'Demande de correction rejetée. La clôture originale reste inchangée.')
    return redirect(url_for('cashbook',site=correction['site']))

def build_management_report(start_date, end_date, sites):
    marks=','.join('?' for _ in sites) or "'__none__'"
    params=list(sites)+[start_date,end_date]
    invoices=db().execute(f'''SELECT site,currency,COUNT(*) invoice_count,SUM(total) billed,SUM(paid) collected
        FROM invoices WHERE status='VALIDATED' AND site IN ({marks}) AND date(created_at) BETWEEN date(?) AND date(?)
        GROUP BY site,currency ORDER BY site,currency''',params).fetchall()
    cash=db().execute(f'''SELECT site,currency,
        SUM(CASE WHEN transaction_type IN ('SALE_PAYMENT','MANUAL_IN') THEN amount ELSE 0 END) cash_in,
        SUM(CASE WHEN transaction_type IN ('REFUND','MANUAL_OUT') THEN amount ELSE 0 END) cash_out
        FROM cash_transactions WHERE site IN ({marks}) AND date(created_at) BETWEEN date(?) AND date(?)
        GROUP BY site,currency ORDER BY site,currency''',params).fetchall()
    purchases=db().execute(f'''SELECT site,currency,COUNT(*) purchase_count,SUM(total) purchased,SUM(paid) paid
        FROM purchases WHERE site IN ({marks}) AND date(created_at) BETWEEN date(?) AND date(?)
        GROUP BY site,currency ORDER BY site,currency''',params).fetchall()
    details=db().execute(f'''SELECT invoice_no,site,customer_name,currency,total,paid,created_at FROM invoices
        WHERE status='VALIDATED' AND site IN ({marks}) AND date(created_at) BETWEEN date(?) AND date(?)
        ORDER BY created_at,invoice_no''',params).fetchall()
    expenses=db().execute(f'''SELECT site,currency,category,COUNT(*) expense_count,SUM(amount) total
        FROM cash_expenses WHERE site IN ({marks}) AND date(created_at) BETWEEN date(?) AND date(?)
        GROUP BY site,currency,category ORDER BY site,currency,category''',params).fetchall()
    closings=db().execute(f'''SELECT site,currency,closing_date,expected_balance,counted_balance,difference
        FROM cash_closings WHERE site IN ({marks}) AND date(closing_date) BETWEEN date(?) AND date(?)
        ORDER BY closing_date,site,currency''',params).fetchall()
    return invoices,cash,purchases,details,expenses,closings


def create_report_pdf(start_date,end_date,sites,invoices,cash,purchases,details,expenses=(),closings=()):
    try:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    except ImportError as exc:
        raise RuntimeError('Le module ReportLab est nécessaire pour générer le PDF.') from exc
    buff=BytesIO(); doc=SimpleDocTemplate(buff,pagesize=landscape(A4),rightMargin=28,leftMargin=28,topMargin=28,bottomMargin=28)
    styles=getSampleStyleSheet(); story=[Paragraph('ZÉNITH INFORMATIQUE ET BUREAUTIQUE',styles['Title']),Paragraph('Rapport de gestion',styles['Heading2']),Paragraph(f'Période : {start_date} au {end_date}',styles['Normal']),Paragraph('Périmètre : '+', '.join(sites),styles['Normal']),Spacer(1,14)]
    def add_table(title, headers, rows):
        story.append(Paragraph(title,styles['Heading2']))
        data=[headers]+[list(r) for r in rows]
        if len(data)==1: data.append(['Aucune donnée']+['']*(len(headers)-1))
        table=Table(data,repeatRows=1,hAlign='LEFT')
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#17365d')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),8),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#d8e0e8')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f3f6f9')]),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('BOTTOMPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),6)]))
        story.extend([table,Spacer(1,12)])
    add_table('Ventes et factures',['Magasin','Devise','Factures','Total facturé','Total encaissé'],[(r['site'],r['currency'],r['invoice_count'],f"{r['billed']:.2f}",f"{r['collected']:.2f}") for r in invoices])
    add_table('Mouvements de caisse',['Magasin','Devise','Entrées','Sorties'],[(r['site'],r['currency'],f"{r['cash_in']:.2f}",f"{r['cash_out']:.2f}") for r in cash])
    add_table('Achats fournisseurs',['Magasin','Devise','Achats','Total achats','Payé'],[(r['site'],r['currency'],r['purchase_count'],f"{r['purchased']:.2f}",f"{r['paid']:.2f}") for r in purchases])
    add_table('Dépenses détaillées',['Magasin','Devise','Catégorie','Opérations','Total'],[(r['site'],r['currency'],r['category'],r['expense_count'],f"{r['total']:.2f}") for r in expenses])
    add_table('Clôtures de caisse',['Magasin','Devise','Date','Théorique','Compté','Écart'],[(r['site'],r['currency'],r['closing_date'],f"{r['expected_balance']:.2f}",f"{r['counted_balance']:.2f}",f"{r['difference']:.2f}") for r in closings])
    add_table('Détail des factures',['N° facture','Magasin','Client','Devise','Total','Payé','Date'],[(r['invoice_no'],r['site'],r['customer_name'],r['currency'],f"{r['total']:.2f}",f"{r['paid']:.2f}",r['created_at'][:16]) for r in details])
    doc.build(story); buff.seek(0); return buff


def send_report_email(recipient, subject, body, pdf_buffer, filename):
    host=os.environ.get('ZENITH_SMTP_HOST','').strip()
    username=os.environ.get('ZENITH_SMTP_USERNAME','').strip()
    password=os.environ.get('ZENITH_SMTP_PASSWORD','')
    sender=os.environ.get('ZENITH_SMTP_FROM',username).strip()
    port=int(os.environ.get('ZENITH_SMTP_PORT','587'))
    use_ssl=os.environ.get('ZENITH_SMTP_USE_SSL','0').lower() in ('1','true','yes')
    use_tls=os.environ.get('ZENITH_SMTP_USE_TLS','1').lower() in ('1','true','yes')
    if not host or not sender:
        raise RuntimeError('Envoi non configuré : le serveur doit définir ZENITH_SMTP_HOST et ZENITH_SMTP_FROM. Le mot de passe SMTP doit rester dans la configuration sécurisée du serveur.')
    msg=EmailMessage(); msg['Subject']=subject; msg['From']=sender; msg['To']=recipient; msg.set_content(body)
    msg.add_attachment(pdf_buffer.getvalue(),maintype='application',subtype='pdf',filename=filename)
    context=ssl.create_default_context()
    if use_ssl:
        with smtplib.SMTP_SSL(host,port,timeout=25,context=context) as smtp:
            if username: smtp.login(username,password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host,port,timeout=25) as smtp:
            smtp.ehlo()
            if use_tls: smtp.starttls(context=context); smtp.ehlo()
            if username: smtp.login(username,password)
            smtp.send_message(msg)


@app.route('/rapports/export/<fmt>')
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT')
def export_management_report(fmt):
    if fmt not in ('pdf','xlsx','docx'): abort(404)
    start=request.args.get('start',date.today().isoformat()); end=request.args.get('end',date.today().isoformat())
    try:
        date.fromisoformat(start); date.fromisoformat(end)
        if start>end: raise ValueError()
    except ValueError: abort(400)
    sites=scoped_sites(); selected=request.args.get('site','')
    if selected:
        if selected not in sites: abort(403)
        sites=[selected]
    invoices,cash,purchases,details,expenses,closings=build_management_report(start,end,sites)
    if fmt=='pdf':
        buff=create_report_pdf(start,end,sites,invoices,cash,purchases,details,expenses,closings)
        return send_file(buff,as_attachment=True,download_name=f'rapport_zenith_{start}_{end}.pdf',mimetype='application/pdf')
    if fmt=='xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        wb=Workbook(); ws=wb.active; ws.title='Synthèse'
        ws.append(['ZÉNITH INFORMATIQUE ET BUREAUTIQUE']); ws.append([f'Rapport de gestion du {start} au {end}']); ws.append(['Périmètre',', '.join(sites)])
        def sheet(title,headers,rows):
            sh=wb.create_sheet(title); sh.append(headers)
            for row in rows: sh.append(list(row))
            for cell in sh[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='17365D'); cell.alignment=Alignment(wrap_text=True)
            sh.freeze_panes='A2'; sh.auto_filter.ref=sh.dimensions; sh.sheet_view.showGridLines=False
            for col in sh.columns:
                letter=col[0].column_letter; sh.column_dimensions[letter].width=min(42,max(14,max((len(str(c.value or '')) for c in col),default=12)+2))
            return sh
        sheet('Ventes',['Magasin','Devise','Factures','Facturé','Encaissé'],[(r['site'],r['currency'],r['invoice_count'],r['billed'],r['collected']) for r in invoices])
        sheet('Caisse',['Magasin','Devise','Entrées','Sorties'],[(r['site'],r['currency'],r['cash_in'],r['cash_out']) for r in cash])
        sheet('Achats',['Magasin','Devise','Nombre','Total','Payé'],[(r['site'],r['currency'],r['purchase_count'],r['purchased'],r['paid']) for r in purchases])
        sheet('Dépenses',['Magasin','Devise','Catégorie','Opérations','Total'],[(r['site'],r['currency'],r['category'],r['expense_count'],r['total']) for r in expenses])
        sheet('Clôtures',['Magasin','Devise','Date','Théorique','Compté','Écart'],[(r['site'],r['currency'],r['closing_date'],r['expected_balance'],r['counted_balance'],r['difference']) for r in closings])
        sheet('Factures détaillées',['N°','Magasin','Client','Devise','Total','Payé','Date'],[(r['invoice_no'],r['site'],r['customer_name'],r['currency'],r['total'],r['paid'],r['created_at']) for r in details])
        buff=BytesIO(); wb.save(buff); buff.seek(0)
        return send_file(buff,as_attachment=True,download_name=f'rapport_zenith_{start}_{end}.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    from docx import Document
    from docx.shared import Pt,RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    doc=Document(); title=doc.add_heading('ZÉNITH INFORMATIQUE ET BUREAUTIQUE',0); title.alignment=WD_ALIGN_PARAGRAPH.CENTER
    doc.add_heading('Rapport de gestion',1); doc.add_paragraph(f'Période : {start} au {end}'); doc.add_paragraph('Périmètre : '+', '.join(sites))
    def add_table(title,headers,rows):
        doc.add_heading(title,2); table=doc.add_table(rows=1,cols=len(headers)); table.style='Table Grid'
        for cell,value in zip(table.rows[0].cells,headers): cell.text=str(value)
        for row in rows:
            cells=table.add_row().cells
            for cell,value in zip(cells,row): cell.text=str(value)
        if not rows: table.add_row().cells[0].text='Aucune donnée'
    add_table('Ventes et factures',['Magasin','Devise','Factures','Facturé','Encaissé'],[(r['site'],r['currency'],r['invoice_count'],r['billed'],r['collected']) for r in invoices])
    add_table('Caisse',['Magasin','Devise','Entrées','Sorties'],[(r['site'],r['currency'],r['cash_in'],r['cash_out']) for r in cash])
    add_table('Achats fournisseurs',['Magasin','Devise','Nombre','Total','Payé'],[(r['site'],r['currency'],r['purchase_count'],r['purchased'],r['paid']) for r in purchases])
    add_table('Dépenses',['Magasin','Devise','Catégorie','Opérations','Total'],[(r['site'],r['currency'],r['category'],r['expense_count'],r['total']) for r in expenses])
    add_table('Clôtures de caisse',['Magasin','Devise','Date','Théorique','Compté','Écart'],[(r['site'],r['currency'],r['closing_date'],r['expected_balance'],r['counted_balance'],r['difference']) for r in closings])
    add_table('Détail des factures',['N°','Magasin','Client','Devise','Total','Payé','Date'],[(r['invoice_no'],r['site'],r['customer_name'],r['currency'],r['total'],r['paid'],r['created_at']) for r in details])
    buff=BytesIO(); doc.save(buff); buff.seek(0)
    return send_file(buff,as_attachment=True,download_name=f'rapport_zenith_{start}_{end}.docx',mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')

@app.route('/rapports', methods=['GET','POST'])
@roles('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT')
def reports():
    today=date.today().isoformat(); start=request.values.get('start',today); end=request.values.get('end',today)
    try:
        date.fromisoformat(start); date.fromisoformat(end)
        if start>end: raise ValueError('La date de début doit précéder la date de fin.')
    except ValueError as exc:
        flash(f'Période incorrecte : {exc}'); return redirect(url_for('reports'))
    sites=scoped_sites(); selected=request.values.get('site','')
    if selected in sites: sites=[selected]
    settings=db().execute('SELECT boss_email FROM report_settings WHERE id=1').fetchone()
    recipient=settings['boss_email'] if settings else ''
    if request.method=='POST':
        if not recipient:
            flash('Aucune adresse e-mail du directeur n’est configurée. Contactez le technicien.'); return redirect(url_for('reports',start=start,end=end,site=selected))
        try:
            invoices,cash,purchases,details,expenses,closings=build_management_report(start,end,sites)
            pdf=create_report_pdf(start,end,sites,invoices,cash,purchases,details,expenses,closings)
            filename=f"rapport_zenith_{start}_{end}.pdf"
            send_report_email(recipient,f"Rapport ZÉNITH — {start} au {end}",f"Bonjour,\n\nVeuillez trouver en pièce jointe le rapport de gestion ZÉNITH pour la période du {start} au {end}.\nPérimètre : {', '.join(sites)}.\n\nCe message a été envoyé depuis ZÉNITH GESTION.",pdf,filename)
            status='SENT'; error=None; flash(f'Rapport envoyé avec succès à {recipient}.')
        except Exception as exc:
            status='FAILED'; error=str(exc)[:500]; flash(f'Envoi non effectué : {error}')
        db().execute('INSERT INTO report_dispatches(recipient_email,period_start,period_end,site_scope,status,error_message,actor_id,created_at) VALUES(?,?,?,?,?,?,?,?)',(recipient,start,end,'|'+'|'.join(sites)+'|',status,error,g.user['id'],datetime.now().isoformat(timespec='seconds'))); db().commit()
        log('SEND_MANAGEMENT_REPORT','report',None,{'recipient':recipient,'start':start,'end':end,'sites':sites,'status':status})
        return redirect(url_for('reports',start=start,end=end,site=selected))
    history=db().execute('SELECT d.*,u.full_name FROM report_dispatches d LEFT JOIN users u ON u.id=d.actor_id WHERE d.site_scope LIKE ? ORDER BY d.id DESC LIMIT 30',(('%|'+(g.user['site'] or '')+'|%') if g.user['role']=='GERANT' else '%',)).fetchall()
    return render_template('reports.html',start=start,end=end,sites=scoped_sites(),selected_site=selected,recipient=recipient,history=history)


@app.route('/parametres/rapports', methods=['GET','POST'])
@roles('TECHNICIEN')
def report_settings():
    current=db().execute('SELECT * FROM report_settings WHERE id=1').fetchone()
    if request.method=='POST':
        email=request.form.get('boss_email','').strip()
        if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
            flash('Adresse e-mail invalide.'); return redirect(url_for('report_settings'))
        now=datetime.now().isoformat(timespec='seconds')
        db().execute('UPDATE report_settings SET boss_email=?,updated_by=?,updated_at=? WHERE id=1',(email,g.user['id'],now)); db().commit()
        log('UPDATE_REPORT_RECIPIENT','report_settings',1,{'boss_email':email})
        flash('Adresse e-mail du directeur mise à jour.'); return redirect(url_for('report_settings'))
    return render_template('report_settings.html',settings=current)


@app.route('/audit')
@roles('TECHNICIEN','DIRECTION')
def audit():
    rows=db().execute('SELECT a.*,u.full_name FROM audit_log a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 500').fetchall()
    return render_template('audit.html', rows=rows)

# --- Intégration biométrique Hikvision DS-K1T8003MF ---
def biometric_fernet():
    try:
        from cryptography.fernet import Fernet
    except ImportError as exc:
        raise RuntimeError("Le module cryptography manque. Exécutez : pip install -r requirements.txt") from exc
    key_path=os.path.join(BASE,'data','biometric.key')
    os.makedirs(os.path.dirname(key_path),exist_ok=True)
    if not os.path.exists(key_path):
        key=Fernet.generate_key()
        fd=os.open(key_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as f: f.write(key)
    with open(key_path,'rb') as f: key=f.read().strip()
    return Fernet(key)


def biometric_device_config():
    row=db().execute('SELECT * FROM biometric_device WHERE id=1').fetchone()
    if not row: raise RuntimeError('Configuration du terminal introuvable.')
    return row


def biometric_client():
    if requests is None: raise RuntimeError('Le module requests est absent. Installez les dépendances.')
    cfg=biometric_device_config()
    if not cfg['enabled'] or not cfg['host'] or not cfg['username'] or not cfg['password_cipher']:
        raise RuntimeError('Configurez d’abord l’adresse IP, le compte et le mot de passe du terminal.')
    try:
        ip=ipaddress.ip_address(cfg['host'])
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            raise ValueError()
    except ValueError:
        raise RuntimeError('L’adresse du terminal doit être une adresse IP privée du réseau local.')
    password=biometric_fernet().decrypt(cfg['password_cipher'].encode()).decode()
    from requests.auth import HTTPDigestAuth
    return requests.Session(), f"http://{cfg['host']}:{int(cfg['port'])}", HTTPDigestAuth(cfg['username'],password)


def biometric_request(method,path,**kwargs):
    client,base,auth=biometric_client()
    response=client.request(method,base+path,auth=auth,timeout=(3,12),**kwargs)
    if response.status_code >= 400:
        excerpt=(response.text or '')[:300]
        raise RuntimeError(f"Le terminal a répondu HTTP {response.status_code}. {excerpt}")
    return response


def biometric_send_employee_record(user):
    valid={'enable':True,'beginTime':'2020-01-01T00:00:00','endTime':'2037-12-31T23:59:59','timeType':'local'}
    payload={'UserInfo':{'employeeNo':str(user['id']),'name':user['full_name'][:32],'userType':'normal','Valid':valid,'doorRight':'1','RightPlan':[{'doorNo':1,'planTemplateNo':'1'}]}}
    biometric_request('PUT','/ISAPI/AccessControl/UserInfo/Record?format=json',json=payload,headers={'Content-Type':'application/json'})
    log('BIOMETRIC_EMPLOYEE_PUSH','user',user['id'],{'employee_no':str(user['id']),'device':'MOBUTU II'})


def biometric_event_status(value):
    value=(value or '').strip().lower().replace('_','').replace('-','')
    if value in ('checkin','signin','arrival','in','onwork','workin','1'):
        return 'ARRIVAL'
    if value in ('checkout','signout','departure','out','offwork','workout','2'):
        return 'DEPARTURE'
    return ''


def biometric_import_event(item):
    info=item.get('AccessControllerEvent',item) if isinstance(item,dict) else {}
    employee_no=str(info.get('employeeNoString') or info.get('employeeNo') or info.get('employeeID') or '').strip()
    event_time=str(item.get('time') or info.get('time') or info.get('dateTime') or '').replace('T',' ').replace('Z','')
    if not employee_no or not event_time: return 'IGNORÉ'
    try:
        # Normalise to the local timestamp format used by the attendance engine.
        dt=datetime.fromisoformat(event_time[:19])
        event_time=dt.isoformat(timespec='seconds')
    except ValueError:
        return 'DATE_INVALIDE'
    status_raw=str(info.get('attendanceStatus') or info.get('attendanceStatusName') or info.get('attendanceStatusDesc') or '')
    mapped=biometric_event_status(status_raw)
    event_id=str(info.get('serialNo') or info.get('eventID') or info.get('eventIndex') or item.get('eventID') or '')
    raw=json.dumps(item,ensure_ascii=False,sort_keys=True)
    event_key=(f'{event_id}:{employee_no}:{event_time}' if event_id else hashlib.sha256(raw.encode()).hexdigest())
    user=db().execute('SELECT id,site,active,full_name FROM users WHERE CAST(id AS TEXT)=? AND active=1',(employee_no,)).fetchone()
    state='NON_ASSOCIÉ' if not user else ('STATUT À VÉRIFIER' if not mapped else 'IMPORTÉ')
    if user and mapped:
        site=user['site'] if user['site'] in SITES else 'MOBUTU II'
        token='HIKVISION:'+event_key
        digest=hashlib.sha256(token.encode()).hexdigest()
        db().execute('INSERT OR IGNORE INTO attendance(user_id,site,event,scanned_at,qr_token_hash,device_label,source,recorded_by,reason) VALUES(?,?,?,?,?,?,?,?,?)',(user['id'],site,mapped,event_time,digest,'DS-K1T8003MF – MOBUTU II','FINGERPRINT',user['id'],'Pointage biométrique importé du terminal central MOBUTU II.'))
    db().execute('INSERT OR IGNORE INTO biometric_events(event_key,employee_no,event_time,attendance_status,user_id,mapped_event,status,raw_json,imported_at) VALUES(?,?,?,?,?,?,?,?,?)',(event_key,employee_no,event_time,status_raw,user['id'] if user else None,mapped,state,raw,datetime.now().isoformat(timespec='seconds')))
    return state


@app.route('/biometrie',methods=['GET'])
@roles('TECHNICIEN')
def biometric_settings():
    cfg=biometric_device_config()
    events=db().execute('SELECT e.*,u.full_name FROM biometric_events e LEFT JOIN users u ON u.id=e.user_id ORDER BY e.id DESC LIMIT 100').fetchall()
    enrolled=db().execute("SELECT id,username,full_name,role,site,active FROM users WHERE role!='TECHNICIEN' ORDER BY full_name").fetchall()
    count=db().execute('SELECT COUNT(*) n FROM biometric_events').fetchone()['n']
    pending=db().execute("SELECT COUNT(*) n FROM biometric_events WHERE status!='IMPORTÉ'").fetchone()['n']
    return render_template('biometric.html',cfg=cfg,events=events,employees=enrolled,event_count=count,pending_count=pending)


@app.route('/biometrie/configurer',methods=['POST'])
@roles('TECHNICIEN')
def biometric_settings_save():
    try:
        host=request.form.get('host','').strip()
        ip=ipaddress.ip_address(host)
        if not (ip.is_private or ip.is_loopback or ip.is_link_local): raise ValueError('Utilisez une adresse IP privée du réseau local.')
        port=int(request.form.get('port','80'))
        if not 1<=port<=65535: raise ValueError('Port réseau invalide.')
        username=request.form.get('username','').strip()
        password=request.form.get('password','')
        if not username: raise ValueError('Identifiant du terminal obligatoire.')
        current=biometric_device_config()
        cipher=current['password_cipher']
        if password: cipher=biometric_fernet().encrypt(password.encode()).decode()
        if not cipher: raise ValueError('Mot de passe du terminal obligatoire lors de la première configuration.')
        db().execute("UPDATE biometric_device SET host=?,port=?,username=?,password_cipher=?,enabled=1,updated_at=? WHERE id=1",(host,port,username,cipher,datetime.now().isoformat(timespec='seconds')))
        db().commit(); log('BIOMETRIC_DEVICE_CONFIG','biometric_device',1,{'host':host,'port':port,'site':'MOBUTU II'})
        flash('Configuration enregistrée. Testez maintenant la connexion au terminal.')
    except Exception as exc:
        db().rollback(); flash(f'Configuration non enregistrée : {exc}')
    return redirect(url_for('biometric_settings'))


@app.route('/biometrie/tester',methods=['POST'])
@roles('TECHNICIEN')
def biometric_test():
    try:
        response=biometric_request('GET','/ISAPI/System/deviceInfo')
        text=response.text or ''
        import xml.etree.ElementTree as ET
        root=ET.fromstring(text)
        model=next((el.text for el in root.iter() if el.tag.endswith('model')), 'Hikvision')
        serial=next((el.text for el in root.iter() if el.tag.endswith('serialNumber')), '')
        status=f'CONNECTÉ — {model}' + (f' · N° {serial}' if serial else '')
        db().execute('UPDATE biometric_device SET last_sync_status=?,updated_at=? WHERE id=1',(status,datetime.now().isoformat(timespec='seconds'))); db().commit()
        log('BIOMETRIC_CONNECTION_TEST','biometric_device',1,{'result':'SUCCESS','model':model})
        flash('Connexion réussie : '+status)
    except Exception as exc:
        db().execute('UPDATE biometric_device SET last_sync_status=?,updated_at=? WHERE id=1',('ERREUR : '+str(exc)[:220],datetime.now().isoformat(timespec='seconds'))); db().commit()
        log('BIOMETRIC_CONNECTION_TEST','biometric_device',1,{'result':'ERROR','error':str(exc)[:220]})
        flash('Connexion non établie : '+str(exc))
    return redirect(url_for('biometric_settings'))


@app.route('/biometrie/synchroniser',methods=['POST'])
@roles('TECHNICIEN')
def biometric_sync():
    try:
        now=datetime.now()
        cfg=biometric_device_config()
        last=cfg['last_sync_at']
        start=datetime.fromisoformat(last)-timedelta(minutes=5) if last else now-timedelta(days=31)
        search_id=secrets.token_hex(8)
        all_items=[]; position=0; total_matches=None
        for _page in range(10):
            payload={'AcsEventCond':{'searchID':search_id,'searchResultPosition':position,'maxResults':100,'major':0,'minor':0,'startTime':start.strftime('%Y-%m-%dT%H:%M:%S'),'endTime':now.strftime('%Y-%m-%dT%H:%M:%S')}}
            response=biometric_request('POST','/ISAPI/AccessControl/AcsEvent?format=json',json=payload,headers={'Content-Type':'application/json'})
            data=response.json(); block=data.get('AcsEvent',data)
            page_items=block.get('InfoList',[]) if isinstance(block,dict) else []
            if isinstance(page_items,dict): page_items=[page_items]
            if not page_items: break
            all_items.extend(page_items); position+=len(page_items)
            try: total_matches=int(block.get('totalMatches',position))
            except (TypeError,ValueError): total_matches=position
            if position>=total_matches or len(page_items)<100: break
        imported=0; unmatched=0; unclassified=0
        for item in all_items:
            result=biometric_import_event(item)
            if result=='IMPORTÉ': imported+=1
            elif result=='NON_ASSOCIÉ': unmatched+=1
            elif result=='STATUT À VÉRIFIER': unclassified+=1
        db().execute('UPDATE biometric_device SET last_sync_at=?,last_sync_status=?,updated_at=? WHERE id=1',(now.isoformat(timespec='seconds'),f'Synchronisé : {imported} · non associés : {unmatched} · statut à vérifier : {unclassified}',now.isoformat(timespec='seconds')))
        db().commit(); log('BIOMETRIC_SYNC','biometric_device',1,{'received':len(all_items),'imported':imported,'unmatched':unmatched,'unclassified':unclassified})
        flash(f'Synchronisation terminée : {imported} pointage(s) importé(s), {unmatched} non associé(s), {unclassified} statut(s) à vérifier.')
    except Exception as exc:
        db().rollback()
        db().execute('UPDATE biometric_device SET last_sync_status=?,updated_at=? WHERE id=1',('ERREUR : '+str(exc)[:220],datetime.now().isoformat(timespec='seconds'))); db().commit()
        log('BIOMETRIC_SYNC','biometric_device',1,{'result':'ERROR','error':str(exc)[:220]})
        flash('Synchronisation impossible : '+str(exc))
    return redirect(url_for('biometric_settings'))


@app.route('/biometrie/employe/<int:user_id>/envoyer',methods=['POST'])
@roles('TECHNICIEN')
def biometric_push_employee(user_id):
    user=db().execute('SELECT * FROM users WHERE id=? AND active=1',(user_id,)).fetchone()
    if not user: abort(404)
    try:
        biometric_send_employee_record(user)
        flash(f"Compte de {user['full_name']} transmis au terminal. Il reste à enregistrer son empreinte directement sur le lecteur avec l’identifiant {user['id']}.")
    except Exception as exc:
        log('BIOMETRIC_EMPLOYEE_PUSH','user',user_id,{'result':'ERROR','error':str(exc)[:220]})
        flash('Envoi au terminal impossible : '+str(exc))
    return redirect(url_for('biometric_settings'))


def can_permission(key):
    if not getattr(g,'user',None): return False
    if key=='messages' and g.user['role'] not in ('TECHNICIEN','DIRECTION','RH','CHARGE_MARKETING'): return False
    override=user_permission(g.user['id'],key)
    if override is not None: return override
    defaults={
      'invoices':('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER'),
      'sales':('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','CAISSIER'),
      'stock':('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT','MAGASINIER','IGF'),
      'attendance':('TECHNICIEN','DIRECTION','RH','GERANT_GENERAL','IGF','CHARGE_MARKETING','GERANT','MAGASINIER','CAISSIER'),
      'messages':('TECHNICIEN','DIRECTION','RH','CHARGE_MARKETING'),
      'reports':('TECHNICIEN','DIRECTION','GERANT_GENERAL','GERANT')
    }
    return g.user['role'] in defaults.get(key,())

@app.context_processor
def inject():
    profile=None; branding=None
    try:
        branding=db().execute('SELECT * FROM app_branding WHERE id=1').fetchone()
        if getattr(g,'user',None): profile=db().execute('SELECT * FROM invoice_profile WHERE id=1').fetchone()
    except sqlite3.OperationalError:
        pass
    if getattr(g,'user',None) and not session.get('csrf_token'): session['csrf_token']=secrets.token_urlsafe(32)
    return {'current_user': getattr(g,'user',None), 'sites_all': SITES, 'invoice_profile': profile, 'app_branding': branding, 'csrf_token':session.get('csrf_token',''), 'can_permission':can_permission}

@app.errorhandler(Exception)
def log_unhandled_error(error):
    # Keep a detailed local diagnostic without exposing credentials or internals in the browser.
    from werkzeug.exceptions import HTTPException
    if isinstance(error, HTTPException):
        return error
    log_dir = os.path.join(BASE, 'logs')
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, 'application_errors.log')
    incident = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    try:
        with open(log_path, 'a', encoding='utf-8') as handle:
            handle.write('\n' + '=' * 72 + '\n')
            handle.write(f'INCIDENT {incident}\n')
            handle.write(f'METHOD={request.method} PATH={request.path} ENDPOINT={request.endpoint}\n')
            handle.write(traceback.format_exc())
            handle.write('\n')
    except OSError:
        app.logger.exception('Impossible d’écrire le journal de diagnostic')
    app.logger.exception('Erreur interne ZÉNITH GESTION — incident %s', incident)
    return (f'Erreur interne ZÉNITH GESTION. Référence : {incident}. '
            'Le détail technique est conservé dans logs/application_errors.log.'), 500


@app.errorhandler(403)
def forbidden_action(error):
    if request.path.startswith('/api/'):
        return jsonify({'ok':False,'message':'Merci ☺️ cette action ne t’est pas attribuée 🙏'}),403
    flash('Merci ☺️ cette action ne t’est pas attribuée 🙏')
    return redirect(request.referrer or url_for('home')) if session.get('uid') else redirect(url_for('login'))


if __name__=='__main__':
    init_db()
    try:
        from waitress import serve
        serve(app, host=os.environ.get('ZENITH_HOST','0.0.0.0'), port=int(os.environ.get('PORT','5000')), threads=12)
    except ImportError:
        # Development fallback only. INSTALLER_ZENITH.bat installs Waitress.
        app.run(host=os.environ.get('ZENITH_HOST','0.0.0.0'),port=int(os.environ.get('PORT','5000')),debug=False, threaded=True)
