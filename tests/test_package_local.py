import hashlib
import importlib.util
import json
import os
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path

spec = importlib.util.spec_from_file_location('package_local', Path(__file__).resolve().parents[1] / 'scripts/package_local.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class LocalPackageTests(unittest.TestCase):
    def test_safe_read_rejects_concurrent_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "fixture.dll"
            original.write_bytes(b"fictional payload")
            actual_fstat = os.fstat
            changed = False

            def change_after_open(fd):
                nonlocal changed
                info = actual_fstat(fd)
                if not changed:
                    changed = True
                    with original.open("ab") as stream:
                        stream.write(b" changed")
                return info

            with patch.object(module.os, "fstat", side_effect=change_after_open):
                with self.assertRaises(ValueError):
                    module.safe_read(root, original.name)
            self.assertTrue(changed)
            self.assertEqual(original.read_bytes(), b"fictional payload changed")
            self.assertEqual(module.safe_read(root, original.name), b"fictional payload changed")

    @unittest.skipUnless(os.name == "posix", "Substituição de arquivo aberto POSIX")
    def test_safe_read_rejects_path_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "fixture.dll"
            replacement = root / "replacement.dll"
            original.write_bytes(b"fictional payload")
            replacement.write_bytes(b"new fictional data")
            actual_fstat = os.fstat
            changed = False

            def replace_after_open(fd):
                nonlocal changed
                info = actual_fstat(fd)
                if not changed:
                    changed = True
                    os.replace(replacement, original)
                return info

            with patch.object(module.os, "fstat", side_effect=replace_after_open):
                with self.assertRaises(ValueError):
                    module.safe_read(root, original.name)
            self.assertTrue(changed)
            self.assertEqual(original.read_bytes(), b"new fictional data")

    def test_reproducible_and_refuses_unexpected_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); pub = root / 'publish'; pub.mkdir()
            for name, data in {'ControladorGastos.dll': b'fixture', 'ControladorGastos.runtimeconfig.json': b'{}', 'ControladorGastos.deps.json': json.dumps({'targets': {'fixture': {'ControladorGastos/1.0.0': {'runtime': {'ControladorGastos.dll': {}}}}}, 'libraries': {'ControladorGastos/1.0.0': {'type':'project'}}}).encode()}.items():
                (pub / name).write_bytes(data)
            web = pub / 'wwwroot'; web.mkdir(); (web / 'index.html').write_text('fixture')
            source = root / 'ControladorGastos/wwwroot'; source.mkdir(parents=True); (source / 'index.html').write_text('fixture')
            (root / 'CHANGELOG.md').write_text('fixture'); (root / 'LICENSE').write_text('fixture'); (root / 'docs').mkdir(); (root / 'docs/INSTALACAO_LOCAL.md').write_text('fixture')
            first = root / 'a.zip'; second = root / 'b.zip'
            module.package(root, pub, root / 'nuget', first)
            module.package(root, pub, root / 'nuget', second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as z:
                self.assertIsNone(z.testzip()); self.assertIn('SHA256SUMS', z.namelist()); self.assertEqual(z.read('VERSION.txt'), b'1.0.0\n'); self.assertIn('app/wwwroot/index.html', z.namelist())
            extracted = root / "extracted"
            with zipfile.ZipFile(first) as archive:
                archive.extractall(extracted)
            for line in (extracted / "SHA256SUMS").read_text().splitlines():
                expected, path = line.split("  ", 1)
                self.assertEqual(hashlib.sha256((extracted / path).read_bytes()).hexdigest(), expected)
            self.assertEqual((extracted / "app/ControladorGastos.dll").read_bytes(), b"fixture")
            with self.assertRaises(FileExistsError): module.package(root, pub, root / 'nuget', first)
            # Detect a different dependency manifest between planning and collection.
            dependency_file = pub / "ControladorGastos.deps.json"
            original_deps = dependency_file.read_bytes()
            actual_read = module.safe_read
            reads = 0

            def mutate_deps(base, rel):
                nonlocal reads
                data = actual_read(base, rel)
                if base == pub and rel == dependency_file.name:
                    reads += 1
                    if reads == 1:
                        dependency_file.write_bytes(data + b" ")
                return data

            with patch.object(module, "safe_read", side_effect=mutate_deps):
                with self.assertRaises(ValueError):
                    module.package(root, pub, root / "nuget", root / "manifest-changed.zip")
            self.assertEqual(reads, 2)
            self.assertFalse((root / "manifest-changed.zip").exists())
            self.assertEqual(dependency_file.read_bytes(), original_deps + b" ")
            dependency_file.write_bytes(original_deps)

            # An allowlisted file must never include bytes from an unrelated
            # file through an alias. All fixtures are synthetic and temporary.
            original = root / 'synthetic-private.txt'
            original.write_bytes(b'fictional private fixture')
            dll = pub / 'ControladorGastos.dll'
            dll.unlink()
            os.link(original, dll)
            with self.assertRaises(ValueError): module.package(root, pub, root / 'nuget', root / 'linked.zip')
            self.assertFalse((root / 'linked.zip').exists())
            self.assertEqual(original.read_bytes(), b'fictional private fixture')
            dll.unlink(); dll.write_bytes(b'fixture')
            manifest_path = pub / 'ControladorGastos.staticwebassets.endpoints.json'
            manifest_path.write_bytes(b'not JSON: synthetic sensitive fixture')
            sdk = root / 'sdk.zip'
            module.package(root, pub, root / 'nuget', sdk)
            self.assertEqual(first.read_bytes(), sdk.read_bytes())
            with zipfile.ZipFile(sdk) as z:
                self.assertNotIn('app/' + manifest_path.name, z.namelist())
            self.assertNotIn(b'synthetic sensitive fixture', sdk.read_bytes())
            manifest_path.unlink()
            manifest_path.symlink_to(pub / 'wwwroot/index.html')
            with self.assertRaises(ValueError): module.package(root, pub, root / 'nuget', root / 'bad.zip')
            manifest_path.unlink()
            manifest_path.mkdir()
            with self.assertRaises(ValueError): module.package(root, pub, root / 'nuget', root / 'bad.zip')
            manifest_path.rmdir()
            self.assertFalse((root / 'bad.zip').exists())
            for name in ['dados.db', '.env', 'backup.zip', 'unexpected.json']:
                path = pub / name; path.write_text('private fixture')
                with self.assertRaises(ValueError): module.package(root, pub, root / 'nuget', root / 'bad.zip')
                self.assertFalse((root / 'bad.zip').exists()); path.unlink()

if __name__ == '__main__': unittest.main()
