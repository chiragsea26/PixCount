"""Cooperative Windows handoff between launchers for the same counter."""
import hashlib
import msvcrt
from pathlib import Path
import time


class Instance:
    def __init__(self, folder, database):
        key=hashlib.sha256(str(Path(database).resolve()).casefold().encode()).hexdigest()[:16]
        self.file=open(Path(folder)/('.counter-'+key+'.lock'),'a+b',buffering=0)

    def acquire(self):
        # Byte 0 belongs to the running process. Byte 1 serializes launchers.
        f=self.file
        f.seek(1)
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise RuntimeError('A counter restart is already in progress.') from exc
        try:
            deadline=time.monotonic()+25
            notified=False
            while True:
                f.seek(0)
                try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                except OSError:
                    if not notified:
                        print('Closing the previous counter and saving progress...',flush=True)
                        f.write(b'  restart')
                        notified=True
                    if self.request()=='blocked' or time.monotonic()>deadline:
                        raise RuntimeError('Previous counter could not close. Check its window and save any unfinished count.')
                    time.sleep(.15)
                else:
                    return
        finally:
            f.truncate(2)
            f.seek(1)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

    def request(self):
        self.file.seek(2)
        return self.file.read().strip().decode('ascii',errors='ignore')

    def blocked(self):
        self.file.truncate(2)
        self.file.write(b'blocked')

    def restarting(self):
        return self.request()=='restart'
