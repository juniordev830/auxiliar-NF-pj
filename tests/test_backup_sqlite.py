import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from backup_sqlite import backup, copy_sqlite, digest, restore, read_key, NAMES
from backup_crypto import generate_key

class BackupTest(unittest.TestCase):
    def create_databases(self, root):
        dbs = [root / name for name in NAMES]
        for i, file in enumerate(dbs):
            with closing(sqlite3.connect(file)) as db, db:
                if i == 0:
                    db.execute("CREATE TABLE Pessoas (id INTEGER PRIMARY KEY)")
                    db.execute("CREATE TABLE Transacoes (pessoa_id INTEGER REFERENCES Pessoas(id))")
                else:
                    db.execute("CREATE TABLE Lancamentos (id INTEGER PRIMARY KEY)")
                db.execute("CREATE TABLE sample (value INTEGER)")
                db.execute("INSERT INTO sample VALUES (?)", (i,))
        return dbs

    def create_legacy_backup(self, dbs, destination):
        destination.mkdir()
        files = {}
        for source, name in zip(dbs, NAMES):
            copy_sqlite(source, destination / name)
            files[name] = digest(destination / name)
        (destination / "manifest.json").write_text(
            json.dumps({"version": 1, "files": files}),
            encoding="utf-8",
        )
        return destination

    def test_restore_rejects_destination_inside_backup_without_modifying_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "backup.key")
            encrypted = backup(*dbs, root / "encrypted", key_file=key)
            legacy = self.create_legacy_backup(dbs, root / "legacy")
            for source, options in (
                (encrypted, {"key_file": key}),
                (legacy, {"allow_legacy_plaintext": True}),
            ):
                original = {member.name: digest(member) for member in source.iterdir()}
                destinations = [source / "nested" / "recovery", source / "recovery"]
                # A directory alias outside the source must not bypass containment.
                if os.name == "posix":
                    alias = root / (source.name + "-alias")
                    alias.symlink_to(source, target_is_directory=True)
                    destinations.append(alias / "recovery")
                for destination in destinations:
                    with self.subTest(source=source.name, destination=destination):
                        with self.assertRaisesRegex(ValueError, "fora da origem"):
                            restore(source, destination, **options)
                        self.assertFalse(destination.exists())
                        self.assertEqual(
                            {member.name: digest(member) for member in source.iterdir()},
                            original,
                        )
                recovered = restore(source, source / "unused-parent" / ".." / ".." / (source.name + "-recovered"), **options)
                self.assertTrue((recovered / NAMES[0]).exists())
                self.assertEqual(
                    {member.name: digest(member) for member in source.iterdir()}, original
                )

    def test_restore_rejects_member_changes_after_read(self):
        from backup_sqlite import check
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "backup.key")
            source = backup(*dbs, root / "encrypted", key_file=key)
            destination = root / "recovered"

            def check_and_change(path, name, **kwargs):
                check(path, name, **kwargs)
                if name == NAMES[1]:
                    with (source / (NAMES[0] + ".enc")).open("ab") as stream:
                        stream.write(b"synthetic change")

            with patch("backup_sqlite.check", side_effect=check_and_change):
                with self.assertRaisesRegex(ValueError, "alterado"):
                    restore(source, destination, key_file=key)
            self.assertFalse(destination.exists())
            self.assertEqual(list(root.glob(".pj-temporario-*")), [])

    def test_restore_rejects_new_member_before_publication(self):
        from backup_sqlite import check
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.create_legacy_backup(self.create_databases(root), root / "legacy")
            destination = root / "recovered"

            def check_and_add(path, name, **kwargs):
                check(path, name, **kwargs)
                if name == NAMES[1]:
                    (source / "unexpected.txt").write_text("synthetic data")

            with patch("backup_sqlite.check", side_effect=check_and_add):
                with self.assertRaisesRegex(ValueError, "alterado"):
                    restore(source, destination, allow_legacy_plaintext=True)
            self.assertFalse(destination.exists())
            self.assertEqual(list(root.glob(".pj-temporario-*")), [])

    def test_key_path_replacement_after_validation_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = generate_key(root / "original.key")
            replacement = generate_key(root / "replacement.key")
            expected = replacement.read_bytes()
            real_open = os.open

            def replace_key(path, flags, *args, **kwargs):
                if Path(path) == original:
                    os.replace(replacement, original)
                return real_open(path, flags, *args, **kwargs)

            with patch("backup_sqlite.os.open", side_effect=replace_key):
                with self.assertRaisesRegex(ValueError, "alterado"):
                    read_key(original)
            self.assertEqual(original.read_bytes(), expected)

    @unittest.skipUnless(os.name == "posix", "Substituição de arquivo aberto POSIX")
    def test_changed_member_path_before_read_completion_is_rejected(self):
        from backup_sqlite import open_backup_member
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            member = root / "fixture"
            member.write_bytes(b"fictional data")
            successor = root / "other"
            successor.write_bytes(b"new fictional data")
            with self.assertRaisesRegex(ValueError, "alterado"):
                with open_backup_member(member) as stream:
                    os.replace(successor, member)
                    self.assertEqual(stream.read(), b"fictional data")
            self.assertEqual(member.read_bytes(), b"new fictional data")

    def test_member_append_during_read_is_rejected(self):
        from backup_sqlite import open_backup_member
        with tempfile.TemporaryDirectory() as directory:
            member = Path(directory) / "fixture"
            member.write_bytes(b"fictional data")
            with self.assertRaisesRegex(ValueError, "alterado"):
                with open_backup_member(member) as stream:
                    self.assertEqual(stream.read(), b"fictional data")
                    with member.open("ab") as writer:
                        writer.write(b" changed")
            self.assertEqual(member.read_bytes(), b"fictional data changed")

    def test_backup_rejects_source_change_between_database_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "backup.key")
            destination = root / "backup"
            real_copy = copy_sqlite

            def changed_copy(src, dst):
                real_copy(src, dst)
                if dst.name == NAMES[1]:
                    with closing(sqlite3.connect(dbs[0])) as db, db:
                        db.execute("INSERT INTO sample VALUES (42)")

            with patch("backup_sqlite.copy_sqlite", side_effect=changed_copy):
                with self.assertRaisesRegex(ValueError, "alterad"):
                    backup(*dbs, destination, key_file=key)
            self.assertFalse(destination.exists())
            self.assertEqual(list(root.glob(".pj-temporario-*")), [])
            with closing(sqlite3.connect(dbs[0])) as db:
                self.assertEqual(db.execute("SELECT value FROM sample ORDER BY value").fetchall(), [(0,), (42,)])

    @unittest.skipUnless(os.name == "posix", "Links simbólicos POSIX")
    def test_backup_rejects_symbolic_wal_before_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "backup.key")
            fixture = root / "unrelated"
            fixture.write_bytes(b"fixture")
            Path(str(dbs[0]) + "-wal").symlink_to(fixture)
            with self.assertRaisesRegex(ValueError, "auxiliar SQLite inválido"):
                backup(*dbs, root / "backup", key_file=key)
            self.assertEqual(fixture.read_bytes(), b"fixture")
            self.assertFalse((root / "backup").exists())

    def test_backup_rejects_wal_change_after_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "backup.key")
            with closing(sqlite3.connect(dbs[0])) as writer:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute("INSERT INTO sample VALUES (12)")
                writer.commit()
                def changed_copy(src, dst):
                    copy_sqlite(src, dst)
                    if dst.name == NAMES[1]:
                        writer.execute("INSERT INTO sample VALUES (42)")
                        writer.commit()
                with patch("backup_sqlite.copy_sqlite", side_effect=changed_copy):
                    with self.assertRaisesRegex(ValueError, "alterad"):
                        backup(*dbs, root / "backup", key_file=key)
                self.assertFalse((root / "backup").exists())
                self.assertEqual(writer.execute("SELECT value FROM sample ORDER BY value").fetchall(), [(0,), (12,), (42,)])

    def test_backup_restore_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "backup.key")
            saved = backup(*dbs, root / "saved", key_file=key)
            recovered = restore(saved, root / "recovered", key_file=key)
            for i, name in enumerate(NAMES):
                with closing(sqlite3.connect(recovered / name)) as db:
                    self.assertEqual(db.execute("SELECT value FROM sample").fetchone(), (i,))
            with self.assertRaises(FileExistsError):
                restore(saved, recovered, key_file=key)
            with self.assertRaises(FileExistsError):
                backup(*dbs, saved, key_file=key)
            with self.assertRaises(ValueError):
                backup(dbs[0], dbs[0], root / "same")
            sidecar = saved / (NAMES[0] + "-wal")
            sidecar.touch()
            with self.assertRaisesRegex(ValueError, "auxiliar SQLite inesperado"):
                restore(saved, root / "unexpected-sidecar", key_file=key)
            self.assertFalse((root / "unexpected-sidecar").exists())

    def test_legacy_plaintext_restore_requires_explicit_opt_in(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            saved = self.create_legacy_backup(dbs, root / "legacy")
            with self.assertRaisesRegex(ValueError, "Backup legado sem autenticação"):
                restore(saved, root / "blocked")
            self.assertFalse((root / "blocked").exists())

            recovered = restore(
                saved,
                root / "recovered",
                allow_legacy_plaintext=True,
            )
            with closing(sqlite3.connect(recovered / NAMES[0])) as db:
                self.assertEqual(db.execute("SELECT value FROM sample").fetchone(), (0,))

            manifest = saved / "manifest.json"
            manifest_bytes = manifest.read_bytes()
            manifest.write_bytes(b" " * 4097)
            with self.assertRaisesRegex(ValueError, "4 KiB"):
                restore(saved, root / "oversized-manifest", allow_legacy_plaintext=True)
            self.assertFalse((root / "oversized-manifest").exists())
            manifest.write_bytes(manifest_bytes)
            # Modify a valid SQLite database: integrity passes but checksum fails.
            with closing(sqlite3.connect(saved / NAMES[0])) as db, db:
                db.execute("UPDATE sample SET value=999")
            with self.assertRaises(ValueError):
                restore(saved, root / "tampered", allow_legacy_plaintext=True)
            self.assertFalse((root / "tampered").exists())

    def test_backup_rejects_oversize_before_copying_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            residential, pj = self.create_databases(root)
            key = generate_key(root / "backup.key")
            original = [digest(path) for path in (residential, pj)]
            with closing(sqlite3.connect(residential)) as db:
                page_count = db.execute("PRAGMA page_count").fetchone()[0]
                page_size = db.execute("PRAGMA page_size").fetchone()[0]
            with patch("backup_sqlite.MAX_MEMBER_SIZE", page_count * page_size - 1):
                with self.assertRaisesRegex(ValueError, "Tamanho inválido"):
                    backup(residential, pj, root / "oversize", key_file=key)
            self.assertFalse((root / "oversize").exists())
            self.assertEqual(list(root.glob(".pj-temporario-*")), [])
            with patch("backup_sqlite.MAX_MEMBER_SIZE", page_count * page_size):
                saved = backup(residential, pj, root / "at-limit", key_file=key)
            recovered = restore(saved, root / "recovered", key_file=key)
            self.assertEqual((recovered / NAMES[0]).stat().st_size, page_count * page_size)
            self.assertEqual([digest(path) for path in (residential, pj)], original)

    def test_snapshot_size_includes_pages_in_wal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            residential, _ = self.create_databases(root)
            destination = root / "copy" / NAMES[0]
            destination.parent.mkdir()
            with closing(sqlite3.connect(residential)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("PRAGMA wal_autocheckpoint=0")
                db.execute("CREATE TABLE wal_sample (value BLOB)")
                db.execute("INSERT INTO wal_sample VALUES (zeroblob(32768))")
                db.commit()
                physical_size = residential.stat().st_size
                logical_size = db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
                self.assertGreater(logical_size, physical_size)
                with patch("backup_sqlite.MAX_MEMBER_SIZE", physical_size):
                    with self.assertRaisesRegex(ValueError, "Tamanho inválido"):
                        copy_sqlite(residential, destination)
                self.assertFalse(destination.exists())
                with patch("backup_sqlite.MAX_MEMBER_SIZE", logical_size):
                    copy_sqlite(residential, destination)
                with closing(sqlite3.connect(destination)) as copied:
                    self.assertEqual(copied.execute("SELECT length(value) FROM wal_sample").fetchone(), (32768,))

    def test_backup_aborts_when_writer_locks_source_after_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            residential, pj = self.create_databases(root)
            key = generate_key(root / "backup.key")
            original = [digest(path) for path in (residential, pj)]
            connect = sqlite3.connect
            statuses = []

            class LockedDuringBackup(sqlite3.Connection):
                def backup(self, target, *, pages, progress):
                    # Once preflight and page_count succeeded, acquire a real
                    # exclusive lock before the first SQLite backup step.
                    self.execute("PRAGMA busy_timeout=0")
                    with closing(connect(residential)) as writer:
                        writer.execute("BEGIN EXCLUSIVE")
                        def observe(status, remaining, total):
                            statuses.append(status)
                            # Guard the regression test against indefinite retries.
                            if len(statuses) > 1:
                                raise AssertionError("SQLite backup retried a locked source")
                            progress(status, remaining, total)
                        super().backup(target, pages=pages, progress=observe, sleep=0)

            def with_lock_on_copy(*args, **kwargs):
                if kwargs.get("uri"):
                    kwargs["factory"] = LockedDuringBackup
                return connect(*args, **kwargs)

            with patch("backup_sqlite.sqlite3.connect", side_effect=with_lock_on_copy):
                with self.assertRaisesRegex(ValueError, "Bloqueio SQLite"):
                    backup(residential, pj, root / "locked", key_file=key)
            self.assertIn(statuses[0], (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED))
            self.assertEqual(len(statuses), 1)
            self.assertFalse((root / "locked").exists())
            self.assertEqual(list(root.glob(".pj-temporario-*")), [])
            self.assertEqual([digest(path) for path in (residential, pj)], original)
            # After the writer released its lock, retry without any data changes.
            saved = backup(residential, pj, root / "retry", key_file=key)
            restored = restore(saved, root / "recovered", key_file=key)
            for index, name in enumerate(NAMES):
                with closing(sqlite3.connect(restored / name)) as recovered:
                    self.assertEqual(recovered.execute("SELECT value FROM sample").fetchone(), (index,))
            self.assertEqual([digest(path) for path in (residential, pj)], original)

    def test_legacy_restore_bounds_each_database_before_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            saved = self.create_legacy_backup(self.create_databases(root), root / "legacy")
            initial = {member.name: member.read_bytes() for member in saved.iterdir()}
            largest = max((saved / name).stat().st_size for name in NAMES)
            # Exercise the format limit without allocating tens of gigabytes.
            with patch("backup_sqlite.MAX_MEMBER_SIZE", largest, create=True):
                restored = restore(saved, root / "at-limit", allow_legacy_plaintext=True)
                for name in NAMES:
                    self.assertEqual((restored / name).read_bytes(), initial[name])
            with patch("backup_sqlite.MAX_MEMBER_SIZE", largest - 1, create=True):
                with self.assertRaisesRegex(ValueError, "Tamanho inválido"):
                    restore(saved, root / "over-limit", allow_legacy_plaintext=True)
            self.assertFalse((root / "over-limit").exists())
            self.assertEqual(list(root.glob(".pj-temporario-*")), [])
            self.assertEqual({member.name: member.read_bytes() for member in saved.iterdir()}, initial)

    def test_legacy_restore_rejects_growth_beyond_initial_size_check(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            saved = self.create_legacy_backup(self.create_databases(root), root / "legacy")
            target = saved / NAMES[0]
            original = target.read_bytes()
            limit = len(original) - 1
            real_fstat = os.fstat
            target_stat = target.stat()

            target_checks = 0

            def initially_smaller(fd):
                nonlocal target_checks
                from types import SimpleNamespace
                result = real_fstat(fd)
                if (result.st_dev, result.st_ino) == (target_stat.st_dev, target_stat.st_ino):
                    target_checks += 1
                    if target_checks == 2:
                        return SimpleNamespace(st_size=limit)
                return result

            # Simulate a size check that becomes stale while the descriptor
            # provides its actual, one-byte-too-large content.
            with patch("backup_sqlite.MAX_MEMBER_SIZE", limit), patch(
                    "backup_sqlite.os.fstat", side_effect=initially_smaller):
                with self.assertRaisesRegex(ValueError, "Tamanho inválido"):
                    restore(saved, root / "over-limit", allow_legacy_plaintext=True)
            self.assertEqual(target_checks, 2)
            self.assertFalse((root / "over-limit").exists())
            self.assertEqual(list(root.glob(".pj-temporario-*")), [])
            self.assertEqual(target.read_bytes(), original)

    def test_encrypted_backup_restore_and_authentication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "backup.key")
            with self.assertRaisesRegex(ValueError, "Backups novos exigem criptografia"):
                backup(*dbs, root / "plaintext-not-created")
            self.assertFalse((root / "plaintext-not-created").exists())
            with self.assertRaises(FileExistsError):
                generate_key(key)
            saved = backup(*dbs, root / "saved", key_file=key)
            self.assertEqual({p.name for p in saved.iterdir()}, {name + ".enc" for name in (*NAMES, "manifest.json")})
            self.assertNotIn(b"SQLite format", (saved / (NAMES[0] + ".enc")).read_bytes())
            target = restore(saved, root / "good", key_file=key)
            with closing(sqlite3.connect(target / NAMES[0])) as db:
                self.assertEqual(db.execute("SELECT value FROM sample").fetchone(), (0,))
            with self.assertRaisesRegex(ValueError, "Informe o arquivo de chave"):
                restore(saved, root / "no-key")
            wrong_key = generate_key(root / "wrong.key")
            with self.assertRaisesRegex(ValueError, "Autenticação criptográfica falhou"):
                restore(saved, root / "wrong-key", key_file=wrong_key)
            altered = saved / (NAMES[0] + ".enc")
            content = bytearray(altered.read_bytes())
            content[-17] ^= 1
            altered.write_bytes(content)
            with self.assertRaisesRegex(ValueError, "Autenticação criptográfica falhou"):
                restore(saved, root / "tampered", key_file=key)
            self.assertFalse((root / "tampered").exists())
            self.assertFalse((root / "wrong-key").exists())

    def test_backup_rejects_swapped_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            residential, pj = self.create_databases(root)
            destination = root / "swapped"
            key = generate_key(root / "backup.key")
            with self.assertRaisesRegex(ValueError, "Esquema incompatível"):
                backup(pj, residential, destination, key_file=key)
            self.assertFalse(destination.exists())

    def test_restore_rejects_swapped_legacy_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            saved = self.create_legacy_backup(dbs, root / "saved")
            residential, pj = (saved / name for name in NAMES)
            temporary = saved / "swap.db"
            residential.rename(temporary)
            pj.rename(residential)
            temporary.rename(pj)
            (saved / "manifest.json").write_text(json.dumps({
                "version": 1, "files": {name: digest(saved / name) for name in NAMES}
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Esquema incompatível"):
                restore(saved, root / "recovered", allow_legacy_plaintext=True)
            self.assertFalse((root / "recovered").exists())

    def test_backup_rejects_broken_database_references(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            residential, pj = self.create_databases(root)
            key = generate_key(root / "backup.key")
            with closing(sqlite3.connect(residential)) as db, db:
                db.execute("PRAGMA foreign_keys = OFF")
                db.execute("INSERT INTO Transacoes VALUES (123)")
            with self.assertRaisesRegex(ValueError, "integridade referencial"):
                backup(residential, pj, root / "saved", key_file=key)
            self.assertFalse((root / "saved").exists())

    def test_rejects_mixed_domain_databases(self):
        for index, extra in enumerate(("Lancamentos", "Pessoas")):
            with self.subTest(database=NAMES[index]), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                dbs = self.create_databases(root)
                key = generate_key(root / "key")
                with closing(sqlite3.connect(dbs[index])) as db, db:
                    db.execute(f"CREATE TABLE {extra} (id INTEGER PRIMARY KEY)")
                original = [digest(path) for path in dbs]
                with self.assertRaisesRegex(ValueError, "Esquema incompatível"):
                    backup(*dbs, root / "mixed", key_file=key)
                self.assertFalse((root / "mixed").exists())
                self.assertEqual([digest(path) for path in dbs], original)

                # An older backup may have accepted mixed schemas. Even a valid
                # checksum must not allow the other domain into a restored copy.
                legacy = root / "legacy"
                legacy.mkdir()
                for path, name in zip(dbs, NAMES):
                    (legacy / name).write_bytes(path.read_bytes())
                (legacy / "manifest.json").write_text(json.dumps({
                    "version": 1, "files": {name: digest(legacy / name) for name in NAMES},
                }), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Esquema incompatível"):
                    restore(legacy, root / "mixed-restore", allow_legacy_plaintext=True)
                self.assertFalse((root / "mixed-restore").exists())
                self.assertEqual([digest(legacy / name) for name in NAMES], original)

    def test_restore_rejects_ambiguous_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            saved = self.create_legacy_backup(dbs, root / "saved")
            path = saved / "manifest.json"
            valid = path.read_text(encoding="utf-8")
            variants = [
                valid.replace('"version": 1', '"version": 2, "version": 1'),
                valid.replace('"controlador-gastos.db":', '"controlador-gastos.db": "' + '0' * 64 + '", "controlador-gastos.db":'),
            ]
            for index, value in enumerate(variants):
                with self.subTest(index=index):
                    path.write_text(value, encoding="utf-8")
                    destination = root / f"ambiguous-{index}"
                    before = [digest(saved / name) for name in NAMES]
                    with self.assertRaisesRegex(ValueError, "Manifesto de backup inválido"):
                        restore(saved, destination, allow_legacy_plaintext=True)
                    self.assertFalse(destination.exists())
                    self.assertEqual([digest(saved / name) for name in NAMES], before)

    def test_restore_rejects_unexpected_backup_members_without_copying(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "key")
            encrypted = backup(*dbs, root / "encrypted", key_file=key)
            legacy = self.create_legacy_backup(dbs, root / "legacy")
            for source, options in [(encrypted, {"key_file": key}),
                                    (legacy, {"allow_legacy_plaintext": True})]:
                for index, extra in enumerate(("private-note.txt", NAMES[0] if source == encrypted
                                              else NAMES[0] + ".enc")):
                    with self.subTest(source=source.name, extra=index):
                        unexpected = source / extra
                        unexpected.write_bytes(b"synthetic-sensitive-content")
                        original = {p.name: digest(p) for p in source.iterdir()}
                        target = root / f"{source.name}-{index}"
                        with self.assertRaisesRegex(ValueError, "membros inesperados") as error:
                            restore(source, target, **options)
                        self.assertNotIn(extra, str(error.exception))
                        self.assertFalse(target.exists())
                        self.assertEqual({p.name: digest(p) for p in source.iterdir()}, original)
                        unexpected.unlink()

    @unittest.skipUnless(os.name == "posix", "requires POSIX hard links")
    def test_rejects_hard_linked_sources_key_and_backup_members(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            key = generate_key(root / "key")
            alias = root / "alias"
            originals = [digest(p) for p in (*dbs, key)]
            for path in (*dbs, key):
                with self.subTest(backup=path.name):
                    destination = root / (path.name + "-target")
                    os.link(path, alias)
                    try:
                        with self.assertRaisesRegex(ValueError, "links físicos"):
                            backup(*dbs, destination, key_file=key)
                        self.assertFalse(destination.exists())
                    finally:
                        alias.unlink()
                    self.assertEqual([digest(p) for p in (*dbs, key)], originals)
            for saved, options in (
                (backup(*dbs, root / "encrypted", key_file=key), {"key_file": key}),
                (self.create_legacy_backup(dbs, root / "legacy"), {"allow_legacy_plaintext": True}),
            ):
                before = {p.name: digest(p) for p in saved.iterdir()}
                for member in sorted(saved.iterdir()):
                    with self.subTest(restore=member.name):
                        destination = root / (saved.name + "-" + member.name + "-target")
                        os.link(member, alias)
                        try:
                            with self.assertRaisesRegex(ValueError, "links físicos"):
                                restore(saved, destination, **options)
                            self.assertFalse(destination.exists())
                        finally:
                            alias.unlink()
                        self.assertEqual({p.name: digest(p) for p in saved.iterdir()}, before)
                recovered = restore(saved, root / (saved.name + "-recovered"), **options)
                self.assertEqual(set(p.name for p in recovered.iterdir()), set(NAMES))

    def test_restore_rejects_noninteger_manifest_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbs = self.create_databases(root)
            saved = self.create_legacy_backup(dbs, root / "saved")
            manifest_file = saved / "manifest.json"
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            for index, value in enumerate((True, 1.0)):
                with self.subTest(value=value):
                    destination = root / f"recovered-{index}"
                    manifest["version"] = value
                    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "Manifesto de backup inválido"):
                        restore(saved, destination, allow_legacy_plaintext=True)
                    self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
