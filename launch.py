"""Validate the local installation before starting either interface."""
from pathlib import Path
from datetime import date
import hashlib
import logging
from logging.handlers import RotatingFileHandler
import os
import runpy
import sqlite3
import sys
import tempfile

from counter_app.paths import ROOT as BASE, PACKAGE, WEB, WEB_FILES, CERT_SCRIPT
MODELS={
    'coco.names':'634a1132eb33f8091d60f2c346ababe8b905ae08387037aed883953b7329af84',
    'yolov4-tiny.cfg':'f858e3724962eedf3ac44e3b6cb3f0c3d9ed067c306bb831f539c578b924c90e',
    'yolov4-tiny.weights':'cf9fbfd0f6d4869b35762f56100f50ed05268084078805f0e7989efe5bb8ca87'
}


def backup(source,directory):
    directory.mkdir(exist_ok=True)
    destination=directory/('counter-'+date.today().isoformat()+'.sqlite3')
    data=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)
    try:
        if data.execute('PRAGMA quick_check').fetchone()!=('ok',):
            raise RuntimeError('Database check failed. Preserve the original and review the backups folder.')
        if destination.exists():return destination
        with tempfile.NamedTemporaryFile(dir=directory,delete=False,suffix='.snapshot') as f:
            tmp=Path(f.name)
        try:
            copy=sqlite3.connect(tmp)
            try:
                data.backup(copy)
                if copy.execute('PRAGMA quick_check').fetchone()!=('ok',):
                    raise RuntimeError('Backup validation failed.')
            finally:copy.close()
            tmp.replace(destination)
        finally:tmp.unlink(missing_ok=True)
    finally:data.close()
    return destination


def check(cloud=False):
    if sys.version_info<(3,12):raise RuntimeError('Use Python 3.12 or later.')
    web=cloud or '--mobile' in sys.argv
    if web:os.environ['OPENCV_IO_MAX_IMAGE_PIXELS']='4194304'
    import cv2, numpy
    if not web:
        import tkinter
        from PIL import ImageTk
    for name,expected in MODELS.items():
        with (BASE/'models'/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=expected:
                raise RuntimeError('Unexpected model file. Restore the original '+name+' before running.')
    modules=['detection','reporting','storage','counter','smart']
    if cloud:modules.append('cloud')
    else:modules.extend(('lifecycle','desktop','visuals','workspace_ui','tracking','measurement'))
    required=[PACKAGE / f'{name}.py' for name in modules]
    required.extend(path for path, _ in WEB_FILES.values())
    required.append(WEB/'login.html' if cloud else CERT_SCRIPT)
    for path in required:
        if not path.is_file():raise RuntimeError(f'Missing application file {path.relative_to(BASE)}')
    if os.getenv('COUNTER_DB')!=':memory:':
        source=Path(os.getenv('COUNTER_DB','counter.sqlite3')).resolve()
        if source.exists():backup(source,source.parent/'backups')


if __name__=='__main__':
    os.chdir(BASE)
    cloud='--cloud' in sys.argv or os.getenv('RENDER')=='true'
    logging.basicConfig(level=logging.WARNING,format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler()] if cloud else [RotatingFileHandler('counter.log',maxBytes=512000,backupCount=2,encoding='utf-8')])
    try:
        check(cloud)
        print('Installation check passed.',flush=True)
        if cloud and '--check' not in sys.argv:
            from counter_app.cloud import serve
            serve()
        elif '--check' not in sys.argv:
            instance=None
            if '--test' not in sys.argv and os.getenv('COUNTER_DB')!=':memory:':
                from counter_app.lifecycle import Instance
                instance=Instance(BASE,os.getenv('COUNTER_DB','counter.sqlite3'))
                instance.acquire()
            runpy.run_module('counter_app.counter' if '--mobile' in sys.argv else 'counter_app.desktop',
                           init_globals={'instance':instance},run_name='__main__')
    except KeyboardInterrupt:
        print('Stopped.')
    except Exception as exc:
        logging.exception('Startup failure')
        print('Startup failed.',str(exc))
        if isinstance(exc,ImportError):print('Install dependencies with python -m pip install -r requirements.txt')
        if not cloud:print('Details saved in counter.log')
        sys.exit(1)


