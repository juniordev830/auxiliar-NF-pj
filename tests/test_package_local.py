import importlib.util
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

spec = importlib.util.spec_from_file_location('package_local', Path(__file__).resolve().parents[1] / 'scripts/package_local.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class LocalPackageTests(unittest.TestCase):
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
            with self.assertRaises(FileExistsError): module.package(root, pub, root / 'nuget', first)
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
