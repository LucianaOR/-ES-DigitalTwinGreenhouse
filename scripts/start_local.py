"""Inicia dashboard e backend em loopback e abre uma sessão local de utilização única."""
from __future__ import annotations

import os
import errno
import getpass
import warnings
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'http://127.0.0.1:5173'


def port_owners(port: int) -> list[tuple[str, str]]:
    """Lê apenas PID e nome do executável; nunca argumentos ou ambiente."""
    try:
        result = subprocess.run(['lsof', '-nP', f'-iTCP:{port}', '-sTCP:LISTEN', '-Fpc'],
                                capture_output=True, text=True, timeout=3, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    owners: list[tuple[str, str]] = []
    pid = None
    for line in result.stdout.splitlines():
        if line.startswith('p') and line[1:].isdigit():
            pid = line[1:]
        elif line.startswith('c') and pid:
            name = ''.join(ch for ch in line[1:] if ch.isprintable())[:100]
            owners.append((pid, name or 'desconhecido'))
            pid = None
    return owners


def require_free(port: int) -> None:
    with socket.socket() as sock:
        try:
            sock.bind(('127.0.0.1', port))
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise SystemExit(f'Não foi possível verificar a porta local {port}: {error.strerror or "erro do sistema"}.') from None
            owners = port_owners(port)
            if owners:
                details = ', '.join(f'{name} (PID {pid})' for pid, name in owners)
                raise SystemExit(f'A porta local {port} está ocupada por {details}. Não foi terminado nenhum processo.') from None
            raise SystemExit(f'A porta local {port} está ocupada; não foi possível identificar o processo. Consulte lsof -nP -iTCP:{port} -sTCP:LISTEN. Nenhum processo foi terminado.') from None


def configure_mqtt(env: dict[str, str]) -> None:
    """Usa credenciais existentes; solicita apenas os campos ausentes num terminal."""
    if env.get('MQTT_AUTOSTART', 'true').lower() == 'false':
        print('MQTT_AUTOSTART=false: a ligação MQTT está desativada neste arranque.')
        return
    username = env.get('MQTT_USERNAME', '').strip()
    password = env.get('MQTT_PASSWORD', '')
    if username and password:
        return
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        missing = ', '.join(k for k, value in (('MQTT_USERNAME', username), ('MQTT_PASSWORD', password)) if not value)
        raise SystemExit(f'Falta configurar {missing}; inicie num terminal interativo ou forneça as variáveis de ambiente em privado.')
    if not username:
        print('MQTT_USERNAME não está definida; indique o utilizador MQTT existente.')
        try:
            username = input('Utilizador MQTT: ').strip()
        except EOFError:
            raise SystemExit('Não foi possível ler o utilizador MQTT; arranque cancelado.') from None
        if not username:
            raise SystemExit('Utilizador MQTT vazio; arranque cancelado.')
        env['MQTT_USERNAME'] = username
    if not password:
        print('MQTT_PASSWORD não está definida; indique a password MQTT existente (a introdução não será mostrada).')
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                password = getpass.getpass('Password MQTT: ')
        except (getpass.GetPassWarning, EOFError, OSError):
            raise SystemExit('Não foi possível ler a password sem a mostrar; arranque cancelado.') from None
        if not password:
            raise SystemExit('Password MQTT vazia; arranque cancelado.')
        env['MQTT_PASSWORD'] = password


def wait_for(url: str, process: subprocess.Popen, timeout: int = 30) -> None:
    for _ in range(timeout * 10):
        if process.poll() is not None:
            raise RuntimeError('Um serviço terminou antes de estar pronto.')
        try:
            with urllib.request.urlopen(url, timeout=.5) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(.1)
    raise RuntimeError('Tempo de espera esgotado ao iniciar os serviços.')


def main() -> None:
    require_free(5001)
    require_free(5173)
    bootstrap = secrets.token_urlsafe(32)
    backend_env = os.environ.copy()
    configure_mqtt(backend_env)
    backend_env['GREENTWIN_BOOTSTRAP_TOKEN'] = bootstrap
    backend_env['GREENTWIN_CONTROL_ORIGIN'] = ORIGIN
    # O acesso legado por token não é necessário no lançamento com sessão.
    backend_env.pop('GREENTWIN_CONTROL_TOKEN', None)
    frontend_env = {k: v for k, v in os.environ.items() if not k.startswith('MQTT_') and k not in ('GREENTWIN_BOOTSTRAP_TOKEN', 'GREENTWIN_CONTROL_TOKEN')}
    processes: list[subprocess.Popen] = []
    try:
        backend = subprocess.Popen([sys.executable, '-m', 'flask', '--app', 'backend.app:create_app', 'run', '--host', '127.0.0.1', '--port', '5001'], cwd=ROOT, env=backend_env)
        processes.append(backend)
        wait_for('http://127.0.0.1:5001/api/v1/health', backend)
        frontend = subprocess.Popen([str(ROOT / 'frontend' / 'node_modules' / '.bin' / 'vite'), '--host', '127.0.0.1', '--port', '5173', '--strictPort'], cwd=ROOT / 'frontend', env=frontend_env)
        processes.append(frontend)
        wait_for(ORIGIN, frontend)
        if not webbrowser.open(f'{ORIGIN}/#greentwin_start={bootstrap}'):
            raise RuntimeError('Não foi possível abrir o navegador para iniciar a sessão local.')
        print('GreenTwin iniciado localmente. Mantenha este terminal aberto; Ctrl+C termina os serviços.')
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        raise RuntimeError('Um dos serviços terminou.')
    except KeyboardInterrupt:
        pass
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for process in reversed(processes):
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == '__main__':
    main()
