"""Offline SQLite backup/recovery. Never overwrites an existing destination."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile
from contextlib import closing, contextmanager

from backup_crypto import CHUNK_SIZE, KEY_SIZE, MAX_MEMBER_SIZE, decrypt_member, encrypt_member, generate_key

NAMES = ("controlador-gastos.db", "auxiliar-pj.db")
REQUIRED_TABLES = {
    "controlador-gastos.db": {"pessoas", "transacoes"},
    "auxiliar-pj.db": {"lancamentos"},
}

def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()

def check(path, expected_name, *, immutable=False):
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Arquivo SQLite ausente ou inválido: {expected_name}")
    if path.lstat().st_nlink != 1:
        raise ValueError(f"Arquivo SQLite com múltiplos links físicos: {expected_name}")
    uri = path.resolve().as_uri() + "?mode=ro"
    if immutable:
        uri += "&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError(f"Falha de integridade: {expected_name}")
        tables = {name.lower() for (name,) in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
        other_domain_tables = set().union(*(required for name, required in REQUIRED_TABLES.items()
                                          if name != expected_name))
        if not REQUIRED_TABLES[expected_name].issubset(tables) or tables & other_domain_tables:
            raise ValueError(f"Esquema incompatível com {expected_name}: confira se os bancos PJ e residencial foram trocados.")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError(f"Falha de integridade referencial: {expected_name}")

def copy_sqlite(src, dst):
    check(src, dst.name)
    with closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as source:
        page_size = source.execute("PRAGMA page_size").fetchone()[0]
        page_count = source.execute("PRAGMA page_count").fetchone()[0]

        def check_size(total_pages):
            if total_pages * page_size > MAX_MEMBER_SIZE:
                raise ValueError(f"Tamanho inválido: {dst.name}")

        # The logical database includes pages in WAL; the source file's size
        # alone need not represent the snapshot that will be copied.
        check_size(page_count)
        def check_progress(status, remaining, total):
            # SQLite's backup API can retry BUSY/LOCKED indefinitely even
            # after the connection's busy timeout. This is an offline backup:
            # stop rather than leave a partially copied database waiting.
            if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise ValueError(f"Bloqueio SQLite durante a cópia: {dst.name}. Pare a aplicação e tente novamente.")
            check_size(total)

        with closing(sqlite3.connect(dst)) as target:
            source.backup(target, pages=128, progress=check_progress)
    if dst.stat().st_size > MAX_MEMBER_SIZE:
        raise ValueError(f"Tamanho inválido: {dst.name}")
    os.chmod(dst, 0o600)
    check(dst, dst.name, immutable=True)

def prepare(destination):
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("O destino já existe; escolha um diretório novo.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    return destination, Path(tempfile.mkdtemp(prefix=".pj-temporario-", dir=destination.parent))

def publish(temp, destination):
    # Reserve the destination without overwriting an existing directory.
    destination.mkdir(mode=0o700, exist_ok=False)
    try:
        for item in temp.iterdir():
            item.rename(destination / item.name)
    except BaseException:
        # Only remove the newly reserved directory, never an existing backup.
        shutil.rmtree(destination)
        raise

def source_fingerprint(path):
    # SQLite readers may update shared-memory bookkeeping; the database and
    # transaction-bearing WAL/journal files must remain stable during an
    # offline two-database backup. This detects observable changes, not an
    # atomic transaction spanning both databases.
    fingerprints = []
    for suffix in ("", "-wal", "-journal"):
        member = Path(str(path) + suffix)
        try:
            info = member.lstat()
        except FileNotFoundError:
            if not suffix:
                raise ValueError("Banco de origem indisponível.") from None
            fingerprints.append(None)
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Banco de origem ou arquivo auxiliar SQLite inválido.")
        if info.st_nlink != 1:
            raise ValueError("Banco de origem ou arquivo auxiliar SQLite com múltiplos links físicos.")
        fingerprints.append((member_fingerprint(info), info.st_ctime_ns))
    return tuple(fingerprints)


def backup(residential, pj, destination, *, key_file=None):
    sources = [Path(residential), Path(pj)]
    if sources[0].resolve() == sources[1].resolve():
        raise ValueError("Informe dois bancos distintos.")
    if all(p.exists() for p in sources) and sources[0].samefile(sources[1]):
        raise ValueError("Informe dois bancos distintos.")
    if key_file is None:
        raise ValueError("Backups novos exigem criptografia. Informe --chave-arquivo.")
    key = read_key(key_file)
    initial = [source_fingerprint(source) for source in sources]
    destination, temp = prepare(destination)
    try:
        manifest = {"version": 2, "files": {}}
        for source, name in zip(sources, NAMES):
            copy_sqlite(source, temp / name)
            manifest["files"][name] = digest(temp / name)
        (temp / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.chmod(temp / "manifest.json", 0o600)
        for name in (*NAMES, "manifest.json"):
            plain = temp / name
            encrypt_member(plain, temp / (name + ".enc"), key, name)
            plain.unlink()
        if initial != [source_fingerprint(source) for source in sources]:
            raise ValueError("Banco de origem alterado durante a cópia. Pare a aplicação e tente novamente.")
        publish(temp, destination)
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    return destination

def member_fingerprint(info):
    # Windows path stat and descriptor stat may report different ctime
    # semantics. Compare common identity and modification fields.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns)


@contextmanager
def open_backup_member(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("Arquivo de backup ou chave não é regular.")
    if before.st_nlink != 1:
        raise ValueError("Arquivo de backup ou chave com múltiplos links físicos.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Arquivo de backup ou chave não é regular.")
        if info.st_nlink != 1:
            raise ValueError("Arquivo de backup ou chave com múltiplos links físicos.")
        if member_fingerprint(before) != member_fingerprint(info):
            raise ValueError("Arquivo de backup ou chave alterado durante a leitura.")
        yield stream
        after = os.fstat(stream.fileno())
        try:
            current = path.lstat()
        except OSError:
            raise ValueError("Arquivo de backup ou chave alterado durante a leitura.") from None
        if (member_fingerprint(info) != member_fingerprint(after) or
                info.st_ctime_ns != after.st_ctime_ns or
                member_fingerprint(after) != member_fingerprint(current)):
            raise ValueError("Arquivo de backup ou chave alterado durante a leitura.")


def read_key(path):
    try:
        with open_backup_member(Path(path)) as stream:
            if os.name == "posix" and os.fstat(stream.fileno()).st_mode & 0o077:
                raise ValueError("O arquivo de chave deve ter permissão exclusiva do proprietário.")
            key = stream.read(KEY_SIZE + 1)
    except OSError as error:
        raise ValueError("Arquivo de chave indisponível.") from error
    if len(key) != KEY_SIZE:
        raise ValueError("A chave deve conter exatamente 32 bytes aleatórios.")
    return key


def unique_manifest_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Manifesto de backup inválido: chave repetida.")
        fields[key] = value
    return fields


def parse_manifest(data, version):
    if len(data) > 4096:
        raise ValueError("Manifesto de backup excede 4 KiB.")
    try:
        manifest = json.loads(data, object_pairs_hook=unique_manifest_fields)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("Manifesto de backup inválido.") from error
    if not isinstance(manifest, dict) or set(manifest) != {"version", "files"}:
        raise ValueError("Manifesto de backup inválido: campos inesperados ou ausentes.")
    files = manifest["files"]
    manifest_version = manifest["version"]
    if (not isinstance(files, dict) or type(manifest_version) is not int or manifest_version != version or
            set(files) != set(NAMES) or any(not isinstance(value, str) or
                re.fullmatch(r"[0-9a-f]{64}", value) is None for value in files.values())):
        raise ValueError("Manifesto de backup inválido.")
    return files


def restore(source, destination, *, key_file=None, allow_legacy_plaintext=False):
    source = Path(source)
    if source.is_symlink() or not source.is_dir():
        raise ValueError("A origem deve ser um diretório de backup.")
    # Publishing plaintext inside the source would invalidate the backup's
    # closed member set. Resolve aliases and ".." before creating parents.
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("O destino já existe; escolha um diretório novo.")
    try:
        destination = destination.resolve()
        resolved_source = source.resolve()
    except RuntimeError as error:
        raise ValueError("Caminho de recuperação inválido.") from error
    if destination.is_relative_to(resolved_source):
        raise ValueError("Escolha um destino de recuperação fora da origem.")
    for name in NAMES:
        for suffix in ("-journal", "-wal", "-shm"):
            sidecar = source / (name + suffix)
            if sidecar.exists() or sidecar.is_symlink():
                raise ValueError(f"Arquivo auxiliar SQLite inesperado: {sidecar.name}")

    key = read_key(key_file) if key_file is not None else None
    encrypted_manifest = source / "manifest.json.enc"
    if not key and (encrypted_manifest.exists() or encrypted_manifest.is_symlink()):
        raise ValueError("Informe o arquivo de chave desta cópia criptografada.")
    if not key and not allow_legacy_plaintext:
        raise ValueError(
            "Backup legado sem autenticação criptográfica. "
            "Use --allow-legacy-plaintext somente se confiar na origem."
        )
    # Treat the backup directory as a closed set of members. In particular, a
    # successful encrypted verification must not hide leftover plaintext files
    # or a key stored alongside the encrypted data.
    expected = {name + (".enc" if key else "") for name in (*NAMES, "manifest.json")}
    def snapshot():
        directory_info = source.lstat()
        if not stat.S_ISDIR(directory_info.st_mode):
            raise ValueError("A origem deve ser um diretório de backup.")
        found = {}
        with os.scandir(source) as entries:
            for entry in entries:
                if entry.name not in expected:
                    raise ValueError("Diretório de backup contém membros inesperados; confira a origem.")
                info = entry.stat(follow_symlinks=False)
                found[entry.name] = (member_fingerprint(info), info.st_ctime_ns)
        missing = expected - found.keys()
        if missing:
            raise ValueError("Arquivo de backup ausente: " + ", ".join(sorted(missing)))
        return (member_fingerprint(directory_info), directory_info.st_ctime_ns, found)

    initial = snapshot()

    destination, temp = prepare(destination)
    try:
        if key:
            manifest = temp / "manifest.json"
            with open_backup_member(encrypted_manifest) as stream:
                decrypt_member(stream, manifest, key, "manifest.json", max_size=4096)
            files = parse_manifest(manifest.read_bytes(), 2)
            manifest.unlink()
        else:
            with open_backup_member(source / "manifest.json") as stream:
                files = parse_manifest(stream.read(4097), 1)

        for name in NAMES:
            staged = temp / name
            if key:
                with open_backup_member(source / (name + ".enc")) as stream:
                    decrypt_member(stream, staged, key, name)
            else:
                with open_backup_member(source / name) as stream:
                    if os.fstat(stream.fileno()).st_size > MAX_MEMBER_SIZE:
                        raise ValueError(f"Tamanho inválido: {name}")
                    with staged.open("xb") as copy:
                        os.chmod(staged, 0o600)
                        remaining = MAX_MEMBER_SIZE
                        # The descriptor may grow after fstat; bound the actual
                        # copied bytes as well as the initial size.
                        while chunk := stream.read(min(CHUNK_SIZE, remaining + 1)):
                            if len(chunk) > remaining:
                                raise ValueError(f"Tamanho inválido: {name}")
                            copy.write(chunk)
                            remaining -= len(chunk)
            if digest(staged) != files[name]:
                raise ValueError(f"Checksum inválido: {name}")
            check(staged, name, immutable=True)
        # Per-member checks alone cannot detect changes to a member
        # already read while a later member is being validated.
        try:
            unchanged = initial == snapshot()
        except (OSError, ValueError):
            unchanged = False
        if not unchanged:
            raise ValueError("Diretório de backup alterado durante a recuperação.")
        publish(temp, destination)
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    return destination


def verify(source, *, key_file=None, allow_legacy_plaintext=False):
    """Rehearse a restore in private scratch space without retaining a copy."""
    with tempfile.TemporaryDirectory(prefix=".pj-verificar-") as directory:
        restore(
            source,
            Path(directory) / "verificado",
            key_file=key_file,
            allow_legacy_plaintext=allow_legacy_plaintext,
        )
    return Path(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("backup")
    create.add_argument("--residencial", required=True)
    create.add_argument("--pj", required=True)
    create.add_argument("--destino", required=True)
    create.add_argument("--chave-arquivo", type=Path, required=True)
    validate = sub.add_parser("verify", help="verificar sem manter uma restauração")
    validate.add_argument("--origem", required=True)
    validate.add_argument("--chave-arquivo", type=Path)
    validate.add_argument(
        "--allow-legacy-plaintext",
        action="store_true",
        help="permitir verificar backups antigos sem autenticação criptográfica",
    )
    recover = sub.add_parser("restore")
    recover.add_argument("--origem", required=True)
    recover.add_argument("--destino", required=True)
    recover.add_argument("--chave-arquivo", type=Path)
    recover.add_argument(
        "--allow-legacy-plaintext",
        action="store_true",
        help="permitir restaurar backup antigo sem autenticação criptográfica",
    )
    key = sub.add_parser("gerar-chave")
    key.add_argument("--destino", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            result = backup(args.residencial, args.pj, args.destino, key_file=args.chave_arquivo)
        elif args.command == "verify":
            result = verify(
                args.origem,
                key_file=args.chave_arquivo,
                allow_legacy_plaintext=args.allow_legacy_plaintext,
            )
        elif args.command == "restore":
            result = restore(
                args.origem,
                args.destino,
                key_file=args.chave_arquivo,
                allow_legacy_plaintext=args.allow_legacy_plaintext,
            )
        else:
            result = generate_key(args.destino)
    except FileExistsError:
        parser.error("O destino já existe; escolha um novo nome.")
    except OSError:
        parser.error("Falha de acesso ou gravação; confira a origem, o destino e as permissões.")
    except sqlite3.Error:
        parser.error("Falha de leitura ou integridade SQLite; confira os bancos.")
    except (UnicodeError, json.JSONDecodeError):
        parser.error("Manifesto de backup contém dados inválidos.")
    except ValueError as error:
        parser.error(str(error))
    print(f"Concluído: {result}")

if __name__ == "__main__":
    main()
