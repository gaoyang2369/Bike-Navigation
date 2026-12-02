import json
import subprocess
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
import psutil
from services.api.app import create_app
from scripts.start_app import lan_addresses, stop_tree


def test_frontend_mount_and_missing_build(tmp_path):
    dist = tmp_path/'dist'
    with TestClient(create_app(tmp_path,web_dist=dist)) as client:
        response = client.get('/')
        assert response.status_code==503 and 'npm run build' in response.text
        assert client.get('/debug/m0').status_code==200
    (dist/'assets').mkdir(parents=True)
    (dist/'index.html').write_text('<html><div id="root"></div><script src="/assets/app.js"></script></html>')
    (dist/'assets/app.js').write_text('console.log("test fixture")')
    (dist/'assets/app.css').write_text('body{margin:0}')
    with TestClient(create_app(tmp_path,web_dist=dist)) as client:
        assert client.get('/').status_code==200 and 'id="root"' in client.get('/').text
        assert 'javascript' in client.get('/assets/app.js').headers['content-type']
        assert 'text/css' in client.get('/assets/app.css').headers['content-type']
        assert client.get('/assets/no-such.js').status_code==404
        assert client.get('/assets/%2e%2e/%2e%2e/AGENTS.md').status_code==404
        assert client.get('/api/v1/routes/no-such').status_code==404


def test_lan_selection_rejects_virtual_and_prefers_wlan():
    adapters = [
        dict(Name='Ethernet',Physical=True,Addresses=['192.168.1.20']),
        dict(Name='WLAN',Physical=True,Addresses=['10.0.0.8','198.18.0.1','127.0.0.1','169.254.1.1','::1']),
        dict(Name='vEthernet (WSL)',Addresses=['172.20.0.1']),
        dict(Name='Clash TUN',Addresses=['198.18.0.1']),
        dict(Name='Other',Physical=False,Addresses=['10.0.1.1']),
    ]
    assert lan_addresses(adapters)==[(0,'WLAN','10.0.0.8'),(1,'Ethernet','192.168.1.20')]


def test_owned_process_tree_cleanup(tmp_path):
    # Actual helper tree, including Windows venv launchers. Never touch other apps.
    pidfile = tmp_path/'child.json'
    code = "import subprocess,sys,time,json; from pathlib import Path; child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); Path(sys.argv[1]).write_text(json.dumps(child.pid)); time.sleep(60)"
    proc = subprocess.Popen([sys.executable,'-c',code,str(pidfile)],
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform=='win32' else 0)
    child_id = None
    try:
        for _ in range(100):
            if pidfile.exists():
                child_id = json.loads(pidfile.read_text()); break
            time.sleep(.02)
        assert child_id is not None
    finally:
        stop_tree(proc)
    assert proc.poll() is not None
    assert not psutil.pid_exists(child_id)
