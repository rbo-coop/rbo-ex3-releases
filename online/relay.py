"""Temporary Pinggy game relay for an explicitly selected online session."""
import atexit, os, queue, re, shutil, subprocess, sys, threading

_ANSI_RE=re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
_active_stop=None

def stop_current():
    global _active_stop
    fn=_active_stop
    _active_stop=None
    if fn:
        try:fn()
        except Exception:pass

def _ensure_relay_key(ssh_bin):
    """Create a throwaway per-app SSH key (empty passphrase) so we never touch ~/.ssh."""
    key_path=os.path.join('work','lan60','relay_key')
    if os.path.isfile(key_path):
        return key_path
    keygen=os.path.join(os.path.dirname(ssh_bin),'ssh-keygen.exe' if sys.platform=='win32' else 'ssh-keygen')
    if not os.path.isfile(keygen):
        keygen=shutil.which('ssh-keygen')
    if not keygen:
        return None
    kw={'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0x08000000)} if sys.platform=='win32' else {}
    try:
        r=subprocess.run([keygen,'-t','ed25519','-N','','-C','rbo-ex3-relay','-q','-f',key_path],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         timeout=10,**kw)
        if r.returncode==0 and os.path.isfile(key_path):
            try:os.chmod(key_path,0o600)
            except OSError:pass
            return key_path
    except Exception:
        pass
    return None

def _ensure_empty_askpass():
    """Create a tiny askpass helper returning an empty password for Pinggy's free tier."""
    if sys.platform=='win32':
        p=os.path.abspath(os.path.join('work','lan60','relay_ask.cmd'))
        if not os.path.isfile(p):
            with open(p,'w',encoding='ascii',newline='\r\n') as f:
                f.write('@echo off\n')
    else:
        p=os.path.abspath(os.path.join('work','lan60','relay_ask.sh'))
        if not os.path.isfile(p):
            with open(p,'w',encoding='ascii') as f:
                f.write('#!/bin/sh\necho\n')
            try:os.chmod(p,0o700)
            except OSError:pass
    return p

def expose(port):
    # No user SSH config, credentials or agent forwarding. Only the game socket.
    if sys.platform=='win32':
        win_ssh=r'C:\Windows\System32\OpenSSH\ssh.exe'
        ssh_bin=win_ssh if os.path.isfile(win_ssh) else (shutil.which('ssh') or win_ssh)
        kw={'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0x08000000)}
    else:
        ssh_bin='/usr/bin/ssh'
        kw={}
    os.makedirs('work/lan60',exist_ok=True)
    known_hosts=os.path.join('work','lan60','relay_hosts')
    relay_key=_ensure_relay_key(ssh_bin)
    askpass=_ensure_empty_askpass()
    env=dict(os.environ,SSH_ASKPASS=askpass,SSH_ASKPASS_REQUIRE='force',DISPLAY='none')
    last_err=''
    # Try free.pinggy.io first, then a.pinggy.io (Pinggy's alternate edge) if auth is rejected.
    # Allow none -> throwaway pubkey -> empty password via SSH_ASKPASS without touching ~/.ssh.
    attempts=[('guest@free.pinggy.io',False),('guest@free.pinggy.io',True),('guest@a.pinggy.io',True)]
    for target,allow_auth in attempts:
        args=[ssh_bin,'-F','none','-T','-p','443']
        opts=['IgnoreUnknown=GSSAPIAuthentication,KbdInteractiveAuthentication,IdentityAgent,ControlMaster,ControlPath,PermitLocalCommand,Tunnel,GatewayPorts,IdentitiesOnly',
              'IdentityAgent=none','IdentitiesOnly=yes',
              'KbdInteractiveAuthentication=no','GSSAPIAuthentication=no',
              'ForwardAgent=no','ForwardX11=no','RequestTTY=no','PermitLocalCommand=no',
              'ControlMaster=no','ControlPath=none','Tunnel=no','GatewayPorts=no',
              'StrictHostKeyChecking=accept-new',f'UserKnownHostsFile={known_hosts}',
              'ConnectTimeout=10','ExitOnForwardFailure=yes',
              'ServerAliveInterval=10','ServerAliveCountMax=3']
        if allow_auth:
            if relay_key:
                args+=['-i',relay_key]
                opts+=['PubkeyAuthentication=yes']
            else:
                opts+=['PubkeyAuthentication=no']
            opts+=['PasswordAuthentication=yes','NumberOfPasswordPrompts=1',
                   'PreferredAuthentications=publickey,password']
        else:
            opts+=['BatchMode=yes','PubkeyAuthentication=no','PasswordAuthentication=no']
        for option in opts:
            args+=['-o',option]
        args+=['-R',f'0:127.0.0.1:{int(port)}',target]
        print(f'[relay] starting {ssh_bin} -> {target} (auth={allow_auth})',file=sys.stderr,flush=True)
        try:
            proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT,text=True,errors='replace',env=env,**kw)
        except OSError as e:
            raise RuntimeError(f'Could not start the online relay ({ssh_bin}: {e}).') from e
        def stop(p=proc):
            if p.poll() is None:
                p.terminate()
                try:p.wait(2)
                except subprocess.TimeoutExpired:p.kill();p.wait()
        result=queue.Queue()
        tail=[]
        def read(p=proc,q=result,t=tail):
            for raw_line in p.stdout:
                line=_ANSI_RE.sub('',raw_line).strip()
                if line:
                    t.append(line)
                    if len(t)>12:del t[0]
                match=re.search(r'https://[a-z0-9-]+[.]free[.]pinggy[.]net(?=[/\s]|$)',line)
                if match:q.put(match.group())
            q.put(None)
        reader=threading.Thread(target=read,daemon=True)
        reader.start()
        try:url=result.get(timeout=20)
        except queue.Empty:url=None
        if url:
            global _active_stop
            _active_stop=stop
            atexit.register(stop)
            try:os.chmod(known_hosts,0o600)
            except OSError:pass
            return url
        rc=proc.poll()
        stop()
        reader.join(timeout=1)
        detail=''
        for ln in tail:
            if any(k in ln.lower() for k in ('error','bad ','denied','refused','could not','failed','timeout','timed out','changed','cannot','unable','unsupported')):
                detail=ln;break
        if not detail and tail:detail=tail[-1]
        print(f'[relay] failed {target} (rc={rc}):',file=sys.stderr,flush=True)
        for ln in tail:
            print(f'[relay]   {ln}',file=sys.stderr,flush=True)
        last_err=f'SSH ({ssh_bin}): {detail}' if detail else f'SSH ({ssh_bin}) exited with code {rc}.'
        # Only retry auth/alternate host on permission denied or auth failure
        if 'denied' not in detail.lower() and 'auth' not in detail.lower():
            break
    raise RuntimeError('Could not create a temporary Pinggy room. Check the connection and try again.\n\n'+last_err)
