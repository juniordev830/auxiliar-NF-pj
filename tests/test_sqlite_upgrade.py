"""Exercise the ASP.NET API over fixtures from the pre-migration SQLite schema."""
from contextlib import closing, contextmanager
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import subprocess
import tempfile
import time
import unittest
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1] / "ControladorGastos"
APP = ROOT / "bin" / "Release" / "net8.0" / "ControladorGastos.dll"
APP_CWD = ROOT
BASE_URL = "http://127.0.0.1:5000"
READ_TOKEN = "ci-read-token-for-tests-only-0123456789abcdef"
ADMIN_TOKEN = "ci-admin-token-for-tests-only-0123456789abcdef"
API_STARTUP_SECONDS = 30


def fixture_environment():
    # Never inherit credentials or database paths from the developer machine.
    return {key: value for key, value in os.environ.items()
            if not key.upper().startswith(("GASTOS_", "CONNECTIONSTRINGS__", "KESTREL__",
                                          "ASPNETCORE_KESTREL__", "DOTNET_KESTREL__"))}


def seed_legacy_residential(residential):
    with closing(sqlite3.connect(residential)) as connection, connection:
        connection.executescript("""
            CREATE TABLE Pessoas (
                Id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, Nome TEXT NOT NULL,
                Idade INTEGER NOT NULL, DataCriacao TEXT NOT NULL);
            CREATE TABLE Transacoes (
                Id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, Descricao TEXT NOT NULL,
                Valor TEXT NOT NULL, Tipo TEXT NOT NULL, PessoaId INTEGER NOT NULL,
                DataCriacao TEXT NOT NULL,
                FOREIGN KEY (PessoaId) REFERENCES Pessoas (Id) ON DELETE CASCADE);
            CREATE INDEX IX_Transacoes_PessoaId ON Transacoes (PessoaId);
            INSERT INTO Pessoas VALUES (1, 'Ana', 31, '2026-11-01 00:00:00');
            INSERT INTO Transacoes VALUES (1, 'Transporte', '62.50', 'DESPESA', 1, '2026-11-02 00:00:00');
        """)


def seed_legacy(residential, pj):
    seed_legacy_residential(residential)
    with closing(sqlite3.connect(pj)) as connection, connection:
        connection.executescript("""
            CREATE TABLE Lancamentos (
                Id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, Descricao TEXT NOT NULL,
                Tipo TEXT NOT NULL, Categoria TEXT NOT NULL, Contraparte TEXT NULL,
                Valor TEXT NOT NULL, Competencia TEXT NOT NULL, Vencimento TEXT NULL,
                DataPagamento TEXT NULL, CriadoEm TEXT NOT NULL);
            CREATE INDEX IX_Lancamentos_Competencia ON Lancamentos (Competencia);
            INSERT INTO Lancamentos VALUES (
                7, '=HYPERLINK("https://example.invalid","abrir")', 'RECEITA', 'Serviços',
                '+SUM(1,1)', '1500.75', '2026-11-02 00:00:00', '2026-11-15 00:00:00',
                '2026-11-10 00:00:00', '2026-11-02 00:00:00');
        """)


def api(path, token, *, method="GET", body=None):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps(body).encode() if body is not None else None
    req = Request(BASE_URL + path, data=payload, headers=headers, method=method)
    try:
        response = urlopen(req, timeout=2)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.read()


def request(path):
    status, data = api(path, READ_TOKEN)
    if status != 200:
        raise AssertionError(f"HTTP {status} for {path}")
    return data


@contextmanager
def running_api(log, env, content_root=None):
    command = ["dotnet", str(APP)]
    if content_root is not None:
        command += ["--contentRoot", str(content_root)]
    with log.open("w+b") as output:
        process = subprocess.Popen(command, cwd=APP_CWD, env=env, stdout=output, stderr=output)
        try:
            deadline = time.monotonic() + API_STARTUP_SECONDS
            while time.monotonic() < deadline:
                exit_code = process.poll()
                if exit_code is not None:
                    raise AssertionError(f"API exited before startup (exit code {exit_code}).\n{log.read_text()}")
                if "Now listening on:" in log.read_text():
                    try:
                        request("/api/health")
                    except URLError:
                        pass
                    else:
                        break
                time.sleep(0.125)
            else:
                raise AssertionError(f"API did not become ready within {API_STARTUP_SECONDS}s.\n{log.read_text()}")
            yield
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


class LegacyUpgradeTest(unittest.TestCase):
    def test_signed_identity_and_server_side_household(self):
        import base64
        def encode(raw):
            return base64.urlsafe_b64encode(raw).rstrip(b"=")
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            seed_legacy_residential(directory / "res.db")
            key = directory / "issuer.pem"
            public = directory / "public.pem"
            subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt",
                            "rsa_keygen_bits:2048", "-out", str(key)], check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(public)], check=True)
            issuer = "https://issuer.example.test"
            env = {**fixture_environment(), "GASTOS_JWT__Issuer":issuer, "GASTOS_JWT__Audience":"residential",
                   "GASTOS_JWT__PublicKeyFile":str(public), "GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS":"true",
                   "GASTOS_ADMIN_TOKEN":ADMIN_TOKEN,
                   "GASTOS_READ_TOKEN":READ_TOKEN,
                   "ConnectionStrings__DefaultConnection": f"Data Source={directory / 'res.db'}",
                   "ConnectionStrings__AuxiliarPj": f"Data Source={directory / 'pj.db'}"}
            for name, role, home in (("alice","admin","a"), ("bob","admin","b"), ("reader","read","a")):
                prefix = f"GASTOS_JWT__Accounts__{name}__"
                env[prefix + "Subject"] = name
                env[prefix + "Household"] = home
                env[prefix + "Role"] = role
            def token(subject, **changes):
                claims = dict(iss=issuer, sub=subject, aud="residential", exp=int(time.time())+300,
                              role="admin", household="a")
                claims.update(changes)
                message = encode(b'{"alg":"RS256","typ":"JWT"}') + b"." + encode(json.dumps(claims).encode())
                sig = subprocess.run(["openssl","dgst","-sha256","-sign",str(key)], input=message,
                                     capture_output=True, check=True).stdout
                return (message + b"." + encode(sig)).decode()
            with running_api(directory / "jwt.log", env):
                url = "/api/pessoas"
                invalid_tokens = (
                    ("shared admin", ADMIN_TOKEN), ("shared reader", READ_TOKEN), ("missing", None),
                    ("expired", token("alice", exp=1)), ("other audience", token("alice", aud="other")),
                    ("case mismatch", token("alice", aud="Residential")),
                    ("audience slash", token("alice", aud="residential/")),
                    ("array without exact audience", token("alice", aud=["other", "residential/"])),
                    ("not yet valid", token("alice", nbf=int(time.time())+300, exp=int(time.time())+900)),
                    ("other issuer", token("alice", iss="https://other.example.test")),
                    ("issuer slash", token("alice", iss=issuer + "/")),
                    ("multiple subjects", token("alice", sub=["alice", "bob"])),
                    ("invalid signature", token("alice")+"bad"),
                )
                for name, invalid in invalid_tokens:
                    with self.subTest(invalid=name):
                        self.assertEqual(api(url, invalid)[0], 401)
                self.assertEqual(api(url, token("other"))[0], 403)
                body = {"nome":"Pessoa de teste","idade":33}
                self.assertEqual(api(url, token("reader"), method="POST", body=body)[0], 403)
                # Legacy owner is reserved, even in an exclusive JWT instance.
                self.assertEqual(json.loads(api(url, token("alice"))[1]), [])
                self.assertEqual(api(url + "/1", token("alice"))[0], 404)
                status, data = api(url, token("alice", aud=["other", "residential"]),
                                   method="POST", body={**body, "residencia":"b"})
                self.assertEqual(status, 201)
                person = json.loads(data)["id"]
                self.assertNotIn("residencia", json.loads(data))
                self.assertEqual(len(json.loads(api(url, token("reader"))[1])), 1)
                self.assertEqual(json.loads(api(url, token("bob"))[1]), [])
                detail = f"{url}/{person}"
                self.assertEqual(api(detail, token("reader"))[0], 200)
                self.assertEqual(api(detail, token("reader"), method="DELETE")[0], 403)
                self.assertEqual(api(detail, token("bob"))[0], 404)
                self.assertEqual(api(detail, token("bob"), method="DELETE")[0], 404)
                self.assertEqual(api("/api/pj/lancamentos", token("alice"))[0], 403)
                rows = "/api/transacoes"
                expense = {"descricao":"Teste JWT","valor":12.34,"tipo":"DESPESA","pessoaId":person}
                self.assertEqual(api(rows, token("bob"), method="POST", body=expense)[0], 400)
                status, data = api(rows, token("alice"), method="POST", body=expense)
                self.assertEqual(status, 201)
                transaction = json.loads(data)
                tx = transaction["id"]
                self.assertEqual(api(f"{rows}/{tx}", token("bob"))[0], 404)
                self.assertEqual(json.loads(api(rows + "?pessoaId=" + str(person), token("bob"))[1]), [])
                self.assertEqual(json.loads(api(rows + "/totais/resumo", token("reader"))[1])["totalDespesas"], 12.34)
                self.assertEqual(json.loads(api(rows + "/totais/resumo", token("bob"))[1])["totalDespesas"], 0)
                created = transaction["dataCriacao"]
                month = rows + f"/totais/mensal?ano={created[:4]}&mes={created[5:7]}"
                self.assertEqual(json.loads(api(month, token("reader"))[1])["totalDespesas"], 12.34)
                self.assertEqual(json.loads(api(month, token("bob"))[1])["totalDespesas"], 0)
            with running_api(directory / "jwt-restart.log", env):
                self.assertEqual(len(json.loads(api(rows, token("alice"))[1])), 1)
                self.assertEqual(json.loads(api(rows, token("bob"))[1]), [])
                self.assertEqual(api(detail, token("alice"), method="DELETE")[0], 204)
                self.assertEqual(api(f"{rows}/{tx}", token("alice"))[0], 404)
            with closing(sqlite3.connect(directory / "res.db")) as connection:
                self.assertEqual(connection.execute("SELECT Id, Residencia FROM Pessoas").fetchall(), [(1, "@local")])
                self.assertEqual(connection.execute("SELECT Id, PessoaId FROM Transacoes").fetchall(), [(1, 1)])


    def test_legacy_data_survives_two_app_starts_and_exports(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            residential, pj = directory / "residential.db", directory / "pj.db"
            seed_legacy(residential, pj)
            env = {
                **fixture_environment(),
                "ConnectionStrings__DefaultConnection": f"Data Source={residential}",
                "ConnectionStrings__AuxiliarPj": f"Data Source={pj}",
                "GASTOS_READ_TOKEN": READ_TOKEN,
                "GASTOS_ADMIN_TOKEN": ADMIN_TOKEN,
            }

            for startup in range(2):
                log = directory / f"startup-{startup}.log"
                with running_api(log, env):
                    people = json.loads(request("/api/pessoas"))
                    self.assertEqual([(row["id"], row["nome"]) for row in people], [(1, "Ana")])
                    entries = json.loads(request("/api/transacoes"))
                    self.assertEqual([(row["id"], row["valor"]) for row in entries], [(1, 62.5)])
                    summary = json.loads(request("/api/pj/resumo?ano=2026&mes=11"))
                    self.assertEqual(summary["saldoRealizado"], 1500.75)
                    exported = request("/api/pj/exportar.csv?ano=2026&mes=11").decode("utf-8-sig")
                    rows = list(csv.DictReader(exported.splitlines(), delimiter=";"))
                    self.assertEqual(len(rows), 1)
                    self.assertEqual((rows[0]["Valor"], rows[0]["Pagamento"]), ("1500.75", "2026-11-10"))
                    # Text fields that begin with spreadsheet formulas must be neutralized.
                    self.assertEqual(rows[0]["Descricao"], "'=HYPERLINK(\"https://example.invalid\",\"abrir\")")
                    self.assertEqual(rows[0]["Contraparte"], "'+SUM(1,1)")

            for database, migration in [(residential, "BaselineResidencial"), (pj, "BaselineAuxiliarPj")]:
                with closing(sqlite3.connect(database)) as connection:
                    history = connection.execute('SELECT MigrationId FROM "__EFMigrationsHistory"').fetchall()
                expected = 3 if database == pj else 2
                self.assertEqual(len(history), expected)
                self.assertTrue(any(row[0].endswith(migration) for row in history))
                if database == pj:
                    self.assertTrue(any(row[0].endswith("AuditoriaPj") for row in history))
                    self.assertTrue(any(row[0].endswith("CredenciaisPj") for row in history))

    def test_isolated_household_reads_writes_totals_and_restart(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            seed_legacy_residential(directory / "res.db")
            env = {**fixture_environment(),
                   "ConnectionStrings__DefaultConnection": f"Data Source={directory / 'res.db'}",
                   "ConnectionStrings__AuxiliarPj": f"Data Source={directory / 'pj.db'}",
                   "GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS": "true"}
            tokens = []
            for actor, role, home in (("alice","admin","a"), ("bob","admin","b"), ("reader","read","a"),
                                      ("legacy","admin",None)):
                token = actor + "." + "x" * 40
                tokens.append(token)
                key = f"GASTOS_CREDENCIAIS__{actor}__"
                env[key + "TokenHash"] = hashlib.sha256(token.encode()).hexdigest()
                env[key + "Role"] = role
                if home is not None:
                    env[key + "Household"] = home
                env[key + "ExpiresAt"] = "2099-01-01T00:00:00Z"
            a, b, reader, legacy = tokens
            people, rows = "/api/pessoas", "/api/transacoes"
            with running_api(directory / "households.log", env):
                self.assertEqual(json.loads(api(people, a)[1]), [])
                self.assertEqual(api(people, ADMIN_TOKEN)[0], 401)
                self.assertEqual([item["id"] for item in json.loads(api(people, legacy)[1])], [1])
                self.assertEqual(api(people + "/1", a)[0], 404)
                self.assertEqual(api("/api/pj/lancamentos", legacy)[0], 200)
                self.assertEqual(api("/api/pj/lancamentos", a)[0], 403)
                status, data = api(people, a, method="POST", body={"nome":"Teste","idade":40,"residencia":"b"})
                self.assertEqual(status, 201, data)
                person = json.loads(data)["id"]
                detail = f"{people}/{person}"
                self.assertEqual(api(detail, reader)[0], 200)
                self.assertEqual(api(detail, reader, method="DELETE")[0], 403)
                self.assertEqual(api(detail, b)[0], 404)
                self.assertEqual(api(detail, legacy)[0], 404)
                self.assertEqual(api(detail, b, method="DELETE")[0], 404)
                expense = {"descricao":"teste","valor":15,"tipo":"DESPESA","pessoaId":person}
                self.assertEqual(api(rows, b, method="POST", body=expense)[0], 400)
                status, data = api(rows, a, method="POST", body=expense)
                self.assertEqual(status, 201, data)
                tx = str(json.loads(data)["id"])
                self.assertEqual(api(rows + "/" + tx, b)[0], 404)
                self.assertEqual(json.loads(api(rows + "/totais/resumo", b)[1])["totalDespesas"], 0)
                self.assertEqual(json.loads(api(rows + "/totais/resumo", reader)[1])["totalDespesas"], 15)
            with running_api(directory / "restart.log", env):
                self.assertEqual(json.loads(api(rows, b)[1]), [])
                self.assertEqual(len(json.loads(api(rows, a)[1])), 1)

    def test_individual_credentials_attribute_and_revoke_writes(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            env = {
                **fixture_environment(),
                "ConnectionStrings__DefaultConnection": f"Data Source={directory / 'res.db'}",
                "ConnectionStrings__AuxiliarPj": f"Data Source={directory / 'pj.db'}",
                "GASTOS_READ_TOKEN": READ_TOKEN,
                "GASTOS_ADMIN_TOKEN": ADMIN_TOKEN,
            }
            env["GASTOS_CREDENTIAL_REVOCATIONS_DB"] = str(directory / "revocations.db")
            tokens = {}
            for actor, role, expires in (("operador-01", "admin", "2099-01-01T00:00:00Z"),
                                         ("leitor-02", "read", "2099-01-01T00:00:00Z"),
                                         ("expirado-03", "admin", "2000-01-01T00:00:00Z")):
                token = f"{actor}.{'x' * 40}"
                tokens[actor] = token
                prefix = f"GASTOS_CREDENCIAIS__{actor}__"
                env[prefix + "TokenHash"] = hashlib.sha256(token.encode()).hexdigest()
                env[prefix + "Role"] = role
                env[prefix + "ExpiresAt"] = expires
            admin, reader, expired = tokens.values()
            entries = "/api/pj/lancamentos"
            input_data = {"descricao": "Teste individual", "tipo": "RECEITA", "categoria": "CI",
                          "valor": 12.34, "competencia": "2026-11-01"}
            with running_api(directory / "first.log", env):
                self.assertEqual(api(entries, ADMIN_TOKEN)[0], 401)
                self.assertEqual(api(entries, expired)[0], 401)
                self.assertEqual(api(entries, reader)[0], 200)
                self.assertEqual(api(entries, reader, method="POST", body=input_data)[0], 403)
                status, response = api(entries, admin, method="POST", body=input_data)
                self.assertEqual(status, 201, response)
                entry = json.loads(response)["id"]
                status, history = api(f"{entries}/{entry}/historico", reader)
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(history)["items"][0]["responsavel"], "operador-01")
                self.assertEqual(api("/api/session/logout", admin, method="POST")[0], 204)
                self.assertEqual(api(entries, admin)[0], 401)

            with running_api(directory / "second.log", env):
                self.assertEqual(api(entries, admin)[0], 401)
                self.assertEqual(api(entries, reader)[0], 200)



    def test_revocation_database_survives_restoring_older_financial_data(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            token = "operador-backup." + "x" * 40
            env = {
                **fixture_environment(),
                "ConnectionStrings__DefaultConnection": f"Data Source={directory / 'res.db'}",
                "ConnectionStrings__AuxiliarPj": f"Data Source={directory / 'current.db'}",
                "GASTOS_CREDENTIAL_REVOCATIONS_DB": str(directory / "revocations.db"),
                "GASTOS_CREDENCIAIS__operador-backup__TokenHash": hashlib.sha256(token.encode()).hexdigest(),
                "GASTOS_CREDENCIAIS__operador-backup__Role": "admin",
                "GASTOS_CREDENCIAIS__operador-backup__ExpiresAt": "2099-01-01T00:00:00Z",
            }
            entries = "/api/pj/lancamentos"
            with running_api(directory / "first.log", env):
                self.assertEqual(api(entries, token)[0], 200)
            older_copy = directory / "older.db"
            older_copy.write_bytes((directory / "current.db").read_bytes())
            with running_api(directory / "revoke.log", env):
                self.assertEqual(api("/api/session/logout", token, method="POST")[0], 204)
            env["ConnectionStrings__AuxiliarPj"] = f"Data Source={older_copy}"
            with running_api(directory / "restored.log", env):
                self.assertEqual(api(entries, token)[0], 401)


    def test_startup_requires_separate_revocation_database_from_both_financial_files(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            residential, pj = directory / "res.db", directory / "pj.db"
            token = "operador-separacao." + "x" * 40
            env = {
                **fixture_environment(),
                "ConnectionStrings__DefaultConnection": f"Data Source={residential}",
                "ConnectionStrings__AuxiliarPj": f"Data Source={pj}",
                "GASTOS_CREDENCIAIS__operador-separacao__TokenHash": hashlib.sha256(token.encode()).hexdigest(),
                "GASTOS_CREDENCIAIS__operador-separacao__Role": "admin",
                "GASTOS_CREDENCIAIS__operador-separacao__ExpiresAt": "2099-01-01T00:00:00Z",
            }
            for path in (residential, pj):
                with self.subTest(database=path.name):
                    # Also verifies paths compared after canonicalizing dot-segments.
                    process = subprocess.run(
                        ["dotnet", str(APP)], cwd=APP_CWD,
                        env={**env, "GASTOS_CREDENTIAL_REVOCATIONS_DB":
                             str(directory / "unused" / ".." / path.name)},
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertNotEqual(process.returncode, 0)
                    self.assertIn("arquivo de revogações separado", process.stderr)
                    self.assertFalse(residential.exists())
                    self.assertFalse(pj.exists())

    def test_endpoint_configuration_reload_cannot_change_listener(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            settings = directory / "appsettings.json"
            settings.write_text("{}", encoding="utf-8")
            env = {
                **fixture_environment(),
                "GASTOS_READ_TOKEN": READ_TOKEN,
                "GASTOS_ADMIN_TOKEN": ADMIN_TOKEN,
                "ConnectionStrings__DefaultConnection": f"Data Source={directory / 'res.db'}",
                "ConnectionStrings__AuxiliarPj": f"Data Source={directory / 'pj.db'}",
            }
            log = directory / "reload.log"
            with running_api(log, env, content_root=directory):
                # Simulate a config reload on loopback only, without touching
                # the source or package and without a public network listener.
                settings.write_text(json.dumps({"Kestrel": {"Endpoints": {
                    "Override": {"Url": "http://127.0.0.1:0"}
                }}}), encoding="utf-8")
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline:
                    self.assertNotIn("Binding to endpoints defined", log.read_text())
                    self.assertEqual(api("/api/health", None)[0], 200)
                    time.sleep(0.25)
                self.assertEqual(api("/api/pessoas", READ_TOKEN)[0], 200)
                self.assertEqual(api("/api/pessoas", None)[0], 401)

    def test_startup_rejects_configured_kestrel_endpoint_override(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            residential, pj = directory / "res.db", directory / "pj.db"
            env = {
                **fixture_environment(),
                "GASTOS_READ_TOKEN": READ_TOKEN,
                "GASTOS_ADMIN_TOKEN": ADMIN_TOKEN,
                "ConnectionStrings__DefaultConnection": f"Data Source={residential}",
                "ConnectionStrings__AuxiliarPj": f"Data Source={pj}",
                # Use only the loopback and an ephemeral port in this regression.
                "Kestrel__Endpoints__Override__Url": "http://127.0.0.1:0",
            }
            result = subprocess.run(["dotnet", str(APP)], cwd=APP_CWD, env=env,
                                    capture_output=True, text=True, timeout=8)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Kestrel:Endpoints", result.stderr)
            self.assertFalse(residential.exists())
            self.assertFalse(pj.exists())

    def test_required_individual_mode_never_falls_back_to_shared_tokens(self):
        env = {
            **fixture_environment(),
            "GASTOS_READ_TOKEN": READ_TOKEN,
            "GASTOS_ADMIN_TOKEN": ADMIN_TOKEN,
            "GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS": "true",
        }
        result = subprocess.run(["dotnet", str(APP)], cwd=APP_CWD, env=env,
                                capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Configure pelo menos uma credencial individual", result.stderr)


    def test_residential_location_supports_readers_and_preserves_access_policy(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            env = {
                **fixture_environment(),
                "ConnectionStrings__DefaultConnection": f"Data Source={directory / 'res.db'}",
                "ConnectionStrings__AuxiliarPj": f"Data Source={directory / 'pj.db'}",
                "GASTOS_CREDENTIAL_REVOCATIONS_DB": str(directory / "revocations.db"),
                "GASTOS_READ_TOKEN": READ_TOKEN,
                "GASTOS_ADMIN_TOKEN": ADMIN_TOKEN,
            }

            def create(collection, body):
                req = Request(BASE_URL + collection, data=json.dumps(body).encode(),
                              headers={"Authorization": f"Bearer {ADMIN_TOKEN}",
                                       "Content-Type": "application/json"}, method="POST")
                with urlopen(req, timeout=2) as response:
                    self.assertEqual(response.status, 201)
                    return response.headers["Location"], json.load(response)

            with running_api(directory / "api.log", env):
                people, transactions = "/api/pessoas", "/api/transacoes"
                person_url, person = create(people, {"nome": "Exemplo", "idade": 30})
                transaction_url, transaction = create(transactions, {
                    "descricao": "Exemplo", "valor": 19.50, "tipo": "DESPESA",
                    "pessoaId": person["id"],
                })
                for collection, location, expected in (
                    (people, person_url, person),
                    (transactions, transaction_url, transaction),
                ):
                    with self.subTest(collection=collection):
                        self.assertEqual(location, f"{collection}/{expected['id']}")
                        self.assertEqual(api(location, None)[0], 401)
                        self.assertEqual(api(location, READ_TOKEN, method="DELETE")[0], 403)
                        status, data = api(location, READ_TOKEN)
                        self.assertEqual(status, 200)
                        returned = json.loads(data)
                        self.assertIn(returned, json.loads(request(collection)))
                        self.assertTrue(expected["dataCriacao"].endswith("Z"))
                        self.assertEqual(returned, expected)
                        self.assertEqual(api(f"{collection}/999999", READ_TOKEN)[0], 404)

    def test_legacy_residential_dates_keep_utc_at_read(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            residential = directory / "res.db"
            seed_legacy_residential(residential)
            env = {
                **fixture_environment(),
                "ConnectionStrings__DefaultConnection": f"Data Source={residential}",
                "ConnectionStrings__AuxiliarPj": f"Data Source={directory / 'pj.db'}",
                "GASTOS_CREDENTIAL_REVOCATIONS_DB": str(directory / "revocations.db"),
                "GASTOS_READ_TOKEN": READ_TOKEN,
                "GASTOS_ADMIN_TOKEN": ADMIN_TOKEN,
                "TZ": "America/Fortaleza",
            }
            with running_api(directory / "api.log", env):
                for collection, expected in (
                    ("/api/pessoas", "2026-11-01T00:00:00Z"),
                    ("/api/transacoes", "2026-11-02T00:00:00Z"),
                ):
                    self.assertEqual(json.loads(request(collection))[0]["dataCriacao"], expected)
                    self.assertEqual(json.loads(request(collection + "/1"))["dataCriacao"], expected)

            with closing(sqlite3.connect(residential)) as connection:
                self.assertEqual(
                    connection.execute("SELECT DataCriacao FROM Pessoas WHERE Id=1").fetchone()[0],
                    "2026-11-01 00:00:00",
                )


if __name__ == "__main__":
    # Reuse this exact test suite against the extracted .NET package.
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--app", type=Path)
    arguments, rest = parser.parse_known_args()
    if arguments.app is not None:
        APP = arguments.app.resolve(strict=True)
        APP_CWD = APP.parent
    unittest.main(argv=[sys.argv[0], *rest])
