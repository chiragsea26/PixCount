"""Project paths shared by the launchers and application modules."""
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
MODELS = ROOT / 'models'
WEB = ROOT / 'web'
CERT_SCRIPT = ROOT / 'scripts' / 'cert.ps1'

# The browser scripts share one scope and must load in this order.
CLIENT_SCRIPTS = tuple(WEB / 'js' / f'{name}.js' for name in (
    'geometry', 'app', 'workflows', 'production', 'navigation'
))
WEB_FILES = {
    '/': (WEB / 'index.html', 'text/html'),
    '/camera': (WEB / 'camera.html', 'text/html'),
    '/style.css': (WEB / 'css' / 'style.css', 'text/css'),
    **{'/' + script.name: (script, 'text/javascript') for script in CLIENT_SCRIPTS},
}
