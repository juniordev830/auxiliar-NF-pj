"""Package an isolated, framework-dependent .NET publish directory (no data files)."""
import argparse
import base64
import hashlib
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

APP = 'ControladorGastos'
ENDPOINTS = APP + '.staticwebassets.endpoints.json'
REQUIRED = {APP + ext for ext in ('.dll', '.deps.json', '.runtimeconfig.json')}
NOTICE = re.compile(r'^(?:licen[cs]e|notice|thirdpartynotices|copying)(?:[._-].*)?$', re.I)


def safe_read(base, rel):
    p = PurePosixPath(rel)
    if p.is_absolute() or '..' in p.parts or '\\' in rel:
        raise ValueError('Caminho de pacote inválido.')
    path = base.joinpath(*p.parts)
    if any(x.is_symlink() for x in (path, *path.parents) if x != base and base in x.parents) or not path.is_file():
        raise ValueError(f'Arquivo obrigatório inválido: {rel}')
    return path.read_bytes()


def validate_endpoints(data, published, web_files):
    """Accept the SDK publish manifest only when it describes known web assets."""
    def invalid():
        raise ValueError('Manifesto de endpoints estáticos inválido.')

    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            invalid()
        return result

    manifest = json.loads(data, object_pairs_hook=unique)
    if (not isinstance(manifest, dict) or set(manifest) != {'Version', 'ManifestType', 'Endpoints'}
            or type(manifest['Version']) is not int or manifest['Version'] != 1
            or manifest['ManifestType'] != 'Publish' or not isinstance(manifest['Endpoints'], list)):
        invalid()
    known = {name.removeprefix('wwwroot/') for name in web_files}
    required = {'Route', 'AssetFile', 'Selectors', 'ResponseHeaders', 'EndpointProperties'}
    for endpoint in manifest['Endpoints']:
        if (not isinstance(endpoint, dict) or not required <= set(endpoint)
                or set(endpoint) - required - {'Order'} or endpoint['Selectors'] != []
                or ('Order' in endpoint and (type(endpoint['Order']) is not int or endpoint['Order'] != 0))):
            invalid()
        asset, route = endpoint['AssetFile'], endpoint['Route']
        if not isinstance(asset, str) or not isinstance(route, str) or asset not in known or route != asset:
            invalid()
        content = safe_read(published, 'wwwroot/' + asset)
        digest = base64.b64encode(hashlib.sha256(content).digest()).decode()
        for group in ('ResponseHeaders', 'EndpointProperties'):
            if not isinstance(endpoint[group], list):
                invalid()
            seen = set()
            for item in endpoint[group]:
                if not isinstance(item, dict) or set(item) != {'Name', 'Value'}:
                    invalid()
                name, value = item['Name'], item['Value']
                if not isinstance(name, str) or not isinstance(value, str) or name.lower() in seen:
                    invalid()
                seen.add(name.lower())
                if group == 'EndpointProperties':
                    valid = (name == 'integrity' and value == 'sha256-' + digest) or (name == 'label' and value == asset)
                else:
                    checks = {
                        'Content-Length': value == str(len(content)),
                        'ETag': value == '"' + digest + '"',
                        'Content-Type': bool(re.fullmatch(r'(?:text/html|text/css|text/javascript|application/javascript)(?:; charset=utf-8)?', value, re.I)),
                        'Last-Modified': bool(re.fullmatch(r'[A-Z][a-z]{2}, [0-9]{2} [A-Z][a-z]{2} [0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2} GMT', value)),
                        'Cache-Control': value in {'no-cache', 'max-age=0', 'max-age=31536000, immutable'},
                        'Accept-Ranges': value == 'bytes',
                        'Vary': value == 'Accept-Encoding',
                    }
                    valid = checks.get(name, False)
                if not valid:
                    invalid()


def package(root, published, nuget, destination):
    root, published, nuget = map(Path.resolve, (root, published, nuget))
    deps = json.loads(safe_read(published, APP + '.deps.json'))
    allowed = set(REQUIRED)
    for target in deps['targets'].values():
        for library in target.values():
            for section in ('runtime', 'native', 'resources', 'runtimeTargets'):
                for asset, meta in library.get(section, {}).items():
                    if asset.endswith('/_._'):
                        continue
                    if section == 'runtimeTargets':
                        allowed.add(asset)
                    elif section == 'resources':
                        allowed.add(meta['locale'] + '/' + PurePosixPath(asset).name)
                    else:
                        allowed.add(PurePosixPath(asset).name)
    web = root / APP / 'wwwroot'
    web_files = {'wwwroot/' + p.relative_to(web).as_posix() for p in web.rglob('*') if p.is_file()}
    allowed.update(web_files)
    allowed.add(ENDPOINTS)
    files = {}
    for path in published.rglob('*'):
        if path.is_symlink():
            raise ValueError('Link simbólico não permitido.')
        if path.is_dir():
            continue
        rel = path.relative_to(published).as_posix()
        if rel not in allowed:
            raise ValueError(f'Arquivo inesperado na publicação: {rel}')
        data = safe_read(published, rel)
        if rel == ENDPOINTS:
            validate_endpoints(data, published, web_files)
        if rel in web_files and data != safe_read(root / APP, rel):
            raise ValueError(f'Asset diverge do fonte: {rel}')
        files['app/' + rel] = data
    if any('app/' + rel not in files for rel in REQUIRED | web_files):
        raise ValueError('Publicação incompleta.')
    project_versions = [key.split('/', 1)[1] for key, val in deps['libraries'].items()
                        if val['type'] == 'project' and key.startswith(APP + '/')]
    if len(project_versions) != 1 or not re.fullmatch(r'\d+\.\d+\.\d+', project_versions[0]):
        raise ValueError('Versão de aplicação inválida.')
    files['VERSION.txt'] = (project_versions[0] + '\n').encode()
    files['CHANGELOG.md'] = safe_read(root, 'CHANGELOG.md')
    files['LICENSE'] = safe_read(root, 'LICENSE')
    files['LEIA-ME.md'] = safe_read(root, 'docs/INSTALACAO_LOCAL.md')
    inventory = []
    for identifier, metadata in sorted(deps['libraries'].items()):
        if metadata['type'] != 'package':
            continue
        name, version = identifier.split('/')
        pkg = f'{name.lower()}/{version.lower()}'
        spec_name = name.lower() + '.nuspec'
        data = safe_read(nuget, pkg + '/' + spec_name)
        xml = ET.fromstring(data)
        license_node = xml.find('.//{*}license')
        url_node = xml.find('.//{*}licenseUrl')
        declaration = (license_node.text or '').strip() if license_node is not None else ''
        inventory.append(f'{identifier}: {declaration or (url_node.text if url_node is not None else "NÃO DECLARADA")}')
        prefix = 'licenses/' + pkg + '/'
        files[prefix + spec_name] = data
        if license_node is not None and license_node.get('type') == 'file':
            files[prefix + declaration] = safe_read(nuget, pkg + '/' + declaration)
        for notice in (nuget / pkg).iterdir():
            if notice.is_file() and NOTICE.fullmatch(notice.name):
                files[prefix + notice.name] = safe_read(nuget, pkg + '/' + notice.name)
    files['licenses/DEPENDENCIAS.txt'] = ('\n'.join(inventory) + '\n').encode()
    files['SHA256SUMS'] = ''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n' for name, data in sorted(files.items())).encode()
    fd, temporary = tempfile.mkstemp(prefix='.publish-', dir=destination.parent)
    try:
        with os.fdopen(fd, 'w+b') as stream:
            with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as archive:
                for name, data in sorted(files.items()):
                    entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)); entry.create_system = 3; entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, data)
            stream.flush(); os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        os.unlink(temporary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('published', type=Path); parser.add_argument('nuget', type=Path); parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    try:
        package(Path(__file__).resolve().parents[1], args.published, args.nuget, args.destination)
    except (OSError, ValueError, KeyError, ET.ParseError) as exc:
        parser.exit(1, f'Pacote não criado: {exc}\n')
