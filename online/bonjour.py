"""Advertise only a human-readable host name. No invitation data in DNS."""
import atexit
import socket
import subprocess
import sys
import time

def advertise(ip):
    if sys.platform == 'win32':
        return None
    alias='rbo.local'
    try:
        proc=subprocess.Popen(['/usr/bin/dns-sd','-P','EX3 LAN','_http._tcp','local.',
                               '8765',alias+'.',ip],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except OSError:
        return None
    def stop():
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    atexit.register(stop)
    time.sleep(1)
    try:
        if proc.poll() is None and set(socket.gethostbyname_ex(alias)[2])=={ip}:
            return alias
    except OSError:
        pass
    stop()
    return None
