#!/usr/bin/env python3
"""F7 debugger probe driver: DOSBox-X debugger runs on the controlling
terminal (ncurses) on Linux, so dosbox-x is run inside a tmux pane and the
debugger screen is read back with `tmux capture-pane -p` (plain text).
Game input goes via xdotool to the SDL window; debugger input via tmux
send-keys to the pane. Fresh-copy rule: only /tmp/fd2-f7v-copy is mounted.
"""
import subprocess, time, sys, os
os.environ['DISPLAY'] = ':99'
HOME = os.path.expanduser('~')
V = f'{HOME}/workspace/fd2_x86/verification/f7-battle'
CAPDIR = f'{V}/debugger-captures'
os.makedirs(CAPDIR, exist_ok=True)
LOGF = f'{HOME}/workspace/fd2_x86/logs/2026-12-03-f7-debugger.log'
CONF = f'{HOME}/workspace/fd2_x86/baseline/dosbox-fd2-f7v.conf'
ORIG = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data')
COPY = '/tmp/fd2-f7v-copy'
SESS = 'f7dbg'

def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOGF, 'a') as f:
        f.write(line + '\n')

def tmux(*args, check=True):
    return subprocess.run(['tmux'] + list(args), capture_output=True, text=True, check=check)

def fresh_copy():
    subprocess.run(['pkill', '-9', '-x', 'dosbox-x'], check=False)
    time.sleep(1)
    subprocess.run(['rm', '-rf', COPY], check=True)
    subprocess.run(['cp', '-a', ORIG, COPY], check=True)
    r = subprocess.run(['diff', '-r', ORIG, COPY], capture_output=True)
    assert r.returncode == 0, 'copy diff failed'
    h = subprocess.run(['sha256sum', COPY + '/FD2.EXE'], capture_output=True, text=True).stdout.split()[0]
    assert h == '8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b', h
    log('FRESH COPY OK sha256=8f4fdf4a...')

def launch(break_start=True):
    tmux('kill-session', '-t', SESS, check=False)
    fresh_copy()
    cmd = ('cd /home/hatch; /lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x '
           + ('-break-start ' if break_start else '')
           + f'-conf {CONF}; echo DOSBOX-EXITED-CODE-$?; sleep 3600')
    env = dict(os.environ, DISPLAY=':99')
    subprocess.run(['tmux', 'new-session', '-d', '-s', SESS, '-x', '220', '-y', '55', cmd],
                   check=True, env=env)
    log(f'TMUX LAUNCH sess={SESS} break_start={break_start}')
    time.sleep(6)

def cap(tag):
    """Capture pane text (with scrollback) to file and print it."""
    r = tmux('capture-pane', '-t', SESS, '-p', '-S', '-500')
    path = f'{CAPDIR}/{tag}.txt'
    with open(path, 'w') as f:
        f.write(r.stdout)
    print(f'--- CAPTURE {tag} -> {path} ---')
    print(r.stdout)
    print(f'--- END CAPTURE {tag} ---')
    return r.stdout

def send(text, wait=1.0):
    """Type a line into the debugger pane and press Enter."""
    tmux('send-keys', '-t', SESS, '-l', text)
    tmux('send-keys', '-t', SESS, 'Enter')
    log(f'DBG> {text}')
    time.sleep(wait)

def sendkey(keyname, wait=0.5):
    """Send a single tmux key (e.g. F5, Tab) to the debugger pane."""
    tmux('send-keys', '-t', SESS, keyname)
    log(f'DBG-KEY {keyname}')
    time.sleep(wait)

def kill():
    tmux('send-keys', '-t', SESS, 'C-c', check=False)
    tmux('kill-session', '-t', SESS, check=False)
    subprocess.run(['pkill', '-9', '-x', 'dosbox-x'], check=False)
    time.sleep(1)
    log('DOSBOX/TMUX KILLED')

if __name__ == '__main__':
    pass
