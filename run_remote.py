"""Launch ZENITH on MOBUTU III through a free temporary Cloudflare Quick Tunnel.
This is a convenience/testing tunnel, not a permanent production hostname.
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data'
DATA.mkdir(exist_ok=True)
URL_FILE = DATA / 'public_url.txt'


def find_cloudflared():
    candidates = [shutil.which('cloudflared')]
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA', '')
        program = os.environ.get('ProgramFiles', r'C:\Program Files')
        candidates += [
            str(Path(local) / 'Microsoft' / 'WinGet' / 'Links' / 'cloudflared.exe'),
            str(Path(program) / 'cloudflared' / 'cloudflared.exe'),
        ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def main():
    cloudflared = find_cloudflared()
    if not cloudflared:
        print('cloudflared est introuvable.')
        print('Installez-le avec windows\\INSTALLER_CLOUDFLARED.bat, puis relancez ce fichier.')
        return 2

    tunnel = subprocess.Popen(
        [cloudflared, 'tunnel', '--no-autoupdate', '--url', 'http://127.0.0.1:5000'],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding='utf-8', errors='replace', bufsize=1
    )
    public_url = None
    deadline = time.time() + 90
    try:
        while time.time() < deadline and tunnel.poll() is None:
            line = tunnel.stdout.readline()
            if line:
                print(line.rstrip())
                match = re.search(r'https://[a-z0-9-]+\.trycloudflare\.com', line, re.I)
                if match:
                    public_url = match.group(0)
                    break
            else:
                time.sleep(0.2)
        if not public_url:
            print('Aucun lien public reçu. Vérifiez Internet et Cloudflared, puis réessayez.')
            return 3

        URL_FILE.write_text(public_url, encoding='utf-8')
        env = os.environ.copy()
        env['ZENITH_PUBLIC_URL'] = public_url
        env['ZENITH_HTTPS_ONLY'] = '1'
        env['ZENITH_HOST'] = '127.0.0.1'
        print('\n' + '=' * 68)
        print('LIEN ZENITH GESTION : ' + public_url)
        print('Lien valable tant que ce tunnel fonctionne. Il peut changer au prochain démarrage.')
        print('Vous pouvez envoyer ce lien aux utilisateurs avec le bouton WhatsApp de ZENITH.')
        print('Ne fermez pas cette fenêtre pendant les heures de travail.')
        print('=' * 68 + '\n')
        server = subprocess.Popen([sys.executable, str(BASE / 'run_server.py')], cwd=str(BASE), env=env)
        try:
            while tunnel.poll() is None and server.poll() is None:
                line = tunnel.stdout.readline()
                if line:
                    print(line.rstrip())
                else:
                    time.sleep(0.2)
            if server.poll() is not None:
                print('Le serveur ZENITH s’est arrêté. Consultez logs/server.log.')
                return int(server.returncode or 0)
            return int(tunnel.returncode or 0)
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
    except KeyboardInterrupt:
        print('\nArrêt demandé. Le lien distant ne sera plus disponible.')
        return 0
    finally:
        if tunnel.poll() is None:
            tunnel.terminate()
            try:
                tunnel.wait(timeout=10)
            except subprocess.TimeoutExpired:
                tunnel.kill()
        try:
            URL_FILE.unlink(missing_ok=True)
        except OSError:
            pass


if __name__ == '__main__':
    raise SystemExit(main())
