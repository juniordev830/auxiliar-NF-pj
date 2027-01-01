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

    def test_package_rejects_member_changes_after_collection(self):
        # A same-size update to a member already collected must not produce a
        # hybrid artifact with files from different observed revisions.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pub = root / "publish"
            pub.mkdir()
            (pub / "ControladorGastos.dll").write_bytes(b"version-a")
            (pub / "ControladorGastos.runtimeconfig.json").write_bytes(b"{}")
            (pub / "ControladorGastos.deps.json").write_text(json.dumps({
                "targets": {"fixture": {"ControladorGastos/1.0.0": {
                    "runtime": {"ControladorGastos.dll": {}}}}},
                "libraries": {"ControladorGastos/1.0.0": {"type": "project"},
                              "Fixture/1.0.0": {"type": "package"}}
            }))
            web = pub / "wwwroot"
            web.mkdir()
            (web / "index.html").write_bytes(b"version-a")
            source = root / "ControladorGastos/wwwroot"
            source.mkdir(parents=True)
            (source / "index.html").write_bytes(b"version-a")
            (root / "CHANGELOG.md").write_text("fixture")
            (root / "LICENSE").write_text("fixture")
            (root / "docs").mkdir()
            (root / "docs/INSTALACAO_LOCAL.md").write_text("fixture")
            nuget = root / "nuget"
            package_dir = nuget / "fixture/1.0.0"
            package_dir.mkdir(parents=True)
            nuspec = package_dir / "fixture.nuspec"
            nuspec.write_bytes(b'<package><metadata><license type="expression">MIT</license></metadata></package>')
            (package_dir / "NOTICE.txt").write_text("fixture")
            actual_read = module.safe_read
            cases = (
                (pub / "ControladorGastos.dll", root, "CHANGELOG.md"),
                (source / "index.html", root, "CHANGELOG.md"),
                (nuspec, nuget, "fixture/1.0.0/NOTICE.txt"),
            )
            for index, (member, trigger_base, trigger_rel) in enumerate(cases):
                with self.subTest(member=member.name):
                    old_data = member.read_bytes()
                    changed_data = old_data[:-1] + (b"b" if old_data[-1:] != b"b" else b"a")
                    old_stat = member.stat()
                    changed = False

                    def mutate_after_collection(base, rel, *args, **kwargs):
                        nonlocal changed
                        data = actual_read(base, rel, *args, **kwargs)
                        if base == trigger_base and rel == trigger_rel and not changed:
                            member.write_bytes(changed_data)
                            os.utime(member, ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns + 2_000_000_000))
                            changed = True
                        return data

                    destination = root / f"mixed-{index}.zip"
                    try:
                        with patch.object(module, "safe_read", side_effect=mutate_after_collection):
                            with self.assertRaisesRegex(ValueError, "entrada mudou"):
                                module.package(root, pub, nuget, destination)
                        self.assertTrue(changed)
                        self.assertFalse(destination.exists())
                        self.assertEqual(member.read_bytes(), changed_data)
                        self.assertEqual(list(root.glob(".publish-*")), [])
                    finally:
                        member.write_bytes(old_data)

    def test_declared_dependencies_are_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); pub = root / 'publish'; pub.mkdir()
            (pub / 'ControladorGastos.dll').write_bytes(b'fixture')
            (pub / 'ControladorGastos.runtimeconfig.json').write_bytes(b'{}')
            (pub / 'ControladorGastos.deps.json').write_text(json.dumps({
                'targets': {'fixture': {'ControladorGastos/1.0.0': {
                    'runtime': {'ControladorGastos.dll': {}, 'Fixture.dll': {}},
                    'runtimeTargets': {'runtimes/linux-x64/native/fixture.so': {'rid': 'linux-x64', 'assetType': 'native'}}
                }}}, 'libraries': {'ControladorGastos/1.0.0': {'type': 'project'}}
            }))
            (root / 'ControladorGastos/wwwroot').mkdir(parents=True)
            (root / 'CHANGELOG.md').write_text('fixture')
            (root / 'LICENSE').write_text('fixture')
            (root / 'docs').mkdir()
            (root / 'docs/INSTALACAO_LOCAL.md').write_text('fixture')
            dest = root / 'incomplete.zip'
            dependencies = ('Fixture.dll', 'runtimes/linux-x64/native/fixture.so')
            for dependency in dependencies:
                file = pub / dependency
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b'fixture')
            for missing in dependencies:
                with self.subTest(missing=missing):
                    file = pub / missing
                    file.unlink()
                    with self.assertRaisesRegex(ValueError, 'Publicação incompleta'):
                        module.package(root, pub, root / 'nuget', dest)
                    self.assertFalse(dest.exists())
                    file.write_bytes(b'fixture')
            module.package(root, pub, root / 'nuget', dest)
            with zipfile.ZipFile(dest) as archive:
                self.assertIsNone(archive.testzip())
                self.assertIn('app/Fixture.dll', archive.namelist())
                self.assertIn('app/runtimes/linux-x64/native/fixture.so', archive.namelist())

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

            def mutate_deps(base, rel, *args, **kwargs):
                nonlocal reads
                is_manifest = base == pub and rel == dependency_file.name
                if is_manifest:
                    reads += 1
                data = actual_read(base, rel, *args, **kwargs)
                if is_manifest and reads == 1:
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
