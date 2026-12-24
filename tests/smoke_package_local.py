"""Run the extracted application, with disposable databases outside the payload."""
import hashlib
import json
import os
import secrets
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


def request(path, token=None, payload=None):
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    body = None if payload is None else json.dumps(payload).encode()
    if body is not None:
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request('http://127.0.0.1:5000' + path, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=2) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def main(directory):
    app = directory / 'app'
    before = {p.relative_to(app): hashlib.sha256(p.read_bytes()).digest() for p in app.rglob('*') if p.is_file()}
    with tempfile.TemporaryDirectory() as data:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('GASTOS_', 'CONNECTIONSTRINGS__'))}
        env.update(GASTOS_READ_TOKEN=secrets.token_hex(32), GASTOS_ADMIN_TOKEN=secrets.token_hex(32),
                   ConnectionStrings__DefaultConnection=f'Data Source={data}/residencial.db',
                   ConnectionStrings__AuxiliarPj=f'Data Source={data}/pj.db')
        def start():
            try:
                request('/api/health')
            except OSError:
                pass
            else:
                raise RuntimeError('Porta 5000 ocupada; teste não executado.')
            process = subprocess.Popen(['dotnet', 'ControladorGastos.dll'], cwd=app, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **({'umask': 0} if sys.platform == 'linux' else {}))
            try:
                for _ in range(40):
                    if process.poll() is not None:
                        raise RuntimeError('Aplicação encerrou antes de iniciar.')
                    try:
                        if request('/api/health')[0] == 200:
                            return process
                    except OSError:
                        pass
                    time.sleep(.5)
                raise RuntimeError('Aplicação não iniciou.')
            except BaseException:
                process.terminate(); process.wait(timeout=10); raise
        def stop(process):
            process.terminate(); process.wait(timeout=10)
        def assert_private_databases():
            if sys.platform != 'linux':
                return
            directory = Path(data)
            assert (directory / 'residencial.db').is_file() and (directory / 'pj.db').is_file()
            for path in directory.iterdir():
                assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0, f'Banco ou auxiliar com permissões de grupo/outros: {path.name}'
        process = start()
        try:
            assert request('/')[0] == 200 and request('/financeiro.html')[0] == 200
            assert request('/api/pessoas')[0] == 401 and request('/api/pj/lancamentos')[0] == 401
            assert request('/api/pessoas', env['GASTOS_READ_TOKEN'], {'nome':'Fixture', 'idade':30})[0] == 403
            status, body = request('/api/pessoas', env['GASTOS_ADMIN_TOKEN'], {'nome':'Fixture', 'idade':30})
            assert status == 201
            person = json.loads(body)['id']
            assert request('/api/transacoes', env['GASTOS_ADMIN_TOKEN'], {'descricao':'Fixture', 'valor':12.34, 'tipo':'DESPESA', 'pessoaId':person})[0] == 201
            pj_fixture = {'descricao':'Fixture PJ', 'tipo':'RECEITA', 'categoria':'Fixture', 'valor':20.31, 'competencia':'2026-10-01'}
            assert request('/api/pj/lancamentos', env['GASTOS_READ_TOKEN'], pj_fixture)[0] == 403
            status, body = request('/api/pj/lancamentos', env['GASTOS_ADMIN_TOKEN'], pj_fixture)
            assert status == 201
            pj_id = json.loads(body)['id']
            assert_private_databases()
        finally:
            stop(process)
        process = start()
        try:
            status, body = request('/api/transacoes', env['GASTOS_READ_TOKEN'])
            assert status == 200 and len(json.loads(body)) == 1 and json.loads(body)[0]['valor'] == 12.34
            status, body = request('/api/pj/lancamentos?ano=2026&mes=10', env['GASTOS_READ_TOKEN'])
            assert status == 200 and json.loads(body)['total'] == 1
            assert json.loads(body)['items'][0]['id'] == pj_id and json.loads(body)['items'][0]['valor'] == 20.31
            status, body = request(f'/api/pj/lancamentos/{pj_id}/historico', env['GASTOS_READ_TOKEN'])
            assert status == 200 and json.loads(body)['items'][0]['acao'] == 'CRIACAO'
            assert_private_databases()
        finally:
            stop(process)
        assert (Path(data) / 'residencial.db').is_file() and (Path(data) / 'pj.db').is_file()
        assert_private_databases()
    after = {p.relative_to(app): hashlib.sha256(p.read_bytes()).digest() for p in app.rglob('*') if p.is_file()}
    assert after == before, 'Arquivos da aplicação alterados'
    print('Pacote: HTML, saúde, 401/403, criação, reinício e persistência, payload imutável.')

if __name__ == '__main__': main(Path(sys.argv[1]).resolve())
