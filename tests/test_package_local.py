import importlib.util
import json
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
            for name in ['dados.db', '.env', 'backup.zip', 'unexpected.json']:
                path = pub / name; path.write_text('private fixture')
                with self.assertRaises(ValueError): module.package(root, pub, root / 'nuget', root / 'bad.zip')
                self.assertFalse((root / 'bad.zip').exists()); path.unlink()

if __name__ == '__main__': unittest.main()
