"""Package an isolated, framework-dependent .NET publish directory (no data files)."""
import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

APP = 'ControladorGastos'
ENDPOINTS = APP + '.staticwebassets.endpoints.json'
REQUIRED = {APP + ext for ext in ('.dll', '.deps.json', '.runtimeconfig.json')}
NOTICE = re.compile(r'^(?:licen[cs]e|notice|thirdpartynotices|copying)(?:[._-].*)?$', re.I)


def fingerprint(info):
    # Compare identity, link count, size and mutation metadata from the descriptor.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def validated_path(base, rel):
    p = PurePosixPath(rel)
    if p.is_absolute() or '..' in p.parts or '\\' in rel:
        raise ValueError('Caminho de pacote inválido.')
    path = base.joinpath(*p.parts)
    if any(x.is_symlink() for x in (path, *path.parents) if x != base and base in x.parents) or not path.is_file():
        raise ValueError(f'Arquivo obrigatório inválido: {rel}')
    return path


def safe_read(base, rel, observed=None):
    path = validated_path(base, rel)
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0)
    flags |= getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f'Arquivo obrigatório não regular ou com links físicos: {rel}')
        data = source.read()
        after = os.fstat(source.fileno())
        try:
            current = path.stat(follow_symlinks=False)
        except OSError:
            raise ValueError('Arquivo de entrada mudou durante a leitura.') from None
        stamp = fingerprint(info)
        if (len(data) != info.st_size or stamp != fingerprint(after)
                or stamp != fingerprint(current)):
            raise ValueError('Arquivo de entrada mudou durante a leitura.')
        if observed is not None:
            key = (base, rel)
            if observed.setdefault(key, stamp) != stamp:
                raise ValueError('Arquivo de entrada mudou durante a coleta.')
        return data


def verify_collected_files(observed):
    # Individual read checks cannot catch an earlier member changing while
    # later DLLs, assets or notices are read. Verify all observed inputs
    # before creating any ZIP. This is not an atomic filesystem snapshot.
    for (base, rel), stamp in observed.items():
        try:
            current = validated_path(base, rel).stat(follow_symlinks=False)
        except (OSError, ValueError):
            raise ValueError('Arquivo de entrada mudou durante a coleta.') from None
        if fingerprint(current) != stamp:
            raise ValueError('Arquivo de entrada mudou durante a coleta.')


def package(root, published, nuget, destination):
    root, published, nuget = map(Path.resolve, (root, published, nuget))
    observed = {}

    def collect(base, rel):
        return safe_read(base, rel, observed)

    deps_bytes = collect(published, APP + '.deps.json')
    deps = json.loads(deps_bytes)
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
    files = {}
    for path in published.rglob('*'):
        if path.is_symlink():
            raise ValueError('Link simbólico não permitido.')
        rel = path.relative_to(published).as_posix()
        # .NET 8 SDK patches may emit this optional MapStaticAssets metadata.
        # This app uses UseDefaultFiles/UseStaticFiles instead. Never read or
        # distribute the manifest; all other unexpected files fail closed.
        if rel == ENDPOINTS:
            if not path.is_file():
                raise ValueError('Manifesto de endpoints estáticos não é arquivo regular.')
            continue
        if path.is_dir():
            continue
        if rel not in allowed:
            raise ValueError(f'Arquivo inesperado na publicação: {rel}')
        data = collect(published, rel)
        if rel == APP + '.deps.json' and data != deps_bytes:
            raise ValueError('Manifesto de dependências mudou durante o empacotamento.')
        if rel in web_files and data != collect(root / APP, rel):
            raise ValueError(f'Asset diverge do fonte: {rel}')
        files['app/' + rel] = data
    if any('app/' + rel not in files for rel in REQUIRED | web_files):
        raise ValueError('Publicação incompleta.')
    project_versions = [key.split('/', 1)[1] for key, val in deps['libraries'].items()
                        if val['type'] == 'project' and key.startswith(APP + '/')]
    if len(project_versions) != 1 or not re.fullmatch(r'\d+\.\d+\.\d+', project_versions[0]):
        raise ValueError('Versão de aplicação inválida.')
    files['VERSION.txt'] = (project_versions[0] + '\n').encode()
    files['CHANGELOG.md'] = collect(root, 'CHANGELOG.md')
    files['LICENSE'] = collect(root, 'LICENSE')
    files['LEIA-ME.md'] = collect(root, 'docs/INSTALACAO_LOCAL.md')
    inventory = []
    for identifier, metadata in sorted(deps['libraries'].items()):
        if metadata['type'] != 'package':
            continue
        name, version = identifier.split('/')
        pkg = f'{name.lower()}/{version.lower()}'
        spec_name = name.lower() + '.nuspec'
        data = collect(nuget, pkg + '/' + spec_name)
        xml = ET.fromstring(data)
        license_node = xml.find('.//{*}license')
        url_node = xml.find('.//{*}licenseUrl')
        declaration = (license_node.text or '').strip() if license_node is not None else ''
        inventory.append(f'{identifier}: {declaration or (url_node.text if url_node is not None else "NÃO DECLARADA")}')
        prefix = 'licenses/' + pkg + '/'
        files[prefix + spec_name] = data
        if license_node is not None and license_node.get('type') == 'file':
            files[prefix + declaration] = collect(nuget, pkg + '/' + declaration)
        for notice in (nuget / pkg).iterdir():
            if notice.is_file() and NOTICE.fullmatch(notice.name):
                files[prefix + notice.name] = collect(nuget, pkg + '/' + notice.name)
    files['licenses/DEPENDENCIAS.txt'] = ('\n'.join(inventory) + '\n').encode()
    files['SHA256SUMS'] = ''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n' for name, data in sorted(files.items())).encode()
    verify_collected_files(observed)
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
