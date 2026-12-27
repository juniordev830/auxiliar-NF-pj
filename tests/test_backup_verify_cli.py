import os
import json
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from backup_sqlite import backup, copy_sqlite, digest, NAMES
from backup_crypto import generate_key

class VerifyCliTest(unittest.TestCase):
    def test_restore_refuses_nested_destination_without_disclosing_path(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "backup_sqlite.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = [root / name for name in NAMES]
            for database, tables in zip(dbs, (("Pessoas", "Transacoes"), ("Lancamentos",))):
                with closing(sqlite3.connect(database)) as db, db:
                    for table in tables:
                        db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
            key = generate_key(root / "backup.key")
            source = backup(*dbs, root / "SYNTHETIC_PRIVATE_PATH", key_file=key)
            before = {p.name: digest(p) for p in source.iterdir()}
            destination = source / "recovery"
            command = [sys.executable, str(script)]
            result = subprocess.run(command + [
                "restore", "--origem", str(source), "--destino", str(destination),
                "--chave-arquivo", str(key),
            ], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 2)
            self.assertIn("fora da origem", result.stderr)
            self.assertNotIn("SYNTHETIC_PRIVATE_PATH", result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertFalse(destination.exists())
            self.assertEqual({p.name: digest(p) for p in source.iterdir()}, before)
            result = subprocess.run(command + [
                "verify", "--origem", str(source), "--chave-arquivo", str(key),
            ], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_failure_diagnostics_do_not_reveal_private_paths(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "backup_sqlite.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            marker = "SYNTHETIC_PRIVATE_PATH"
            folder = root / marker
            folder.mkdir()
            key = generate_key(folder / "key")
            before = key.read_bytes()
            bad_source = folder / "missing.db"
            pj = folder / "pj.db"
            destination = folder / "not-created"
            cases = [
                (["backup", "--residencial", str(bad_source), "--pj", str(pj),
                  "--destino", str(destination), "--chave-arquivo", str(key)], "SQLite"),
                (["backup", "--residencial", str(bad_source), "--pj", str(pj),
                  "--destino", str(destination), "--chave-arquivo", str(folder / "missing.key")], "chave"),
                (["backup", "--residencial", str(bad_source), "--pj", str(pj),
                  "--destino", str(destination), "--chave-arquivo", str(folder)], "chave"),
                (["gerar-chave", "--destino", str(key)], "destino"),
            ]
            for args, expected in cases:
                with self.subTest(command=args[0], expected=expected):
                    result = subprocess.run([sys.executable, str(script), *args],
                                            capture_output=True, text=True, timeout=15)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(expected.lower(), result.stderr.lower())
                    self.assertNotIn(marker, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(key.read_bytes(), before)
                    self.assertFalse(destination.exists())
                    self.assertFalse(list(folder.glob(".pj-temporario-*")))

    def test_manifest_malformed_structure_returns_private_diagnostic(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "backup_sqlite.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "SYNTHETIC_PRIVATE_PATH"
            source.mkdir()
            for file, tables in zip(NAMES, (("Pessoas", "Transacoes"), ("Lancamentos",))):
                with closing(sqlite3.connect(source / file)) as db, db:
                    for table in tables:
                        db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
            valid = {"version": 1, "files": {name: digest(source / name) for name in NAMES}}
            manifest = source / "manifest.json"
            for index, payload in enumerate((
                b"[" * 1500 + b"]" * 1500,
                json.dumps({**valid, "extra": "SYNTHETIC_PRIVATE_VALUE"}).encode(),
                json.dumps({**valid, "extra": float("nan")}).encode(),
            )):
                with self.subTest(payload_bytes=len(payload)):
                    manifest.write_bytes(payload)
                    before = {p.name: digest(p) for p in source.iterdir()}
                    destination = root / f"restored-{index}"
                    result = subprocess.run([
                        sys.executable, str(script), "restore", "--origem", str(source),
                        "--destino", str(destination), "--allow-legacy-plaintext",
                    ], capture_output=True, text=True, timeout=15)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("Manifesto", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn("SYNTHETIC_PRIVATE", result.stderr)
                    self.assertFalse(destination.exists())
                    self.assertEqual(result.stdout, "")
                    self.assertEqual({p.name: digest(p) for p in source.iterdir()}, before)
                    self.assertFalse(list(root.glob(".pj-temporario-*")))

    def test_verify_cli_validates_both_formats_without_publish(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "backup_sqlite.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            temp = root / "temp"
            temp.mkdir()
            dbs = [root / name for name in NAMES]
            for database, tables in zip(dbs, (("Pessoas", "Transacoes"), ("Lancamentos",))):
                with closing(sqlite3.connect(database)) as db, db:
                    for table in tables:
                        db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
            key = generate_key(root / "backup.key")
            saved = backup(*dbs, root / "encrypted", key_file=key)
            before = {p.name: p.read_bytes() for p in saved.iterdir()}
            command = [sys.executable, str(script), "verify", "--origem", str(saved)]
            args = ["--chave-arquivo", str(key)]
            env = {**os.environ, "TMPDIR": str(temp), "TEMP": str(temp), "TMP": str(temp)}
            verification = subprocess.run(
                command + args, env=env, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(verification.returncode, 0, verification.stderr)
            self.assertEqual(before, {p.name: p.read_bytes() for p in saved.iterdir()})
            self.assertEqual(list(temp.iterdir()), [])

            missing_key = subprocess.run(
                command, env=env, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(missing_key.returncode, 2)
            self.assertIn("chave", missing_key.stderr)
            self.assertEqual(list(temp.iterdir()), [])

            unexpected = saved / "private-note.txt"
            unexpected.write_bytes(b"synthetic-sensitive-content")
            extra_before = {p.name: p.read_bytes() for p in saved.iterdir()}
            mixed = subprocess.run(
                command + args, env=env, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(mixed.returncode, 2)
            self.assertIn("membros inesperados", mixed.stderr)
            self.assertNotIn(unexpected.name, mixed.stderr)
            self.assertEqual(extra_before, {p.name: p.read_bytes() for p in saved.iterdir()})
            self.assertEqual(list(temp.iterdir()), [])
            unexpected.unlink()

            # A missing expected member is rejected without leaving a copy.
            missing_name = NAMES[1] + ".enc"
            (saved / missing_name).unlink()
            unchanged = {name: data for name, data in before.items() if name != missing_name}
            incomplete = subprocess.run(
                command + args, env=env, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(incomplete.returncode, 2)
            self.assertIn(missing_name, incomplete.stderr)
            self.assertEqual(unchanged, {p.name: p.read_bytes() for p in saved.iterdir()})
            self.assertEqual(list(temp.iterdir()), [])

            legacy = root / "legacy"
            legacy.mkdir()
            files = {}
            for database, name in zip(dbs, NAMES):
                copy_sqlite(database, legacy / name)
                files[name] = digest(legacy / name)
            (legacy / "manifest.json").write_text(
                json.dumps({"version": 1, "files": files}),
                encoding="utf-8",
            )
            legacy_command = [
                sys.executable, str(script), "verify", "--origem", str(legacy),
            ]
            rejected = subprocess.run(
                legacy_command, env=env, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(rejected.returncode, 2)
            self.assertIn("sem autenticação criptográfica", rejected.stderr)
            accepted = subprocess.run(
                legacy_command + ["--allow-legacy-plaintext"],
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            self.assertEqual(list(temp.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
