import os
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from backup_sqlite import backup, NAMES
from backup_crypto import generate_key

class VerifyCliTest(unittest.TestCase):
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
            for name, args in (("plain", []), ("encrypted", ["--chave-arquivo", str(key)])):
                with self.subTest(name=name):
                    saved = backup(*dbs, root / name, key_file=key if args else None)
                    before = {p.name: p.read_bytes() for p in saved.iterdir()}
                    command = [sys.executable, str(script), "verify", "--origem", str(saved)]
                    env = {**os.environ, "TMPDIR": str(temp), "TEMP": str(temp), "TMP": str(temp)}
                    verification = subprocess.run(
                        command + args, env=env, capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(verification.returncode, 0, verification.stderr)
                    self.assertEqual(before, {p.name: p.read_bytes() for p in saved.iterdir()})
                    self.assertEqual(list(temp.iterdir()), [])
                    if args:
                        missing_key = subprocess.run(
                            command, env=env, capture_output=True, text=True, timeout=15,
                        )
                        self.assertEqual(missing_key.returncode, 2)
                        self.assertIn("chave", missing_key.stderr)
                        self.assertEqual(list(temp.iterdir()), [])

                        # The restore loop stages the first database before discovering
                        # that the second encrypted member is missing.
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


if __name__ == "__main__":
    unittest.main()
