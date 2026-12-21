"""Reads and writes brand files. The only code that can change a Core, and the only writer of brand files and
company.yaml (BR-P0-04, ADR-006, BR-BB-06): core.yaml, proposals (single path and change sets, ADR-007, ADR-008),
decisions, history, patterns.yaml, and the person-only rivals/ and logo/ records (ADR-009)."""
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import textwrap
import threading
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal, get_args

import yaml
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

import brandos

from . import config as settings
from .art import Catalog, Dialogue
from .checks import check_core
from .color import normalize
from .errors import BrandError
from .home import program_home
from .inherit import overlay, parent_chain
from .layout import BRANDS, COMPANY_FILE, PROJECTS, company_root_beside, find_company_root
from .models import (
    CHANGE_SET_PATH,
    MAX_ASSET_BYTES,
    MAX_EXTENDS_DEPTH,
    NAME_PATH,
    SCHEMA_VERSION,
    DIALOGUE_STEPS,
    BrandRef,
    BuilderDialogue,
    Change,
    ChangeSet,
    Company,
    Config,
    Core,
    Basis,
    Decision,
    ExceptionEnd,
    Finding,
    FontCatalog,
    Logo,
    LogoVersion,
    MAX_SUBMISSION_FILE_BYTES,
    MAX_SUBMISSION_FILES,
    REVISION_REF,
    SUBMISSION_FILE_TYPES,
    ExceptionLog,
    FileName,
    MemoryEntry,
    MemoryIndex,
    Pattern,
    Patterns,
    PatternsRef,
    Project,
    ProjectChange,
    ProjectField,
    ProjectHistory,
    Proposal,
    Revision,
    Rival,
    RivalExample,
    Rule,
    RuleException,
    StoredReview,
    Submission,
    SubmissionDecision,
    SubmissionDecisions,
    SubmittedFile,
    SubmittedValues,
    Slug,
    Strict,
    SubBrand,
    Text,
)
from .projects import policy, workflow
from .projects.contracts import DECIDER_ROLES, DECIDING_ACTIONS, MEMORY_OUTCOMES, OUTCOMES, PERSON_ACTIONS, SourcedPattern
from .projects.patterns import merge_patterns

try:
    import fcntl
except ImportError:  # Windows: no advisory locks; single-user use only
    fcntl = None  # type: ignore[assignment]

ROOT = program_home()
LOCAL = Path(".brand-os") / "brands"  # a project's own brands
SECTIONS = ("strategy", "voice", "colors", "type", "art")
ART_KEYS = ("medium", "style", "system")  # art entries a proposal may add
NONE = "(none)"
SLUG = re.compile(r"[a-z][a-z0-9_-]*")
_old_umask = os.umask(0o022)
os.umask(_old_umask)
NEW_FILE_MODE = 0o666 & ~_old_umask


def find_local(start: Path | None = None) -> Path | None:
    """The nearest .brand-os/brands folder in this folder or any parent."""
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / LOCAL).is_dir():
            return folder / LOCAL
    return None


def _without_company(root: Path) -> Path:
    """Today's lookup when there is no company root (BR-P0-03)."""
    if found := find_local():
        return found
    if os.environ.get("BRANDOS_PROJECT"):
        return Path.cwd() / LOCAL
    return Path(root) / "brands"


def brands_dir(root: Path = ROOT) -> Path:
    """Where brands live, in order: BRANDOS_BRANDS; <company root>/brands when a company root is found (FR-P0-06);
    the nearest .brand-os/brands from the current folder upward; ./.brand-os/brands when BRANDOS_PROJECT is set
    (the plugin); otherwise the bundled brands/ folder."""
    if env := os.environ.get("BRANDOS_BRANDS"):
        return Path(env)
    if company := find_company_root():
        return company / BRANDS
    return _without_company(root)


# --- reading and writing YAML -------------------------------------------------------------

class _Loader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):  # type: ignore[misc]
    """Safe loading that refuses duplicate keys, so a second entry cannot silently replace a locked one."""


def _mapping(loader, node):
    seen = set()
    for key_node, _ in node.value:
        if key_node.tag == "tag:yaml.org,2002:merge":
            continue
        key = loader.construct_object(key_node, deep=True)
        if key in seen:
            raise yaml.constructor.ConstructorError("while reading a mapping", node.start_mark,
                                                    f"found duplicate key '{key}'", key_node.start_mark)
        seen.add(key)
    loader.flatten_mapping(node)
    return loader.construct_mapping(node, deep=True)


_Loader.add_constructor("tag:yaml.org,2002:map", _mapping)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _read(path: Path):
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise BrandError(f"{path} is missing") from None
    except (OSError, UnicodeDecodeError) as e:
        raise BrandError(f"cannot read {path}: {e}") from None
    try:
        return yaml.load(text, Loader=_Loader)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        where = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        problem = getattr(e, "problem", None) or str(e)
        raise BrandError(f"{path} is not valid YAML{where}: {problem}") from None


def _dump(data) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


def _tmp(path: Path, text: str | bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with (os.fdopen(fd, "wb") if isinstance(text, bytes) else os.fdopen(fd, "w", encoding="utf-8")) as f:
            f.write(text)
        os.chmod(tmp, path.stat().st_mode & 0o777 if path.exists() else NEW_FILE_MODE)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return tmp


def _write(path: Path, data, text: str | None = None) -> None:
    """Replace the file in one step, so a crash never leaves half a file. Keeps the file's permissions."""
    tmp = _tmp(path, _dump(data) if text is None else text)
    try:
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _write_new(path: Path, text: str | bytes) -> bool:
    """Create the file only if it does not exist yet, atomically. False if it already exists. Bytes are written
    as they are (a person's logo or rival file)."""
    tmp = _tmp(path, text)
    try:
        os.link(tmp, path)
        return True
    except FileExistsError:
        return False
    except OSError:  # file systems without hard links
        try:
            with (open(path, "xb") if isinstance(text, bytes) else open(path, "x", encoding="utf-8")) as f:
                f.write(text)
            return True
        except FileExistsError:
            return False
    finally:
        Path(tmp).unlink(missing_ok=True)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@contextmanager
def _locked(folder: Path):
    """One writer per brand at a time (POSIX advisory lock)."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ".brandos.lock", "a") as f:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_UN)


def errors_text(e: ValidationError) -> str:
    """A short, readable version of a pydantic error."""
    parts = []
    for err in e.errors()[:6]:
        loc = ".".join(str(x) for x in err["loc"])
        msg = err["msg"].removeprefix("Value error, ")
        parts.append(f"{loc}: {msg}" if loc else msg)
    more = len(e.errors()) - 6
    return "; ".join(parts) + (f"; and {more} more" if more > 0 else "")


def _validated(model: type[BaseModel], data, label: str):
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise BrandError(f"{label}: {errors_text(e)}") from None


def _list(data, label: str) -> list:
    if data is None:
        return []
    if not isinstance(data, list):
        raise BrandError(f"{label} must be a list")
    return data


# --- brand records and file versions (FR-P0-08, FR-P0-14) ----------------------------------

# One step per old schema_version, from that version to the next. None yet: version 1 is the first (FR-P0-14).
MIGRATIONS: dict[int, Callable[[dict], dict]] = {}


def _schema_of(path: Path, data) -> int:
    """The file's schema_version. A version newer than this program is refused, never misread (FR-P0-14)."""
    version = data.get("schema_version") if isinstance(data, dict) else None
    if not isinstance(version, int) or isinstance(version, bool):
        raise BrandError(f"{path} has no schema_version number")
    if version > SCHEMA_VERSION:
        raise BrandError(f"{path} has schema_version {version}, newer than this Brand OS reads ({SCHEMA_VERSION}); "
                         "upgrade Brand OS")
    return version


def _record(data, label: str) -> Core | SubBrand:
    """A core.yaml as stored: a SubBrand when it has an extends key, otherwise a Core (ADR-004)."""
    if isinstance(data, dict) and isinstance(data.get("schema_version"), int):
        _schema_of(Path(label), data)
    return _validated(SubBrand if isinstance(data, dict) and "extends" in data else Core, data, label)


def _proposal_record(data, label: str) -> Proposal | ChangeSet:
    """A proposal file as stored: a ChangeSet when it has a `kind` key, otherwise a Proposal (ADR-007)."""
    return _validated(ChangeSet if isinstance(data, dict) and "kind" in data else Proposal, data, label)


def _proposal_text(p: Proposal | ChangeSet) -> str:
    """A proposal file's text: a Proposal with every field, as always; a ChangeSet without nulls (ADR-007)."""
    return _dump(p.model_dump(exclude_none=True) if isinstance(p, ChangeSet) else p.model_dump())


def _decision_paths(d: Decision) -> set[str]:
    """The paths a decision touched: its own path, or each change's path for a change set ('*' for a rollback)."""
    return {c.path for c in d.changes} if d.changes else {d.path}


def _old_values(d: Decision) -> list[tuple[str, str]]:
    """(path, old value) for each value a decision replaced or removed: a single path's old_value, or the `old` of
    every set and remove in a change set (ADR-008 rule 11). Adds and replaced lists have no single old value."""
    if not d.changes:
        return [(d.path, d.old_value)]
    found = []
    for c in d.changes:
        if c.op == "set" and c.old is not None:
            found.append((c.path, c.old))
        elif c.op == "remove" and c.old is not None:
            found.append((c.path, c.old.value))
    return found


def _plain(value):
    """A model as a plain dict, so the store validates it again instead of trusting an object built elsewhere."""
    return value.model_dump() if isinstance(value, BaseModel) else value


def _megabytes(n: int) -> str:
    return f"{n / (1024 * 1024):g} MB"


def _copy_in(source: Path, dest: Path) -> Path:
    """Copy a person's file into a brand folder (ADR-009): never overwriting, never empty, at most MAX_ASSET_BYTES.
    The name was checked as a FileName before this; the bytes are copied as they are, not parsed. A source that is
    a link is followed, like cp: the person chose the path (CEO ruling F7). The destination is never a link."""
    if not source.is_file():
        raise BrandError(f"{source} is not a file")
    if dest.exists() or dest.is_symlink():
        raise BrandError(f"{dest} already exists; a file in a brand folder is never overwritten")
    if source.stat().st_size > MAX_ASSET_BYTES:
        raise BrandError(f"{source} is larger than {_megabytes(MAX_ASSET_BYTES)}")
    with open(source, "rb") as f:
        data = f.read(MAX_ASSET_BYTES + 1)
    if len(data) > MAX_ASSET_BYTES:  # it grew after the size check
        raise BrandError(f"{source} is larger than {_megabytes(MAX_ASSET_BYTES)}")
    if not data:
        raise BrandError(f"{source} is empty")
    if not _write_new(dest, data):
        raise BrandError(f"{dest} already exists; a file in a brand folder is never overwritten")
    return dest


def _inside(folder: Path, *parts: str) -> Path:
    """folder/parts... for a brand's asset record or file. Refused when any part below the brand folder is a link
    (rivals/, logo/, a rival folder, a file) or when the path resolves outside the brand folder (ADR-009)."""
    path = folder
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise BrandError(f"{path} is a link; a brand's rivals/ and logo/ folders and files must be inside it, not links")
    if not path.resolve().is_relative_to(folder.resolve()):
        raise BrandError(f"{path} is outside the brand folder {folder}")
    return path


@contextmanager
def _undo_on_failure(*paths: Path) -> Iterator[None]:
    """On any failure, remove each given path that did not exist when the call began: a copied file, or a folder
    the call created, with what it put there. Nothing that existed before is touched. Hold the brand lock."""
    new = [p for p in paths if not p.exists() and not p.is_symlink()]
    try:
        yield
    except BaseException:
        for p in new:
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        raise


def _core_text(record: Core | SubBrand) -> str:
    """What core.yaml holds: a main brand in full, exactly as before sub-brands existed (BR-P0-03); a sub-brand
    with only its own keys and extends, never the parent's (FR-P0-08)."""
    return _dump(record.model_dump(exclude_defaults=True) if isinstance(record, SubBrand) else record.model_dump())


def _keep_copy(folder: Path, stem: str, text: str) -> None:
    """Save text as <folder>/<stem>.yaml, or <stem>-2.yaml and so on, never overwriting an older copy."""
    for n in range(1, 1000):
        path = folder / (f"{stem}.yaml" if n == 1 else f"{stem}-{n}.yaml")
        if path.exists() and path.read_text(encoding="utf-8") == text:
            return
        if _write_new(path, text):
            return
    raise BrandError(f"too many copies of {stem} in {folder}")


SCHEMAS: dict[str, Callable] = {"core.yaml": _record, "patterns.yaml": lambda d, label: _validated(Patterns, d, label),
                                COMPANY_FILE: lambda d, label: _validated(Company, d, label)}


def _upgraded(path: Path) -> tuple[str, str, int] | None:
    """One file brought to SCHEMA_VERSION in memory and validated: (old text, new text, old version), or None when
    it is already current. Nothing is written."""
    text = path.read_text(encoding="utf-8")
    data = _read(path)
    old = version = _schema_of(path, data)
    if old == SCHEMA_VERSION:
        return None
    while version < SCHEMA_VERSION:
        if version not in MIGRATIONS:
            raise BrandError(f"{path} has schema_version {version}, which this Brand OS cannot upgrade")
        data = {**MIGRATIONS[version](data), "schema_version": version + 1}
        version += 1
    record = SCHEMAS[path.name](data, str(path))
    new = _core_text(record) if path.name == "core.yaml" else _dump(record.model_dump(exclude_defaults=path.name == COMPANY_FILE))
    return text, new, old


# --- Phase 2 records: append-only logs and submitted files (ADR-012, ADR-013, ADR-016) ---------------------------

STAGING = ".brandos-tmp"  # <company root>/.brandos-tmp/: outside every record tree (ADR-016)
DEV_VERSION = "0.5.0.dev0"  # recorded in a Basis until brandos.__version__ exists (lane E)
SUBMISSION_ID = re.compile(r"s[1-9][0-9]{0,5}")
REVISION_ID = re.compile(r"r[1-9][0-9]{0,3}")
_SUBMITTED_NAME = TypeAdapter(FileName(SUBMISSION_FILE_TYPES))
_CHUNK = 1024 * 1024


def _record_path(folder: Path, *parts: str) -> Path:
    """folder/parts... for a Phase 2 record or file. Refused when any part below the brand folder is a link or the
    path resolves outside the brand folder (ADR-012: no link is followed below the brand folder)."""
    path = folder
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise BrandError(f"{path} is a link; Brand OS never follows a link inside a brand folder")
    if not path.resolve().is_relative_to(folder.resolve()):
        raise BrandError(f"{path} is outside the brand folder {folder}")
    return path


def _parse(text: str, label: str):
    """YAML text loaded like _read loads a file: safe, duplicate keys refused, errors a person can read."""
    try:
        return yaml.load(text, Loader=_Loader)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        where = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        raise BrandError(f"{label} is not valid YAML{where}: {getattr(e, 'problem', None) or e}") from None


def _log_entries(path: Path, model: type[BaseModel]) -> list:
    """Every entry of an append-only log, oldest first; empty when the file does not exist. Entries are never
    de-duplicated here: a clone merge's second entry is returned too (ADR-015)."""
    if not path.exists():
        return []
    return _validated(model, _read(path), str(path)).entries


def _entries_indent(text: str) -> int:
    """How far the items under the top-level `entries:` key are indented (0 for the store's own dump), so an entry
    appended to a hand-formatted file joins the same list."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(r"entries:\s*(#.*)?$", line)), None)
    if start is None:
        return 0
    for line in lines[start + 1:]:
        if line.strip() and not line.lstrip().startswith("#"):
            found = re.match(r"( *)- ", line)
            return len(found.group(1)) if found else 0
    return 0


def _appended_text(path: Path, model: type[BaseModel], entry: BaseModel) -> tuple[str, bool]:
    """The text an append-only log will hold once `entry` is appended, and whether the file is new; writes nothing.
    BrandError when the log cannot take the entry, so a caller with two appends to make can find out before either
    (ADR-013, ADR-014)."""
    data = entry.model_dump(exclude_none=True)
    if not path.exists():
        text = _dump({"schema_version": SCHEMA_VERSION, "entries": [data]})
        _validated(model, _parse(text, str(path)), str(path))
        return text, True
    old = path.read_text(encoding="utf-8")
    before = _validated(model, _parse(old, str(path)), str(path)).entries
    piece = textwrap.indent(_dump([data]), " " * _entries_indent(old))
    text = old + ("" if not old or old.endswith("\n") else "\n") + piece
    cannot = f"cannot append to {path}: its entries list must be the file's last key, as the store writes it"
    try:
        after = _validated(model, _parse(text, str(path)), str(path)).entries
    except BrandError:
        raise BrandError(cannot) from None
    if len(after) != len(before) + 1 or after[-1].model_dump(exclude_none=True) != data:
        raise BrandError(cannot)
    return text, False


def _append_entry(path: Path, model: type[BaseModel], entry: BaseModel) -> None:
    """Append one entry to an append-only log (ADR-013): history.yaml, exceptions.yaml, s<n>/decisions.yaml or
    memory/index.yaml. The old text is kept byte for byte and the entry's YAML is added after it, so the old bytes are
    always a prefix of the new ones (a person's comments and layout included). The whole new text is validated
    against `model` first, and must read back as the old entries plus this one, or nothing is written. A missing file
    is created with this entry as its first. Hold the brand lock."""
    text, new = _appended_text(path, model, entry)
    if not new:
        _write(path, None, text)
    elif not _write_new(path, text):
        raise BrandError(f"{path} appeared while it was being written; try again")


def _read_capped(fd: int, limit: int) -> bytes:
    """At most limit + 1 bytes from an open file, so a file larger than the limit (or growing while read) shows as
    too large instead of being cut."""
    parts, size = [], 0
    while size <= limit:
        chunk = os.read(fd, min(_CHUNK, limit + 1 - size))
        if not chunk:
            break
        parts.append(chunk)
        size += len(chunk)
    return b"".join(parts)


def _plain_regular_file(source: Path) -> os.stat_result:
    """The lstat of a submitted file, refused unless it is a regular file with one name and no link anywhere in its
    path (ADR-016 steps 1 and 2): links, hard links, FIFOs, devices and folders never reach an open."""
    if os.path.realpath(source) != os.path.abspath(source):
        raise BrandError(f"{source}: its path goes through a link; submit the file itself, not a link to it")
    try:
        info = os.lstat(source)
    except FileNotFoundError:
        raise BrandError(f"{source} does not exist") from None
    except OSError as e:
        raise BrandError(f"cannot read {source}: {e}") from None
    if stat.S_ISDIR(info.st_mode):
        raise BrandError(f"{source} is a folder; submit the files in it")
    if not stat.S_ISREG(info.st_mode):
        raise BrandError(f"{source} is not a regular file (a pipe, a device or a socket); submit a plain file")
    if info.st_nlink != 1:
        raise BrandError(f"{source} has {info.st_nlink} names (a hard link); submit a plain copy of the file")
    if info.st_size > MAX_SUBMISSION_FILE_BYTES:
        raise BrandError(f"{source} is larger than {_megabytes(MAX_SUBMISSION_FILE_BYTES)}")
    return info


def _opened_path(fd: int) -> str | None:
    """The path of the file an open descriptor refers to, as the system knows it now: /proc/self/fd on Linux,
    fcntl F_GETPATH on macOS; None where neither exists (OQ-P2-12)."""
    try:
        return os.readlink(f"/proc/self/fd/{fd}")
    except OSError:
        pass
    if (getpath := getattr(fcntl, "F_GETPATH", None)) is not None:
        try:
            return os.fsdecode(fcntl.fcntl(fd, getpath, bytes(1024)).split(b"\0", 1)[0])
        except OSError:
            return None
    return None


def _submitted_name(source: Path) -> str:
    try:
        return _SUBMITTED_NAME.validate_python(source.name)
    except ValidationError as e:
        raise BrandError(f"{source}: the file name {errors_text(e)}; rename the file and submit again") from None


def _stage_files(sources: list[Path], dest: Path) -> list[SubmittedFile]:
    """Copy submitted files into `dest`, a new folder inside a staging folder (ADR-016), and return what was kept.
    Called before the brand lock is taken. Count, names, extensions, case-only duplicates and sizes are checked for
    every file before any byte is kept. Then each file is opened O_NOFOLLOW | O_NONBLOCK, refused unless fstat shows
    the same regular file lstat saw (no swap between check and open), read up to the limit plus one byte (more is
    refused, never cut), hashed and written with _write_new. The sha256 recorded is of the bytes kept."""
    sources = [Path(s) for s in sources]
    if not sources:
        raise BrandError("submit at least one file")
    if len(sources) > MAX_SUBMISSION_FILES:
        raise BrandError(f"{len(sources)} files; a submission or revision takes at most {MAX_SUBMISSION_FILES}")
    names: dict[str, Path] = {}
    checked = []
    for source in sources:
        seen = _plain_regular_file(source)
        name = _submitted_name(source)
        if name.casefold() in names:
            raise BrandError(f"{source} and {names[name.casefold()]} have the same name (ignoring case); rename one")
        names[name.casefold()] = source
        checked.append((source, name, seen))
    dest.mkdir(parents=True, exist_ok=True)
    kept = []
    for source, name, seen in checked:
        try:
            fd = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        except OSError as e:
            raise BrandError(f"cannot open {source}: {e}") from None
        try:
            # O_NOFOLLOW guards only the last part of the path: a folder above it swapped for a link after the
            # realpath check would carry another file in, so the file opened must still be at the path checked.
            opened = _opened_path(fd)
            if opened is None:
                raise BrandError(f"{source}: this system cannot tell which file was opened, so Brand OS cannot check "
                                 "that no folder above it changed; it refuses rather than guess")
            if opened != os.path.abspath(source):
                raise BrandError(f"{source}: a folder above it changed while it was being submitted (the file opened is "
                                 f"{opened}); submit it again")
            now = os.fstat(fd)
            if not stat.S_ISREG(now.st_mode) or (now.st_dev, now.st_ino) != (seen.st_dev, seen.st_ino):
                raise BrandError(f"{source} changed while it was being submitted; submit it again")
            data = _read_capped(fd, MAX_SUBMISSION_FILE_BYTES)
        finally:
            os.close(fd)
        if len(data) > MAX_SUBMISSION_FILE_BYTES:
            raise BrandError(f"{source} is larger than {_megabytes(MAX_SUBMISSION_FILE_BYTES)} (it grew while it was "
                             "read); it is refused, never cut")
        if not data:
            raise BrandError(f"{source} is empty")
        if not _write_new(dest / name, data):
            raise BrandError(f"{dest / name} already exists")
        kept.append(SubmittedFile(name=name, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data)))
    return kept


def _patterns_ref(holder: str, path: Path) -> PatternsRef:
    """A patterns.yaml as a Basis records it: its holder, its stated version and the sha256 of its bytes, all from one
    read (ADR-018)."""
    try:
        data = path.read_bytes()
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise BrandError(f"cannot read {path}: {e}") from None
    record = _validated(Patterns, _parse(text, str(path)), str(path))
    return PatternsRef(holder=holder, version=record.version, sha256=hashlib.sha256(data).hexdigest())


def _file_sha(path: Path) -> str | None:
    """sha256 of a file's bytes, read in chunks; None when it does not exist."""
    if not path.exists():
        return None
    if not path.is_file():
        raise BrandError(f"{path} is not a file")
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


# --- rule data shapes that only the store checks -------------------------------------------

class Note(Strict):
    id: Slug
    kind: Literal["design", "psychology"]
    p: int = Field(ge=1)
    note: Text
    q: Text


class ConflictSide(Strict):
    rule: Slug | None
    rating: Literal["strong", "moderate", "expert", "weak"]
    basis: Text
    fits: Text


class Conflict(Strict):
    topic: Text
    sides: list[ConflictSide] = Field(min_length=1)
    resolution: Text
    decided_by: Text


class Store:
    def __init__(self, root: Path = ROOT, brands: Path | None = None, company: Path | None = None):
        """root: the program's data (rules, art, template). brands: an explicit brands folder. company: an explicit
        company root (the folder holding brandos.toml); otherwise it is discovered (FR-P0-06, ADR-003)."""
        self.root = Path(root)
        self._brands = Path(brands) if brands else None
        self._company = Path(company) if company else None
        self._rules_cache: tuple | None = None
        self._pin = threading.local()

    def _where(self) -> tuple[Path, Path | None]:
        """The brands folder and the company root, found together with at most one discovery walk (ADR-003).
        Settings come from the same place as the brands: with a named brands folder (brands= or BRANDOS_BRANDS)
        nothing is discovered from cwd."""
        if where := getattr(self._pin, "where", None):
            return where
        if self._brands or self._company:
            return self._brands or self._company / BRANDS, self._company or company_root_beside(self._brands)
        if env := os.environ.get("BRANDOS_BRANDS"):
            return Path(env), company_root_beside(Path(env))
        if company := find_company_root():
            return company / BRANDS, company
        return _without_company(self.root), None

    @contextmanager
    def pinned(self) -> Iterator[None]:
        """Find the brands folder and company root once for a group of reads and writes, such as one review() or
        one approval, so every step sees the same folders and discovery walks once. Nests; per thread."""
        if getattr(self._pin, "where", None):
            yield
            return
        self._pin.where = self._where()
        try:
            yield
        finally:
            self._pin.where = self._pin.config = None

    @property
    def brands_dir(self) -> Path:
        """Resolved on every use (outside pinned()), so brands created after start-up are found."""
        return self._where()[0]

    # --- company level (seams: ADR-003, ADR-005)
    @property
    def company_root(self) -> Path | None:
        """The company repo root, or None outside a company repo (FR-P0-06, ADR-003)."""
        return self._where()[1]

    @property
    def config(self) -> Config:
        """The company's brandos.toml, or Config() when there is none (FR-P0-03, BR-P0-03). Every check reads its
        thresholds and switched-off rules from here, however it is reached (BR-P0-02, ADR-005).

        Every id in rules.off must be a loaded rule (built-in or company), checked here so a typo is an error on
        every path that reads settings, not only get_rules (FR-P0-03)."""
        config = self._settings()
        if config.rules.off:  # nothing to check otherwise, so a store without settings never needs the rules
            settings.check_rule_ids(config, {r.id for r in self._load_rules(config)[0]})
        return config

    def _settings(self) -> Config:
        """brandos.toml as loaded, before its rule ids are checked. Inside pinned() it is loaded once (ADR-005)."""
        if (config := getattr(self._pin, "config", None)) is not None:
            return config
        config = settings.load_config(self.company_root)
        if getattr(self._pin, "where", None):
            self._pin.config = config
        return config

    def company(self) -> Company | None:
        """company.yaml validated against this store's brands, or None when there is none (FR-P0-05)."""
        return settings.load_company(self.company_root, self.brands())

    def new_company(self, root: Path, company: Company) -> Path:
        """Create <root>/company.yaml; refuse when it exists (FR-P0-11, BR-P0-04). Used by brandos init."""
        company = _validated(Company, company.model_dump() if isinstance(company, Company) else company, COMPANY_FILE)
        path = Path(root) / COMPANY_FILE
        if not _write_new(path, _dump(company.model_dump(exclude_defaults=True))):
            raise BrandError(f"{path} already exists")
        return path

    # --- brands
    def _dir(self, brand: str) -> Path:
        if not isinstance(brand, str) or not SLUG.fullmatch(brand):
            raise BrandError(f"'{brand}' is not a valid brand id (lower case letters, digits, - and _)")
        path = self.brands_dir / brand
        if not (path / "core.yaml").is_file():
            raise BrandError(f"no brand '{brand}' in {self.brands_dir}; available: {', '.join(self.brands()) or 'none'}")
        return path

    def brands(self) -> list[str]:
        return sorted(p.parent.name for p in self.brands_dir.glob("*/core.yaml")
                      if SLUG.fullmatch(p.parent.name) and p.is_file())

    def new(self, brand: str, name: str, extends: str | None = None) -> Path:
        """Start a brand from the sample's shape. A person must then replace every value.

        With extends: a sub-brand file holding only schema_version, id, name, version and extends (FR-P0-12);
        the parent must resolve, and the new brand may not have more than MAX_EXTENDS_DEPTH ancestors.
        """
        if not SLUG.fullmatch(brand):
            raise BrandError(f"'{brand}' is not a valid brand id (lower case letters, digits, - and _)")
        if extends is not None:
            ancestors = len(self._resolved(extends))  # the parent and its own ancestors
            if ancestors > MAX_EXTENDS_DEPTH:
                raise BrandError(f"'{brand}' would have {ancestors} parent brands through '{extends}'; a sub-brand may "
                                 f"have at most {MAX_EXTENDS_DEPTH}")
            record = _validated(SubBrand, {"schema_version": SCHEMA_VERSION, "id": brand, "name": name,
                                           "version": "0.1", "extends": extends}, "new sub-brand")
            header = f"# A sub-brand of {extends}. It uses every {extends} value and holds only what differs.\n"
            text = header + _core_text(record)
        else:
            template = self.root / "brands" / "sample" / "core.yaml"
            if not template.is_file():
                raise BrandError(f"the starting template {template} is missing; reinstall Brand OS or set BRANDOS_HOME")
            data = _read(template)
            data.update(id=brand, name=name, version="0.1")
            _validated(Core, data, "new brand")
            text = "# Starting values copied from the invented sample. Replace every value and reason.\n" + _dump(data)
        path = self.brands_dir / brand / "core.yaml"
        if not _write_new(path, text):
            raise BrandError(f"brand '{brand}' already exists at {path}")
        return path

    def new_patterns(self, brand: str) -> Path:
        """Start an empty patterns.yaml for a brand that has none (FR-P0-11, BR-P0-04). A person writes the patterns."""
        record = _validated(Patterns, {"schema_version": SCHEMA_VERSION, "version": "0.1", "patterns": []}, "new patterns")
        path = self._dir(brand) / "patterns.yaml"
        text = "# Patterns for recurring jobs. A person writes them; agents read them with get_patterns.\n" + _dump(record.model_dump())
        if not _write_new(path, text):
            raise BrandError(f"{path} already exists")
        return path

    def own(self, brand: str) -> Core | SubBrand:
        """The brand's core.yaml exactly as stored: a Core for a main brand, a SubBrand for a sub-brand. Every write
        path starts from this, never from core(), so a resolved view is never written (FR-P0-08, ADR-004)."""
        path = self._dir(brand) / "core.yaml"
        record = _record(_read(path), str(path))
        if record.id != brand:
            raise BrandError(f"{path} has id '{record.id}' but is in folder '{brand}'")
        return record

    def _resolved(self, brand: str) -> list[tuple[Core | SubBrand, Core]]:
        """Each brand in the chain, child first, as (its own record, its resolved view) (FR-P0-08, ADR-004).
        Each file is read once."""
        records: dict[str, Core | SubBrand] = {}

        def extends_of(b: str) -> str | None:
            records[b] = self.own(b)
            return records[b].extends

        chain = [records[b] for b in parent_chain(brand, extends_of)]
        views: list[Core] = [chain[-1]]  # parent_chain ends at a main brand, which reads as a Core
        for record in reversed(chain[:-1]):
            views.append(overlay(views[-1], record))
        return list(zip(chain, reversed(views), strict=True))

    def _resolve(self, record: Core | SubBrand) -> Core:
        """The resolved view of a record that is not (yet) on disk, such as a changed or restored one."""
        return overlay(self.core(record.extends), record) if isinstance(record, SubBrand) else record

    def core(self, brand: str) -> Core:
        """The brand as every reader sees it: for a sub-brand, its parents overlaid with it. Never written."""
        return self._resolved(brand)[0][1]

    def lineage(self, brand: str) -> list[BrandRef]:
        """The brand and each ancestor with the version read, child first (FR-P0-10). Every adapter output for a
        brand names these. A main brand gives one entry."""
        return [BrandRef(id=own.id, version=own.version) for own, _ in self._resolved(brand)]

    def projects(self, brand: str) -> list[str]:
        """Project ids: folders under <brand>/projects/ whose names are valid slugs, sorted (FR-P0-07)."""
        folder = self._dir(brand) / PROJECTS
        if not folder.is_dir():
            return []
        return sorted(p.name for p in folder.iterdir() if p.is_dir() and SLUG.fullmatch(p.name))

    def migrate(self, brand: str | None = None) -> list[Path]:
        """Upgrade the brand's files (or every brand's, and company.yaml) to SCHEMA_VERSION in place, keeping a copy
        of each changed file in history/. Returns the files changed; empty when current. A newer schema_version
        than this program knows is a BrandError (FR-P0-14). Every step runs and every result is validated for every
        file before the first write, with every brand locked, so a failure changes nothing."""
        with self.pinned(), ExitStack() as locks:
            folders = [self._dir(b) for b in ([brand] if brand is not None else self.brands())]
            files = [(f / name, f / "history") for f in folders for name in ("core.yaml", "patterns.yaml")]
            if brand is None and (root := self.company_root):
                files.append((root / COMPANY_FILE, root / "history"))  # no lock file at the company root
            for folder in sorted(folders):  # one order for every caller, so two migrations cannot deadlock
                locks.enter_context(_locked(folder))
            plans = [(path, history, plan) for path, history in files if path.is_file() and (plan := _upgraded(path))]
            for path, history, (old_text, new_text, old) in plans:
                _keep_copy(history, f"schema-{old}-{path.stem}", old_text)  # not core-*: history() lists those
                _write(path, None, new_text)
            return [path for path, _, _ in plans]

    def edited_by_hand(self, brand: str) -> str | None:
        """A warning if core.yaml differs from what the last decision wrote. A sub-brand reads its parents too, so the
        first brand in its lineage whose file was edited by hand is named (FR-P0-08)."""
        for ref in self.lineage(brand):
            last = next((d for d in reversed(self.decisions(ref.id)) if d.core_sha256), None)
            if not last:
                continue
            text = (self._dir(ref.id) / "core.yaml").read_text(encoding="utf-8")
            if _sha(text) == last.core_sha256:
                continue
            since = f"outside an approval since version {last.version} ({last.date})"
            if ref.id == brand:
                return f"core.yaml was changed {since}"
            return f"{ref.id}'s core.yaml was changed {since}; {brand} inherits from it"
        return None

    # --- rules
    def _rule_files(self, config: Config) -> tuple[list[Path], list[Path], Path]:
        folder = self.root / "rules"
        if not folder.is_dir():
            raise BrandError(f"no rules folder at {folder}; set BRANDOS_HOME to the Brand OS folder "
                             "or install it with pip install -e")
        files = sorted(folder.glob("*.yaml"))
        if not files:
            raise BrandError(f"no rule files in {folder}")
        files += settings.company_rule_files(self.company_root, config)  # FR-P0-04
        return files, sorted((folder / "evidence").glob("*.yaml")), folder / "conflicts" / "conflicts.yaml"

    def _rule_label(self, file: Path) -> str:
        """A rule file as a person finds it: built-in ones as rules/<file> (built-in), the company's as a path from
        the company folder, so a company design.yaml clashing with the built-in one names both (FR-P0-04)."""
        path, builtin = file.resolve(), (self.root / "rules").resolve()
        if path.is_relative_to(builtin):
            return f"rules/{path.relative_to(builtin).as_posix()} (built-in)"
        if (root := self.company_root) and path.is_relative_to(root.resolve()):
            return f"{root.resolve().name}/{path.relative_to(root.resolve()).as_posix()}"
        return str(path)

    def _load_rules(self, config: Config | None = None) -> tuple[list[Rule], list[Conflict]]:
        """Every rule and conflict, switched on or off; config is passed when the caller already holds it."""
        files, note_files, conflicts_file = self._rule_files(config or self._settings())
        everything = [*files, *note_files] + ([conflicts_file] if conflicts_file.exists() else [])
        key = tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in everything)
        if self._rules_cache and self._rules_cache[0] == key:
            return self._rules_cache[1], self._rules_cache[2]

        rules: list[Rule] = []
        where: dict[str, str] = {}
        for f in files:
            data = _read(f)
            if not isinstance(data, list) or not data:
                raise BrandError(f"{f} must be a non-empty list of rules")
            label = self._rule_label(f)
            for i, raw in enumerate(data, 1):
                rid = raw.get("id", "?") if isinstance(raw, dict) else "?"
                rule = _validated(Rule, raw, f"{label}, rule {i} ({rid})")
                if rule.id in where:
                    raise BrandError(f"rule id '{rule.id}' is used twice: in {where[rule.id]} and {label}")
                where[rule.id] = label
                rules.append(rule)

        notes: dict[str, str] = {}
        for f in note_files:
            for i, raw in enumerate(_list(_read(f), str(f)), 1):
                note = _validated(Note, raw, f"{f.name}, note {i}")
                if note.id in notes:
                    raise BrandError(f"evidence note '{note.id}' is used twice: in {notes[note.id]} and {f.name}")
                notes[note.id] = f.name

        by_id = {r.id: r for r in rules}
        for r in rules:
            if missing := set(r.sources) - notes.keys():
                raise BrandError(f"rule '{r.id}' cites unknown notes: {', '.join(sorted(missing))}")
            if r.evidence in ("research", "expert_opinion") and not r.sources:
                raise BrandError(f"rule '{r.id}' is labelled {r.evidence} but has no sources")
            if r.id in r.conflicts_with:
                raise BrandError(f"rule '{r.id}' lists itself in conflicts_with")
            for other in r.conflicts_with:
                if other not in by_id:
                    raise BrandError(f"rule '{r.id}' conflicts with unknown rule '{other}'")
                if r.id not in by_id[other].conflicts_with:
                    raise BrandError(f"rule '{r.id}' conflicts with '{other}', but '{other}' does not list '{r.id}'")
            if r.conflicts_with and not r.applies_when:
                raise BrandError(f"rule '{r.id}' is in a conflict, so it needs applies_when")

        conflicts: list[Conflict] = []
        if conflicts_file.exists():
            for i, raw in enumerate(_list(_read(conflicts_file), str(conflicts_file)), 1):
                c = _validated(Conflict, raw, f"conflicts.yaml, topic {i}")
                named = [s.rule for s in c.sides if s.rule]
                for rid in named:
                    if rid not in by_id:
                        raise BrandError(f"conflicts.yaml topic '{c.topic}' names unknown rule '{rid}'")
                for a in named:
                    for b in named:
                        if a != b and b not in by_id[a].conflicts_with:
                            raise BrandError(f"conflicts.yaml pairs '{a}' and '{b}', but '{a}' does not list '{b}' in conflicts_with")
                conflicts.append(c)

        self._rules_cache = (key, rules, conflicts)
        return rules, conflicts

    def rules(self, stage: str | None = None, engine: str | None = None) -> list[Rule]:
        """Switched-on rules (FR-P0-03), filtered by stage and engine. A rule that is off is also left out of every
        other rule's conflicts_with, so no output names it."""
        config = self.config
        off = set(config.rules.off)
        rules = [r if not off & set(r.conflicts_with) else
                 r.model_copy(update={"conflicts_with": [c for c in r.conflicts_with if c not in off]})
                 for r in settings.active_rules(self._load_rules(config)[0], config)]
        return [r for r in rules if (not stage or stage in r.stages) and (not engine or engine in r.engines)]

    def conflicts(self, rule_ids: set[str] | None = None) -> list[Conflict]:
        """Rated disagreements between rules, optionally only those touching the given rules. A disagreement that
        names a rule that is off is left out (FR-P0-03)."""
        config = self.config
        off = set(config.rules.off)
        conflicts = [c for c in self._load_rules(config)[1] if not any(s.rule in off for s in c.sides)]
        if rule_ids is None:
            return conflicts
        return [c for c in conflicts if any(s.rule in rule_ids for s in c.sides)]

    def folder(self, brand: str) -> Path:
        """The brand's own folder, for files it references."""
        return self._dir(brand)

    def _pattern_files(self, brand: str) -> list[tuple[str, Core, Patterns]]:
        """Each patterns.yaml in the chain, child first, with the brand that holds it and that brand's resolved view.
        A person writes these files."""
        found = []
        for own, view in self._resolved(brand):
            path = self.brands_dir / own.id / "patterns.yaml"
            if path.exists():
                found.append((own.id, view, _validated(Patterns, _read(path), str(path))))
        return found

    def patterns(self, brand: str) -> Patterns | None:
        """The brand's patterns, or None if no brand in its chain has a patterns.yaml. A sub-brand gets its own
        patterns first, then its parents'; it adds patterns but cannot replace one (ADR-004). Each file's colors and
        fonts are checked against the brand that holds it."""
        files = self._pattern_files(brand)
        if not files:
            return None
        return files[0][2].model_copy(update={"patterns": self._merged_patterns(brand, files)})

    def _merged_patterns(self, brand: str, files: list[tuple[str, Core, Patterns]]) -> list[Pattern]:
        """Every pattern in the chain's files, child first, each checked against the brand that holds it. Raises on a
        duplicate id or an unknown color, font or rule."""
        rule_ids = {r.id for r in self._load_rules()[0]}  # a pattern may name a rule that is off
        owner: dict[str, str] = {}
        merged: list[Pattern] = []
        for holder, core, found in files:
            ids = [p.id for p in found.patterns]
            if len(ids) != len(set(ids)):
                raise BrandError("patterns.yaml has duplicate pattern ids" + (f" in {holder}" if holder != brand else ""))
            for p in found.patterns:
                if p.id in owner:
                    raise BrandError(f"pattern '{p.id}' is in both {owner[p.id]} and {holder}; a sub-brand adds patterns, "
                                     "it cannot replace its parent's")
                owner[p.id] = holder
                for kind, used, known in (("colors", p.colors, core.colors), ("fonts", p.fonts, core.type), ("rules", p.rules, rule_ids)):
                    if unknown := set(used) - set(known):
                        raise BrandError(f"pattern '{p.id}' {kind} not in the brand: {', '.join(sorted(unknown))}")
            merged += found.patterns
        return merged

    def pattern_owner(self, brand: str, pattern: str) -> str:
        """The brand whose patterns.yaml holds the pattern: its references are paths in that brand's folder."""
        holder = next((h for h, _, found in self._pattern_files(brand) for p in found.patterns if p.id == pattern), None)
        if holder is None:
            raise BrandError(f"no pattern '{pattern}' for brand '{brand}'")
        return holder

    def art(self):
        """The art catalog and dialogue."""
        folder = self.root / "art"
        if not folder.is_dir():
            raise BrandError(f"no art folder at {folder}; set BRANDOS_HOME to the Brand OS folder")
        return (_validated(Catalog, _read(folder / "forms.yaml"), "art/forms.yaml"),
                _validated(Dialogue, _read(folder / "dialogue.yaml"), "art/dialogue.yaml"))

    # --- decisions and proposals
    def decisions(self, brand: str) -> list[Decision]:
        path = self._dir(brand) / "decisions.yaml"
        if not path.exists():
            return []
        return [_validated(Decision, d, f"{path}, entry {i}") for i, d in enumerate(_list(_read(path), str(path)), 1)]

    def retired_colors(self, brand: str) -> dict[str, str]:
        """Old color values and the color each one used to be. A sub-brand also retires what its parents retired;
        its own decisions win on the same value. A change set retires the old value of every color it set or
        removed (ADR-008 rule 11)."""
        chain = self._resolved(brand)
        live = {c.value for c in chain[0][1].colors.values()}
        return {old: path.split(".")[1] for own, _ in reversed(chain) for d in self.decisions(own.id)
                if d.outcome == "approved" for path, old in _old_values(d)
                if path.startswith("colors.") and old not in live}

    def _proposal_files(self, brand: str) -> list[Path]:
        return sorted((self._dir(brand) / "proposals").glob("p*.yaml"))

    def proposals(self, brand: str, status: str | None = "open") -> list[Proposal | ChangeSet]:
        """Every proposal file, a ChangeSet when it has a `kind` key and a Proposal otherwise (ADR-007)."""
        found = [_proposal_record(_read(p), str(p)) for p in self._proposal_files(brand)]
        return [p for p in found if status is None or p.status == status]

    def _options(self, core: Core) -> str:
        options = [f"{s}.{k}" for s in SECTIONS for k in getattr(core, s)]
        options += [f"art.{k}" for k in ART_KEYS if k not in core.art]
        return ", ".join(options)

    def _set_item(self, data: dict, core: Core, path: str, value: str, reason: str) -> tuple[str, str]:
        """Set one item value in `data`, a brand's own record as a plain dict, without validating it; return the old
        value and its status (ADR-008 rule 1). The old value and status come from the resolved view `core`, so an
        inherited locked item stays locked; the change lands in the own record only (FR-P0-09, ADR-004). A sub-brand
        overriding an inherited item gets a copy of it with the new value, the resolved status and the reason. A
        missing art.medium, art.style or art.system is added as a flexible item. Shared by the single path and the
        change-set applier, so both write the same item."""
        section, dot, key = path.partition(".")
        if not dot or section not in SECTIONS or not SLUG.fullmatch(key):
            raise BrandError(f"'{path}' is not a value path; choose one of: {self._options(core)}")
        items = getattr(core, section)
        if section == "art" and key in ART_KEYS and key not in items:
            item, old, status = {"value": value, "status": "flexible", "reason": reason}, NONE, "flexible"
        elif key not in items:
            raise BrandError(f"cannot change '{path}'; choose one of: {self._options(core)}")
        else:
            old, status = items[key].value, items[key].status
            mine = data[section].get(key)
            item = dict(mine) if mine else {**items[key].model_dump(), "reason": reason}
            item["value"] = value
        data[section][key] = item
        return old, status

    def _with_value(self, own: Core | SubBrand, core: Core, path: str, value: str,
                    reason: str = "set by proposal") -> tuple[Core | SubBrand, Core, str, str]:
        """One value changed: the brand's own record as it will be stored, its resolved view, the old value and its
        status (the single path: _set_item, then one validation)."""
        data = own.model_dump()
        old, status = self._set_item(data, core, path, value, reason)
        changed = _validated(type(own), data, path)
        return changed, self._resolve(changed), old, status

    def _art_id(self, path: str, value: str) -> None:
        """art.medium and art.style hold catalogue ids, however they arrive (propose, set or add; ADR-008 rules 1, 2)."""
        if path in ("art.medium", "art.style"):
            catalog, _ = self.art()
            forms = catalog.mediums if path == "art.medium" else catalog.styles
            if value not in {f.id for f in forms}:
                raise BrandError(f"{path} must be a {path[4:]} id from art/forms.yaml, such as {forms[0].id}")

    def _save_proposal(self, folder: Path, brand: str, build: Callable[[str], Proposal | ChangeSet]) -> Proposal | ChangeSet:
        """Write a new proposal file under the next free p<n> id, never overwriting one. Hold the brand lock."""
        taken = [int(m.group(1)) for f in self._proposal_files(brand) if (m := re.fullmatch(r"p(\d+)", f.stem))]
        n = max(taken, default=0) + 1
        while True:
            proposal = build(f"p{n:04d}")
            if _write_new(folder / "proposals" / f"{proposal.id}.yaml", _proposal_text(proposal)):
                return proposal
            n += 1

    def propose(self, brand: str, path: str, new_value: str, reason: str, evidence: list[str], proposed_by: str) -> Proposal:
        """Record a suggested change. The Core itself is untouched."""
        folder = self._dir(brand)
        own, core = self._resolved(brand)[0]
        if not isinstance(reason, str) or not reason.strip():
            raise BrandError("a reason is required")
        if not isinstance(path, str) or path.count(".") != 1:
            raise BrandError(f"'{path}' is not a value path; choose one of: {self._options(core)}")
        if path.startswith("colors."):
            new_value = normalize(new_value)
        self._art_id(path, new_value)
        _, changed, old, status = self._with_value(own, core, path, new_value, reason)
        if new_value == old:
            raise BrandError(f"{path} is already {old}")
        evidence = [e.strip() for e in evidence if isinstance(e, str) and e.strip()]
        if status == "locked" and not evidence:
            raise BrandError(f"{path} is locked, so the proposal needs evidence")
        fields: dict[str, Any] = {"path": path, "old_value": old, "new_value": new_value, "reason": reason.strip(),
                                  "evidence": evidence, "proposed_by": proposed_by, "created": _now(),
                                  "base_version": core.version, "findings": check_core(changed, self.config)}
        _validated(Proposal, {"id": "p0000", **fields}, "proposal")
        with _locked(folder):
            return self._save_proposal(folder, brand, lambda pid: Proposal(id=pid, **fields))

    def propose_changes(self, brand: str, changes: list[Change | dict], reason: str, evidence: list[str],
                        proposed_by: str) -> ChangeSet:
        """Record several changes as one proposal, decided as one (FR-BB-09, ADR-007, ADR-008). The changes are
        applied in memory to own(brand), validated whole and checked with check_core before the set is saved; a
        schema or Core failure saves nothing. A locked change needs its own evidence (OQ-BB-04). Shares the p<n> id
        sequence with propose(). approve, preview and reject take a change set's id like any proposal's."""
        folder = self._dir(brand)
        own, core = self._resolved(brand)[0]
        if not isinstance(reason, str) or not reason.strip():
            raise BrandError("a reason is required")
        if not isinstance(evidence, list):
            raise BrandError("evidence must be a list of lines")
        evidence = [e.strip() for e in evidence if isinstance(e, str) and e.strip()]
        head = {"kind": "change_set", "reason": reason.strip(), "evidence": evidence, "proposed_by": proposed_by,
                "base_version": core.version}
        draft = _validated(ChangeSet, {"id": "p0000", "changes": changes, "created": "now", **head}, "change set")
        _, changed, filled, _ = self._apply_changes(own, core, draft.changes, draft.reason)
        if why := self._pattern_break(brand, core, changed):
            raise BrandError(f"this set would break patterns.yaml ({why}); change the pattern first or keep that key")
        fields: dict[str, Any] = {**head, "changes": filled, "created": _now(), "findings": check_core(changed, self.config)}
        _validated(ChangeSet, {"id": "p0000", **fields}, "change set")
        with _locked(folder):
            return self._save_proposal(folder, brand, lambda pid: ChangeSet(id=pid, **fields))

    def _apply_changes(self, own: Core | SubBrand, core: Core, changes: list, reason: str
                       ) -> tuple[Core | SubBrand, Core, list, bool]:
        """A change set applied to the brand's own record (ADR-008 rules 0 to 5 and 7): the changed own record, its
        resolved view, the changes with `old` filled, and whether the version takes a major step.

        Rule 0: the changes go in list order onto a plain dict and the result is validated once, at the end; every
        old value and status is read from `core`, the resolved view before the first change (one change per path).
        A palette swap passes through states no Core accepts, so nothing is validated in between."""
        data = own.model_dump()
        filled: list = []
        major = False
        for c in changes:
            if c.op == "set" and c.path == NAME_PATH:
                if c.value == core.name:
                    raise BrandError(f"name is already {core.name}")
                data["name"] = c.value
                filled.append(c.model_copy(update={"old": core.name}))
                major = True  # OQ-BB-05 assumption: a rename is a major version, without evidence
            elif c.op == "set":
                section, key = c.path.split(".")
                if key not in getattr(core, section) and not (section == "art" and key in ART_KEYS):
                    raise BrandError(f"cannot set '{c.path}': the brand has no such key; use op add to add it")
                try:
                    value = normalize(c.value) if section == "colors" else c.value
                except ValueError as e:
                    raise BrandError(f"{c.path}: {e}") from None
                self._art_id(c.path, value)
                current = getattr(core, section).get(key)
                old, status = self._set_item(data, core, c.path, value, reason)
                if c.reason is not None:  # CR-9: a new reason; status and role stay. None keeps the item's reason.
                    data[section][key]["reason"] = c.reason
                if value == old and (c.reason is None or current is None or c.reason == current.reason):
                    raise BrandError(f"{c.path} is already {old}; leave it out of the set")
                major |= self._locked_change(c, status)
                filled.append(c.model_copy(update={"value": value, "old": old}))
            elif c.op == "add":
                section, key = c.path.split(".")
                if key in getattr(core, section):
                    raise BrandError(f"cannot add '{c.path}': the brand already has it; use op set to change its value")
                self._art_id(c.path, c.item.value)
                data[section][key] = c.item.model_dump()
                major |= c.item.status == "locked"
                filled.append(c)
            elif c.op == "remove":
                section, key = c.path.split(".")
                if key not in data[section]:
                    if key in getattr(core, section):
                        raise BrandError(f"cannot remove '{c.path}': only a parent brand holds it, and a sub-brand cannot "
                                         "remove its parent's key (OQ-P0-08)")
                    raise BrandError(f"cannot remove '{c.path}': the brand has no such key")
                old_item = getattr(core, section)[key]
                major |= self._locked_change(c, old_item.status)
                del data[section][key]
                filled.append(c.model_copy(update={"old": old_item}))
            else:  # replace pairs or competitors: the record's own list (on a sub-brand it replaces the parent's)
                old_list = list(getattr(core, c.path))
                if c.value == old_list:
                    raise BrandError(f"{c.path} is already that list; leave it out of the set")
                data[c.path] = [x.model_dump() for x in c.value]
                filled.append(c.model_copy(update={"old": old_list}))
        changed_own = _validated(type(own), data, "change set")
        return changed_own, self._resolve(changed_own), filled, major

    @staticmethod
    def _locked_change(change, status: str) -> bool:
        """True when a set or remove touches a locked item; it then needs evidence of its own (ADR-008 rule 5).
        // OQ-BB-04 assumption: the set's own evidence does not count."""
        if status != "locked":
            return False
        if not [e for e in change.evidence if e.strip()]:
            raise BrandError(f"{change.path} is locked, so this change needs evidence of its own; the set's evidence "
                             "does not count (OQ-BB-04)")
        return True

    def _get(self, brand: str, proposal_id: str) -> Proposal | ChangeSet:
        if not isinstance(proposal_id, str) or not re.fullmatch(r"p\d+", proposal_id):
            raise BrandError(f"'{proposal_id}' is not a proposal id such as p0001")
        path = self._dir(brand) / "proposals" / f"{proposal_id}.yaml"
        if not path.is_file():
            raise BrandError(f"no proposal '{proposal_id}'")
        return _proposal_record(_read(path), str(path))

    def _open(self, brand: str, proposal_id: str) -> Proposal | ChangeSet:
        p = self._get(brand, proposal_id)
        if p.status != "open":
            raise BrandError(f"proposal '{proposal_id}' is already {p.status}")
        return p

    def _interrupted(self, brand: str) -> Decision | None:
        """The approved decision whose approval stopped part-way: its proposal file is still open (ADR-008 rule 9).
        Until it is finished, no other proposal of the brand is approved."""
        folder = self._dir(brand) / "proposals"
        for d in reversed(self.decisions(brand)):
            if d.outcome != "approved":
                continue
            path = folder / f"{d.proposal}.yaml"
            if path.is_file() and _proposal_record(_read(path), str(path)).status == "open":
                return d
        return None

    def _not_interrupted(self, brand: str, proposal_id: str) -> Decision | None:
        """The brand's interrupted approval when it is this proposal's; refused when it is another's."""
        stuck = self._interrupted(brand)
        if stuck is not None and stuck.proposal != proposal_id:
            raise BrandError(f"the approval of {stuck.proposal} was interrupted after its decision was recorded; run "
                             f"brandos approve {brand} {stuck.proposal} again to finish it before approving anything else")
        return stuck

    def _pattern_break(self, brand: str, before: Core, after: Core) -> str | None:
        """Why the brand's merged patterns would stop loading if its resolved view went from `before` to `after`
        (such as a pattern naming a removed colour), or None. A sub-brand's own and inherited patterns are checked
        against its own view; patterns that were already broken are not this change's doing."""
        files = self._pattern_files(brand)
        if not files:
            return None

        def problem(view: Core) -> str | None:
            try:
                self._merged_patterns(brand, [(h, view if h == brand else v, found) for h, v, found in files])
            except BrandError as e:
                return str(e)
            return None

        return None if problem(before) else problem(after)

    def _plan(self, brand: str, proposal_id: str) -> tuple[Proposal | ChangeSet, Core | SubBrand, Core, str, list[Finding]]:
        """A proposal applied to the brand as it is now: the own record to write, its resolved view, the status of
        the changed item ('locked' for a change set that takes a major version) and the checks of the resolved view.
        A proposal whose approval was interrupted plans the finish of that approval (ADR-008 rule 9).

        Staleness reads only this brand's own decisions, as on main (Phase 0.5, CEO ruling F6); a parent's change
        is caught by the old-value check instead. The proposal's own decision never makes it stale."""
        p = self._open(brand, proposal_id)
        if done := self._not_interrupted(brand, p.id):
            return self._resume_plan(brand, p, done)[:5]
        if isinstance(p, ChangeSet):
            return self._plan_set(brand, p)
        own, core = self._resolved(brand)[0]
        changed_own, changed, current, status = self._with_value(own, core, p.path, p.new_value, p.reason)
        later = [d for d in self.decisions(brand) if d.proposal != p.id and d.outcome != "rejected" and d.date >= p.created
                 and _decision_paths(d) & {p.path, "*"}]
        if current != p.old_value or later:
            raise BrandError(f"{p.path} has changed since {p.id} was made; reject it and propose it again")
        self._stale_patterns(brand, p.id, core, changed)
        changed_own.version = changed.version = self._next_version(core, status)
        return p, changed_own, changed, status, check_core(changed, self.config)

    def _stale_patterns(self, brand: str, proposal_id: str, before: Core, after: Core) -> None:
        if why := self._pattern_break(brand, before, after):
            raise BrandError(f"{proposal_id} is stale: approving it would break patterns.yaml ({why}); reject it, change "
                             "the pattern, and propose it again")

    def _plan_set(self, brand: str, p: ChangeSet) -> tuple[ChangeSet, Core | SubBrand, Core, str, list[Finding]]:
        """ADR-008 rule 8: a set is stale when a non-rejected decision at or after its creation touched any of its
        paths, or when any change's old value differs from the brand now. Judged by decisions as well as values, so
        a value changed away and back still makes the set stale. Only this brand's own decisions are read, as on
        main (CEO ruling F6): a parent's change shows up as old-value drift."""
        own, core = self._resolved(brand)[0]
        paths = {c.path for c in p.changes}
        touched = set().union(*(_decision_paths(d) for d in self.decisions(brand)
                                if d.proposal != p.id and d.outcome != "rejected" and d.date >= p.created))
        if hit := (paths if "*" in touched else paths & touched):
            raise BrandError(f"{', '.join(sorted(hit))} changed since {p.id} was made; reject it and propose it again")
        try:
            changed_own, changed, now, major = self._apply_changes(own, core, p.changes, p.reason)
        except BrandError as e:
            raise BrandError(f"the brand has changed since {p.id} was made ({e}); reject it and propose it again") from None
        if drift := [c.path for c, n in zip(p.changes, now, strict=True) if getattr(c, "old", None) != getattr(n, "old", None)]:
            raise BrandError(f"{', '.join(drift)} changed since {p.id} was made; reject it and propose it again")
        self._stale_patterns(brand, p.id, core, changed)
        status = "locked" if major else "flexible"
        changed_own.version = changed.version = self._next_version(core, status)
        return p, changed_own, changed, status, check_core(changed, self.config)

    def _resume_plan(self, brand: str, p: Proposal | ChangeSet, done: Decision
                     ) -> tuple[Proposal | ChangeSet, Core | SubBrand, Core, str, list[Finding], str | None]:
        """ADR-008 rule 9, for a single path and a change set alike: the finish of an approval whose decision was
        recorded. Decided by hash, not by version: when core.yaml already hashes to the decision's core_sha256 only
        the proposal's status is left (text None). Otherwise the proposal is applied again to own() at the
        decision's version, and the text is returned only when it hashes to core_sha256, so a proposal is never
        applied twice or differently. A decision without a hash (written before hashes existed) is judged by
        version, as before."""
        folder = self._dir(brand)
        own, core = self._resolved(brand)[0]
        status = "locked" if done.version.endswith(".0") else "flexible"  # a minor step never ends in .0
        note = Finding(severity="warning", rule="interrupted-approval",
                       message=f"finishing an approval that was interrupted: the decision for {p.id} is already "
                               f"recorded; approving it writes core.yaml version {done.version}")
        written = (own.version == done.version if done.core_sha256 is None
                   else _sha((folder / "core.yaml").read_text(encoding="utf-8")) == done.core_sha256)
        if written:
            return p, own, core, status, [note, *check_core(core, self.config)], None
        refuse = (f"cannot finish approving {p.id}: core.yaml was changed outside an approval after its decision was "
                  "recorded, so applying it again would not give the approved brand. Restore core.yaml from history "
                  "or roll back, then propose again")
        try:
            if isinstance(p, ChangeSet):
                changed_own, _, _, _ = self._apply_changes(own, core, done.changes or [], done.reason)
            else:
                changed_own, _, _, status = self._with_value(own, core, p.path, p.new_value, p.reason)
        except BrandError as e:
            raise BrandError(f"{refuse} ({e})") from None
        changed_own.version = done.version
        text = _core_text(changed_own)
        if done.core_sha256 is not None and _sha(text) != done.core_sha256:
            raise BrandError(refuse)
        view = self._resolve(changed_own)
        return p, changed_own, view, status, [note, *check_core(view, self.config)], text

    def preview(self, brand: str, proposal_id: str) -> tuple[Proposal | ChangeSet, Core, str, list[Finding]]:
        """Re-check a proposal against the Core as it is now. The Core shown is the resolved view. For a proposal
        whose approval was interrupted, the first finding says the approval is being finished."""
        p, _, changed, status, findings = self._plan(brand, proposal_id)
        return p, changed, status, findings

    @staticmethod
    def _next_version(core: Core, status: str) -> str:
        major, minor = map(int, core.version.split("."))
        return f"{major + 1}.0" if status == "locked" else f"{major}.{minor + 1}"

    def _snapshot(self, folder: Path, record: Core | SubBrand) -> None:
        """Keep a copy of a version in history/, never overwriting an older copy. Always the brand's own record."""
        _keep_copy(folder / "history", f"core-{record.version}", _core_text(record))

    def _append_decision(self, folder: Path, brand: str, decision: Decision) -> None:
        _write(folder / "decisions.yaml", [d.model_dump(exclude_none=True) for d in [*self.decisions(brand), decision]])

    def _mark(self, folder: Path, p: Proposal | ChangeSet, status: str) -> None:
        """Write a proposal's new status: a Proposal with every field as always, a ChangeSet without nulls."""
        path = folder / "proposals" / f"{p.id}.yaml"
        if isinstance(p, ChangeSet):
            _write(path, None, _proposal_text(p.model_copy(update={"status": status})))
        else:
            _write(path, {**p.model_dump(), "status": status})

    def approve(self, brand: str, proposal_id: str, decided_by: str) -> Core:
        """Apply a proposal. Safe to run again if an earlier attempt stopped part-way."""
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                return self._approve(folder, brand, proposal_id, decided_by)

    def _approve(self, folder: Path, brand: str, proposal_id: str, decided_by: str) -> Core:
        p = self._get(brand, proposal_id)
        if p.status != "open":  # checked first: an approved proposal is never applied again
            raise BrandError(f"proposal '{p.id}' is already {p.status}")
        if done := self._not_interrupted(brand, p.id):  # finish an approval that was interrupted
            _, _, view, _, _, text = self._resume_plan(brand, p, done)
            if text is not None:
                _write(folder / "core.yaml", None, text)
            self._mark(folder, p, "approved")
            return view
        old = self.own(brand)
        p, changed_own, changed, _, findings = self._plan(brand, proposal_id)
        if errors := [f.message for f in findings if f.severity == "error"]:
            raise BrandError("must-pass checks fail: " + "; ".join(errors))
        text = _core_text(changed_own)
        if isinstance(p, ChangeSet):
            decision = Decision(proposal=p.id, path=CHANGE_SET_PATH, old_value=p.base_version, new_value=p.new_value,
                                reason=p.reason, evidence=p.evidence, proposed_by=p.proposed_by, decided_by=decided_by,
                                date=_now(), version=changed.version, core_sha256=_sha(text), changes=p.changes)
        else:
            decision = Decision(proposal=p.id, path=p.path, old_value=p.old_value, new_value=p.new_value, reason=p.reason,
                                evidence=p.evidence, proposed_by=p.proposed_by, decided_by=decided_by, date=_now(),
                                version=changed.version, core_sha256=_sha(text))
        self._snapshot(folder, old)
        self._append_decision(folder, brand, decision)  # the decision is the journal entry
        _write(folder / "core.yaml", None, text)
        self._mark(folder, p, "approved")
        return changed

    def reject(self, brand: str, proposal_id: str, decided_by: str = "unknown", reason: str = "rejected") -> None:
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                p, own = self._open(brand, proposal_id), self.own(brand)  # the version only: no parent is read
                if any(d.proposal == p.id and d.outcome == "approved" for d in self.decisions(brand)):
                    raise BrandError(f"{p.id} is already approved, but its approval was interrupted; run brandos approve "
                                     f"{brand} {p.id} again to finish it, or roll back afterwards")
                if isinstance(p, ChangeSet):  # one decision for the whole set (ADR-008 rule 10)
                    decision = Decision(proposal=p.id, outcome="rejected", path=CHANGE_SET_PATH, old_value=p.base_version,
                                        new_value=p.new_value, reason=reason, evidence=p.evidence,
                                        proposed_by=p.proposed_by, decided_by=decided_by, date=_now(),
                                        version=own.version, changes=p.changes)
                else:
                    decision = Decision(proposal=p.id, outcome="rejected", path=p.path, old_value=p.old_value,
                                        new_value=p.new_value, reason=reason, evidence=p.evidence,
                                        proposed_by=p.proposed_by, decided_by=decided_by, date=_now(), version=own.version)
                self._append_decision(folder, brand, decision)
                self._mark(folder, p, "rejected")

    def history(self, brand: str) -> list[str]:
        """Versions that can be restored."""
        files = (self._dir(brand) / "history").glob("core-*.yaml")
        return sorted({re.sub(r"-\d+$", "", f.stem.removeprefix("core-")) for f in files},
                      key=lambda v: tuple(map(int, v.split("."))))

    def _rollback_plan(self, brand: str, version: str) -> tuple[Core | SubBrand, Core | SubBrand, Core, Core, list[Finding]]:
        """The current and restored own records, their resolved views, and the restored view's checks. A sub-brand's
        history copy is its own record (a SubBrand); restored, it resolves against its parents as they are now."""
        folder = self._dir(brand)
        current, current_view = self._resolved(brand)[0]
        if version not in self.history(brand):
            raise BrandError(f"no saved version '{version}'; available: {', '.join(self.history(brand)) or 'none'}")
        target = _record(_read(folder / "history" / f"core-{version}.yaml"), f"history version {version}")
        if isinstance(target, SubBrand):  # its parent may differ from today's: depth and cycles first, before anything else
            parent_chain(brand, lambda b: target.extends if b == brand else self.own(b).extends)
        seen = [current.version, *(d.version for d in self.decisions(brand)), *self.history(brand)]
        target.version = f"{max(int(v.split('.')[0]) for v in seen) + 1}.0"  # always move forward
        target_view = self._resolve(target)
        return current, target, current_view, target_view, check_core(target_view, self.config)

    def rollback_preview(self, brand: str, version: str) -> tuple[Core, Core, list[Finding]]:
        """The current core, the restored core with its new version number, and its checks (resolved views)."""
        _, _, current, target, findings = self._rollback_plan(brand, version)
        return current, target, findings

    def rollback(self, brand: str, version: str, decided_by: str, reason: str) -> Core:
        """Restore a saved version as a new, higher version. Open proposals made before it become stale."""
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                current, target, _, target_view, _ = self._rollback_plan(brand, version)
                text = _core_text(target)
                self._snapshot(folder, current)
                self._append_decision(folder, brand, Decision(
                    proposal="rollback", outcome="rolled_back", path="*", old_value=current.version, new_value=version,
                    reason=reason, decided_by=decided_by, date=_now(), version=target.version, core_sha256=_sha(text)))
                _write(folder / "core.yaml", None, text)
                return target_view

    # --- Phase 0.5 program data (ADR-010): read like art(), so builder modules never touch a file (ADR-011).

    def builder_dialogue(self, step: str) -> BuilderDialogue:
        """builder/<step>.yaml, validated, for a step in DIALOGUE_STEPS (FR-BB-01). The art step uses art()."""
        if step not in DIALOGUE_STEPS:
            raise BrandError(f"step '{step}' has no builder dialogue; dialogues: {', '.join(DIALOGUE_STEPS)}")
        return _validated(BuilderDialogue, _read(self.root / "builder" / f"{step}.yaml"), f"builder/{step}.yaml")

    def fonts(self) -> FontCatalog:
        """builder/fonts.yaml, validated (FR-BB-06)."""
        return _validated(FontCatalog, _read(self.root / "builder" / "fonts.yaml"), "builder/fonts.yaml")

    # --- Phase 0.5 brand assets (ADR-009). Signatures are pinned by tests/test_bb_waist.py. The person-only writers
    # below are named only here and in cli.py.

    def _read_rival(self, folder: Path) -> Rival:
        """rivals/<id>/rival.yaml, validated; its id must be its folder's name."""
        path = _inside(folder.parent.parent, "rivals", folder.name, "rival.yaml")
        if not path.is_file():
            raise BrandError(f"{folder} has no rival.yaml")
        rival = _validated(Rival, _read(path), str(path))
        if rival.id != folder.name:
            raise BrandError(f"{path} has id '{rival.id}' but is in folder '{folder.name}'")
        return rival

    def rivals(self, brand: str) -> list[Rival]:
        """The brand's rival records, sorted by id: its own rivals/ folder when it has one, else the nearest parent's
        (whole folder, FR-BB-12, ADR-009). Each record's folder name equals its id."""
        for own, _ in self._resolved(brand):
            folder = _inside(self.brands_dir / own.id, "rivals")
            if folder.is_dir():
                found = [self._read_rival(_inside(folder.parent, "rivals", f.name)) for f in folder.iterdir()
                         if not f.name.startswith(".") and (f.is_dir() or f.is_symlink())]
                return sorted(found, key=lambda r: r.id)
        return []

    def add_rival(self, brand: str, rival: Rival) -> Path:
        """Person only (FR-BB-13): create rivals/<rival.id>/rival.yaml in the brand's own folder; refuse an existing
        id. Returns the file written. File examples are added with add_rival_example, which copies the file in.
        A sub-brand's first rival starts its own rivals/ folder, which then replaces its parent's (FR-BB-12)."""
        rival = _validated(Rival, _plain(rival), "rival")
        if any(e.file for e in rival.examples):
            raise BrandError("add a file example with add_rival_example, which copies the file in")
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                home = _inside(folder, "rivals", rival.id)
                if home.exists():
                    raise BrandError(f"rival '{rival.id}' already exists at {home}")
                with _undo_on_failure(home / "rival.yaml", home, folder / "rivals"):
                    if not _write_new(home / "rival.yaml", _dump(rival.model_dump(exclude_none=True))):
                        raise BrandError(f"rival '{rival.id}' already exists at {home}")
                return home / "rival.yaml"

    def add_rival_example(self, brand: str, rival: str, example: RivalExample, source: Path | None = None) -> Rival:
        """Person only (FR-BB-13): add an example to the brand's own rival. A file example copies `source` into the
        rival folder as example.file (never overwriting, at most MAX_ASSET_BYTES); a link example takes no source.
        Returns the updated record."""
        if not isinstance(rival, str) or not SLUG.fullmatch(rival):
            raise BrandError(f"'{rival}' is not a rival id (lower case letters, digits, - and _)")
        example = _validated(RivalExample, _plain(example), "rival example")
        if example.file and source is None:
            raise BrandError(f"a file example needs the file to copy in as {example.file}")
        if example.link and source is not None:
            raise BrandError("a link example takes no file")
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                home = _inside(folder, "rivals", rival)
                if not home.is_dir():
                    inherited = any(r.id == rival for r in self.rivals(brand))
                    raise BrandError(f"brand '{brand}' has no rival '{rival}' of its own"
                                     + ("; it is a parent brand's: add it to this brand first" if inherited else ""))
                record = self._read_rival(home)
                if example in record.examples:
                    raise BrandError(f"rival '{rival}' already has this example")
                updated = _validated(Rival, {**record.model_dump(), "examples": [*record.examples, example]}, f"rival {rival}")
                dest = _inside(folder, "rivals", rival, example.file) if example.file else None
                with _undo_on_failure(*([dest] if dest else [])):
                    if dest:
                        _copy_in(Path(source), dest)
                    _write(home / "rival.yaml", None, _dump(updated.model_dump(exclude_none=True)))
                return updated

    def logo(self, brand: str) -> tuple[Path, Logo] | None:
        """The logo folder and its logo.yaml: the brand's own logo/ when it has one, else the nearest parent's
        (// OQ-BB-08 assumption); None when no brand in the chain has one (FR-BB-07, ADR-009)."""
        for own, _ in self._resolved(brand):
            if found := self._own_logo(self.brands_dir / own.id):
                return self.brands_dir / own.id / "logo", found
        return None

    def logo_files(self, brand: str) -> dict[str, bytes]:
        """Each file the brand's logo.yaml lists that exists in its logo folder, name to bytes, at most
        MAX_ASSET_BYTES each; empty when there is no logo. Builder functions take these bytes and never read files
        (FR-BB-07, FR-BB-10, ADR-011). A listed file that is missing is left out, so check_logo reports it; a file
        that cannot be read safely (a link, a folder, too large) is an error, never skipped."""
        found = self.logo(brand)
        if not found:
            return {}
        folder, record = found
        files: dict[str, bytes] = {}
        for version in record.versions:
            path = _inside(folder.parent, "logo", version.file)
            if path.exists() and not path.is_file():
                raise BrandError(f"{path} is not a plain file; a logo file must be a file in the logo folder")
            if not path.exists():
                continue
            if path.stat().st_size > MAX_ASSET_BYTES:
                raise BrandError(f"{path} is larger than {_megabytes(MAX_ASSET_BYTES)}")
            files[version.file] = path.read_bytes()
        return files

    def add_logo_version(self, brand: str, version: LogoVersion, source: Path) -> Logo:
        """Person only (FR-BB-07): copy `source` into the brand's own logo/ as version.file (never overwriting, at
        most MAX_ASSET_BYTES) and add the version to logo.yaml, creating it when missing. Its colors and background
        must be keys of the resolved core's colors. A sub-brand's first version starts its own logo/, which then
        replaces its parent's (// OQ-BB-08 assumption)."""
        version = _validated(LogoVersion, _plain(version), "logo version")
        if source is None:
            raise BrandError(f"a logo version needs the file to copy in as {version.file}")
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                colors = self.core(brand).colors
                named = [*version.colors, *([version.background] if version.background else [])]
                if unknown := [k for k in named if k not in colors]:
                    raise BrandError(f"logo colours must be the brand's color keys; not in the brand: {', '.join(unknown)}")
                current = self._own_logo(folder) or Logo(schema_version=1)
                if any(v.id == version.id for v in current.versions):
                    raise BrandError(f"logo version '{version.id}' already exists")
                updated = _validated(Logo, {**current.model_dump(), "versions": [*current.versions, version]}, "logo")
                home, dest = _inside(folder, "logo"), _inside(folder, "logo", version.file)
                with _undo_on_failure(dest, home):
                    _copy_in(Path(source), dest)
                    _write(home / "logo.yaml", None, _dump(updated.model_dump(exclude_none=True)))
                return updated

    def _own_logo(self, folder: Path) -> Logo | None:
        """The logo/logo.yaml in a brand folder, or None when it has no logo folder. A folder without the file is an
        error, and so is a link in either place."""
        home = _inside(folder, "logo")
        if not home.is_dir():
            return None
        path = _inside(folder, "logo", "logo.yaml")
        if not path.is_file():
            raise BrandError(f"{home} has no logo.yaml")
        return _validated(Logo, _read(path), str(path))

    def set_logo_size(self, brand: str, min_size_px: int, clear_space: float) -> Logo:
        """Person only (FR-BB-07): set the minimum size and clear space in the brand's own logo.yaml."""
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                current = self._own_logo(folder)
                if current is None:
                    raise BrandError(f"brand '{brand}' has no logo of its own; add a logo version first")
                updated = _validated(Logo, {**current.model_dump(), "min_size_px": min_size_px, "clear_space": clear_space},
                                     "logo size")
                _write(folder / "logo" / "logo.yaml", None, _dump(updated.model_dump(exclude_none=True)))
                return updated

    def start_patterns(self, brand: str, patterns: Patterns) -> Path:
        """Person only (FR-BB-08): write the brand's own patterns.yaml from a starter draft, only when it has none
        or holds no patterns (brandos init writes an empty one). Validated against the resolved core first."""
        patterns = _validated(Patterns, _plain(patterns), "starter patterns")
        if not patterns.patterns:
            raise BrandError("the starter draft holds no patterns")
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                path = _inside(folder, "patterns.yaml")
                if path.exists() and _validated(Patterns, _read(path), str(path)).patterns:
                    raise BrandError(f"{path} already holds patterns; a person edits them there")
                parents = [f for f in self._pattern_files(brand) if f[0] != brand]
                self._merged_patterns(brand, [(brand, self.core(brand), patterns), *parents])
                text = ("# Patterns started from the builder's starter draft by a person. Edit them here.\n"
                        + _dump(patterns.model_dump(exclude_none=True)))
                if path.exists():
                    _write(path, None, text)
                elif not _write_new(path, text):
                    raise BrandError(f"{path} already exists")
                return path

    # --- Phase 2: projects, submissions, memory and exceptions (FR-P2-01 to FR-P2-21, ADR-012 to ADR-023).
    # Signatures are pinned by tests/test_p2_waist.py. Every writer below works under the brand lock of the brand that
    # holds the project (a sub-brand's own folder), writes only with _write, _write_new, the append-only _append_entry
    # (ADR-013) and one rename of a staged folder, and copies submitted files through _stage_files outside the lock
    # (ADR-016). Person-only writers - new_project, change_project, decide_submission, add_exception, end_exception -
    # are named only here and in cli.py; no MCP tool reaches them (FR-P2-14). submit and revise are what submit_work
    # reaches. Who may act is read from brandos.projects (workflow, policy, contracts); no role is named here.

    def today(self) -> date:
        """Today's date in UTC: the one clock exceptions and their expiry read (FR-P2-17, FR-P2-18). Tests patch it."""
        return datetime.now(UTC).date()

    def _project_dir(self, brand: str, project: str) -> tuple[Path, Path]:
        """The brand's folder and projects/<project>/ in it. BrandError for a bad id, a link or a missing project."""
        folder = self._dir(brand)
        if not isinstance(project, str) or not SLUG.fullmatch(project):
            raise BrandError(f"'{project}' is not a valid project id (lower case letters, digits, - and _)")
        home = _record_path(folder, PROJECTS, project)
        if not home.is_dir():
            raise BrandError(f"no project '{project}' in brand '{brand}' ({home}); projects: "
                             f"{', '.join(self.projects(brand)) or 'none'}")
        return folder, home

    def project(self, brand: str, project: str) -> Project:
        """projects/<project>/project.yaml, validated; its id must be its folder's name (FR-P2-01). Refused when the
        project's folder or a file in it is a link (ADR-012). This is the file as written: the kernel itself trusts
        the last history entry (_current_project, ADR-014), and validate compares the two (checks.check_project)."""
        _, home = self._project_dir(brand, project)
        path = _record_path(home, "project.yaml")
        if not path.is_file():
            raise BrandError(f"{path} is missing")
        record = _validated(Project, _read(path), str(path))
        if record.id != project:
            raise BrandError(f"{path} has id '{record.id}' but is in folder '{project}'")
        return record

    def project_history(self, brand: str, project: str) -> list[ProjectChange]:
        """projects/<project>/history.yaml entries, oldest first (FR-P2-05, ADR-014)."""
        _, home = self._project_dir(brand, project)
        path = _record_path(home, "history.yaml")
        if not path.is_file():
            raise BrandError(f"{path} is missing; every project keeps its history there")
        entries = _log_entries(path, ProjectHistory)
        if entries[0].project.id != project:
            raise BrandError(f"{path} is the history of '{entries[0].project.id}' but is in folder '{project}'")
        return entries

    def _current_project(self, brand: str, project: str) -> Project:
        """The project as the kernel trusts it: the record in the last history.yaml entry (ADR-014). project.yaml is a
        copy written after that entry; when the two differ (a hand edit, or a write cut short) the history wins here
        and validate reports the difference."""
        return self.project_history(brand, project)[-1].project

    def project_patterns(self, brand: str, project: str) -> Patterns | None:
        """projects/<project>/patterns.yaml as a person wrote it, or None (FR-P2-03). Not merged: see
        brandos.projects.patterns.merge_patterns."""
        _, home = self._project_dir(brand, project)
        path = _record_path(home, "patterns.yaml")
        if not path.exists():
            return None
        return _validated(Patterns, _read(path), str(path))

    def _sourced_patterns(self, brand: str, project: str) -> list[SourcedPattern]:
        """The patterns a project sees (FR-P2-03): the brand chain's, child first, each with the brand holding it,
        then the project's own; patterns.merge_patterns refuses a project pattern that clashes with a brand one."""
        files = self._pattern_files(brand)
        self._merged_patterns(brand, files)  # the chain's own checks: duplicate ids, unknown colours, fonts, rules
        chain = [SourcedPattern(pattern=p, source="brand", holder=holder) for holder, _, found in files for p in found.patterns]
        return merge_patterns(chain, self.project_patterns(brand, project), project, self.core(brand),
                              {r.id for r in self._load_rules()[0]})

    def _pattern_source(self, brand: str, project: str, pattern: str) -> str:
        """Where the project's pattern comes from, "brand" or "project" (ADR-019)."""
        found = next((s for s in self._sourced_patterns(brand, project) if s.pattern.id == pattern), None)
        if found is None:
            raise BrandError(f"pattern '{pattern}' is no longer one {brand}/{project} sees; restore it to record this")
        return found.source

    def exception_log(self, brand: str, project: str) -> list[RuleException | ExceptionEnd]:
        """projects/<project>/exceptions.yaml entries, oldest first; empty when there is none (FR-P2-17). A
        duplicate id (a clone merge) never stops the read: every entry is returned and the first for an id counts
        (ADR-015); validate reports the rest."""
        _, home = self._project_dir(brand, project)
        return _log_entries(_record_path(home, "exceptions.yaml"), ExceptionLog)

    def _submissions_dir(self, brand: str, project: str) -> Path:
        _, home = self._project_dir(brand, project)
        return _record_path(home, "submissions")

    def _submission_dir(self, brand: str, project: str, submission: str) -> Path:
        if not isinstance(submission, str) or not SUBMISSION_ID.fullmatch(submission):
            raise BrandError(f"'{submission}' is not a submission id (s1, s2, ...)")
        path = _record_path(self._submissions_dir(brand, project), submission)
        if not path.is_dir():
            raise BrandError(f"no submission {brand}/{project}/{submission} ({path})")
        return path

    def submissions(self, brand: str, project: str) -> list[Submission]:
        """Every submission of the project, by number (s1, s2, ... s10), read from submission.yaml (FR-P2-10)."""
        folder = self._submissions_dir(brand, project)
        if not folder.is_dir():
            return []
        ids = sorted((p.name for p in folder.iterdir() if SUBMISSION_ID.fullmatch(p.name)), key=lambda s: int(s[1:]))
        return [self.submission(brand, project, s) for s in ids]

    def submission(self, brand: str, project: str, submission: str) -> Submission:
        """One submission's record; its id must be its folder's name, and its brand and project the folders above."""
        path = _record_path(self._submission_dir(brand, project, submission), "submission.yaml")
        if not path.is_file():
            raise BrandError(f"{path} is missing")
        record = _validated(Submission, _read(path), str(path))
        if (record.brand, record.project, record.id) != (brand, project, submission):
            raise BrandError(f"{path} names {record.brand}/{record.project}/{record.id} but is in "
                             f"{brand}/{project}/{submission}")
        return record

    def _revision(self, folder: Path, submission: str, revision: str) -> Revision:
        """s<n>/r<k>/revision.yaml, validated; its id and submission must be the folders it is in."""
        if not isinstance(revision, str) or not REVISION_ID.fullmatch(revision):
            raise BrandError(f"'{revision}' is not a revision id (r1, r2, ...)")
        path = _record_path(folder, revision, "revision.yaml")
        if not path.is_file():
            raise BrandError(f"{path} is missing")
        record = _validated(Revision, _read(path), str(path))
        if (record.submission, record.id) != (submission, revision):
            raise BrandError(f"{path} names {record.submission}/{record.id} but is in {submission}/{revision}")
        return record

    def revisions(self, brand: str, project: str, submission: str) -> list[Revision]:
        """The submission's revisions, r1 first (FR-P2-08)."""
        folder = self._submission_dir(brand, project, submission)
        ids = sorted((p.name for p in folder.iterdir() if REVISION_ID.fullmatch(p.name)), key=lambda r: int(r[1:]))
        return [self._revision(folder, submission, r) for r in ids]

    def submission_decisions(self, brand: str, project: str, submission: str) -> list[SubmissionDecision]:
        """s<n>/decisions.yaml entries, oldest first; empty while none was made (FR-P2-11)."""
        path = _record_path(self._submission_dir(brand, project, submission), "decisions.yaml")
        entries = _log_entries(path, SubmissionDecisions)
        if entries and entries[0].submission != submission:
            raise BrandError(f"{path} holds entries about {entries[0].submission} but is in folder {submission}")
        return entries

    def revision_files(self, brand: str, project: str, submission: str, revision: str) -> dict[str, Path]:
        """Each file the revision lists, name to its path in r<k>/, for a person or an agent to open. Read-only."""
        folder = self._submission_dir(brand, project, submission)
        record = self._revision(folder, submission, revision)
        return {f.name: _record_path(folder, revision, f.name) for f in record.files}

    def file_hashes(self, brand: str, project: str, submission: str, revision: str) -> dict[str, str | None]:
        """Each file the revision lists, name to the sha256 of the bytes on disk now (None when missing), read in
        chunks; for validate (FR-P2-20)."""
        return {name: _file_sha(path) for name, path in self.revision_files(brand, project, submission, revision).items()}

    def memory(self, brand: str) -> list[MemoryEntry]:
        """<brand>/memory/index.yaml entries, oldest first; empty when there is none (FR-P2-15). The brand's own
        memory only: a sub-brand does not read its parent's (ADR-019). Every entry is returned: a second entry for one
        (project, submission) (a clone merge) never stops the read or a review; references.pick_references withholds
        that submission and validate reports it (ADR-015)."""
        return _log_entries(_record_path(self._dir(brand), "memory", "index.yaml"), MemoryIndex)

    def basis(self, brand: str, project: str) -> Basis:
        """What a review or decision made now is made against (FR-P2-07, ADR-018): the lineage, each patterns.yaml in
        the chain with its version and sha256, the project's version, its patterns.yaml's, the brandos version and
        the sha256 of the switched-on rule set and settings."""
        with self.pinned():
            _, home = self._project_dir(brand, project)
            current = self._current_project(brand, project)
            chain = [_patterns_ref(own.id, path) for own, _ in self._resolved(brand)
                     if (path := self.brands_dir / own.id / "patterns.yaml").exists()]
            own_patterns = _record_path(home, "patterns.yaml")
            rules = json.dumps({"rules": [r.model_dump(mode="json") for r in sorted(self.rules(), key=lambda r: r.id)],
                                "settings": self.config.model_dump(mode="json")}, sort_keys=True)
            return Basis(brand=brand, lineage=self.lineage(brand), patterns=chain, project=project,
                         project_version=current.version,
                         project_patterns=_patterns_ref(project, own_patterns) if own_patterns.exists() else None,
                         brandos_version=getattr(brandos, "__version__", DEV_VERSION), rules_sha256=_sha(rules))

    @contextmanager
    def _staging(self, folder: Path) -> Iterator[Path]:
        """A fresh, empty folder under <company root>/.brandos-tmp/, on the brand folder's disk so a rename publishes
        it in one step; removed afterwards, whatever happened (ADR-016). Never inside a record tree."""
        root = self.company_root
        if root is None:
            raise BrandError("projects need a company repo with company.yaml (brandos init); there is none here")
        tmp = Path(root) / STAGING
        if tmp.is_symlink():
            raise BrandError(f"{tmp} is a link; remove it so Brand OS can stage files there")
        if tmp.exists() and not tmp.is_dir():
            raise BrandError(f"{tmp} is a file, but Brand OS stages submitted files in a folder of that name; move or "
                             "delete the file and submit again")
        tmp.mkdir(exist_ok=True)
        if os.stat(tmp).st_dev != os.stat(folder).st_dev:
            raise BrandError(f"{tmp} is on another disk than {folder}; files are staged on the brand's own disk")
        staging = Path(tempfile.mkdtemp(dir=tmp, prefix="stage-"))
        try:
            yield staging
        finally:
            shutil.rmtree(staging, ignore_errors=True)  # already gone after a publish

    def _check_review(self, brand: str, project: str, pattern: str, review: StoredReview) -> None:
        """The review given with new work must be of this pattern, a pattern the project sees, and made against the
        brand, patterns, project and rules as they are now (FR-P2-07, ADR-018). Otherwise nothing is written."""
        if review.pattern != pattern:
            raise BrandError(f"the review is of pattern '{review.pattern}', not '{pattern}'; review the work against "
                             f"'{pattern}' and submit again")
        seen = [s.pattern.id for s in self._sourced_patterns(brand, project)]
        if pattern not in seen:
            raise BrandError(f"no pattern '{pattern}' in {brand}/{project}; patterns: {', '.join(seen) or 'none'}")
        reviewed, now = review.basis.model_dump(), self.basis(brand, project).model_dump()
        if changed := [k for k in now if reviewed.get(k) != now[k]]:
            raise BrandError(f"the review was made against an older {brand}/{project} ({', '.join(changed)} changed "
                             "since); review the work again and submit again")

    def _may_submit(self, brand: str, project: str, pattern: str, person: str, review: StoredReview) -> None:
        workflow.may_submit(self.company(), person, self._current_project(brand, project))
        self._check_review(brand, project, pattern, review)

    def submit(self, brand: str, project: str, files: list[Path], pattern: str, submitted_by: str,
               review: StoredReview, values: SubmittedValues | None = None, note: str | None = None
               ) -> tuple[Submission, Revision]:
        """Create submission s<n> with revision r1 (FR-P2-06, FR-P2-07). The files are copied and hashed into a
        staging folder under <company root>/.brandos-tmp/ before the lock (ADR-016: no link at any level, st_nlink 1,
        a regular file opened O_NOFOLLOW whose fstat dev/ino equal the lstat); under the lock the store checks
        workflow.may_submit, that `pattern` is one the project sees, that review.pattern is `pattern` and
        review.basis equals basis() now (else nothing is written: the brand changed while the review ran), takes the
        next id and publishes the folder by one rename. Reached by submit_work (FR-P2-14)."""
        review = _validated(StoredReview, _plain(review), "review")
        values = None if values is None else _validated(SubmittedValues, _plain(values), "values")
        with self.pinned():
            folder, _ = self._project_dir(brand, project)
            self._may_submit(brand, project, pattern, submitted_by, review)  # before copying: a refusal copies nothing
            with self._staging(folder) as staging:
                kept = _stage_files(files, staging / "r1")
                with _locked(folder):
                    self._may_submit(brand, project, pattern, submitted_by, review)  # again: things may have changed
                    home = self._submissions_dir(brand, project)
                    sid = workflow.next_id([p.name for p in home.iterdir()] if home.is_dir() else [], "s")
                    made = _now()
                    record = _validated(Submission, {"schema_version": SCHEMA_VERSION, "id": sid, "brand": brand,
                                                     "project": project, "pattern": pattern, "submitted_by": submitted_by,
                                                     "created": made, "note": note}, "submission")
                    first = _revision_record("r1", sid, submitted_by, made, kept, values, note, review)
                    _write_once(staging / "r1" / "revision.yaml", first)
                    _write_once(staging / "submission.yaml", record)
                    home.mkdir(exist_ok=True)
                    _rename_into(staging, home / sid)
        return record, first

    def _may_revise(self, brand: str, project: str, submission: str, person: str, review: StoredReview) -> list[Revision]:
        """The submission's revisions, after checking a revision may be added now (FR-P2-08, FR-P2-09, ADR-017)."""
        record = self.submission(brand, project, submission)
        earlier = self.revisions(brand, project, submission)
        workflow.after(workflow.state_of([r.id for r in earlier], self.submission_decisions(brand, project, submission)),
                       "revise")
        workflow.may_act(self.company(), person, "revise", record, self._current_project(brand, project), earlier)
        self._check_review(brand, project, record.pattern, review)
        return earlier

    def revise(self, brand: str, project: str, submission: str, files: list[Path], submitted_by: str,
               review: StoredReview, values: SubmittedValues | None = None, note: str | None = None) -> Revision:
        """Add revision r<k+1> to an open or changes-requested submission (FR-P2-08, FR-P2-09), as submit does: the
        transition (workflow.after "revise") and the person (workflow.may_act) are checked under the lock. Earlier
        revisions are never touched. Reached by submit_work with `revise`. Neither submit nor revise, nor any
        store-private method they call, names a person-only method or appends a decision (tests/test_p2_waist.py)."""
        review = _validated(StoredReview, _plain(review), "review")
        values = None if values is None else _validated(SubmittedValues, _plain(values), "values")
        with self.pinned():
            folder, _ = self._project_dir(brand, project)
            self._may_revise(brand, project, submission, submitted_by, review)  # before copying
            with self._staging(folder) as staging:
                kept = _stage_files(files, staging)
                with _locked(folder):
                    earlier = self._may_revise(brand, project, submission, submitted_by, review)
                    home = self._submission_dir(brand, project, submission)
                    rid = workflow.next_id([r.id for r in earlier] + [p.name for p in home.iterdir()], "r")
                    made = _revision_record(rid, submission, submitted_by, _now(), kept, values, note, review)
                    _write_once(staging / "revision.yaml", made)
                    _rename_into(staging, home / rid)
        return made

    def new_project(self, brand: str, project: Project, created_by: str, login: str, reason: str) -> Project:
        """Person only (FR-P2-02): create projects/<id>/ with project.yaml and history.yaml (entry "created", version
        1). policy.may_manage(created_by, "create-project"); the lead and team must be people in company.yaml; an
        existing id is refused. Both files are staged and published by one rename, so a project is never half made."""
        project = _validated(Project, _plain(project), "project")
        if project.version != 1:
            raise BrandError(f"a new project starts at version 1, not {project.version}")
        with self.pinned():
            folder = self._dir(brand)
            with _locked(folder):
                company = self.company()
                policy.may_manage(company, created_by, "create-project")
                for person in dict.fromkeys([project.lead, *project.team]):
                    policy.person_of(company, person)
                home = _record_path(folder, PROJECTS, project.id)
                if home.exists() or home.is_symlink():
                    raise BrandError(f"project '{project.id}' already exists in brand '{brand}' ({home})")
                entry = _validated(ProjectChange, {"version": 1, "action": "created", "changed_by": created_by,
                                                   "login": login, "reason": reason, "date": _now(),
                                                   "project": project.model_dump()}, "project history")
                with self._staging(folder) as staging:
                    _append_entry(staging / "history.yaml", ProjectHistory, entry)
                    _write_once(staging / "project.yaml", project)
                    home.parent.mkdir(exist_ok=True)
                    _rename_into(staging, home)
        return project

    def change_project(self, brand: str, project: str, update: dict[str, Any], changed_by: str, login: str,
                       reason: str) -> Project:
        """Person only (FR-P2-05): policy.may_manage(changed_by, "change-project", project) under the lock; set the
        given ProjectField keys, raise version by one, append the change (with
        the whole new record) to history.yaml, then write project.yaml from it (ADR-014). Nothing changes when the
        update sets nothing new. A project.yaml that differs from the last history entry (a change cut short between
        its two writes) is rewritten from the history first, once the person may change the project, so retrying a
        change cut short heals it; the refusal then says so."""
        fields = get_args(ProjectField)
        if not isinstance(update, dict) or not update:
            raise BrandError(f"say what to change; a project change may set: {', '.join(fields)}")
        if unknown := [str(k) for k in update if k not in fields]:
            raise BrandError(f"a project change may set only {', '.join(fields)}; not {', '.join(unknown)}")
        with self.pinned():
            folder, home = self._project_dir(brand, project)
            with _locked(folder):
                current = self._current_project(brand, project)
                company = self.company()
                policy.may_manage(company, changed_by, "change-project", current)
                healed = _heal_project(home, current)  # ADR-014: a change cut short is finished from the history
                changed = _validated(Project, {**current.model_dump(), **update, "version": current.version + 1},
                                     f"project {project}")
                names = [f for f in fields if getattr(changed, f) != getattr(current, f)]
                if not names:
                    raise BrandError(f"nothing changes: {brand}/{project} already has "
                                     + ", ".join(f"{k} {update[k]}" for k in update)
                                     + ("; project.yaml was behind its history.yaml (a change cut short, or an edit by "
                                        "hand) and is now rewritten from it" if healed else ""))
                for person in sorted({changed.lead, *changed.team} - {current.lead, *current.team}):
                    policy.person_of(company, person)
                entry = _validated(ProjectChange, {"version": changed.version, "action": "changed", "changed": names,
                                                   "changed_by": changed_by, "login": login, "reason": reason,
                                                   "date": _now(), "project": changed.model_dump()}, "project history")
                _append_entry(_record_path(home, "history.yaml"), ProjectHistory, entry)  # the journal first (ADR-014)
                _write(_record_path(home, "project.yaml"), None, _dump(changed.model_dump(exclude_none=True)))
        return changed

    def _seen_revision(self, brand: str, project: str, submission: str, revision: str) -> str:
        """The revision id a person typed: r<k>, or its full path <brand>/<project>/s<n>/r<k> (models.REVISION_REF)."""
        found = re.fullmatch(REVISION_REF, revision) if isinstance(revision, str) else None
        if found:
            if (found["brand"], found["project"], found["submission"]) != (brand, project, submission):
                raise BrandError(f"{revision} is not a revision of {brand}/{project}/{submission}")
            return found["revision"]
        if isinstance(revision, str) and REVISION_ID.fullmatch(revision):
            return revision
        raise BrandError(f"'{revision}' is not a revision; type it as {brand}/{project}/{submission}/r1")

    def decide_submission(self, brand: str, project: str, submission: str, revision: str, action: str,
                          decided_by: str, login: str, reason: str, feedback: str | None = None,
                          accept_stale: bool = False) -> SubmissionDecision:
        """Person only (FR-P2-11 to FR-P2-13, FR-P2-15): the one kernel entry for approve, request-changes, reject and
        withdraw (ADR-017). `revision` is the revision the person saw and typed in full (acme/spring/s1/r1); refused
        unless it is the latest, so a revision added after they looked is never decided. Under the lock: the
        transition from contracts.TRANSITIONS (workflow.after), the person (workflow.may_act with every revision:
        a decider who submitted any revision is refused), staleness against the latest revision's review basis (workflow.stale; refused unless
        accept_stale, which records `current`), then the decision is appended with the decider's role in company.yaml
        now (`decider_role`); a final approved or rejected decision then appends its memory entry. Memory entries
        missing for earlier final decisions are appended first (the repair of an interrupted decision, ADR-014), but
        only for a decision policy.decision_problem passes, whose records fold through the table and whose recorded
        role is the decider's role today: a hand-written or invalid decision is never repaired into memory (validate
        reports it). Both appends are checked before either is written, so a decision memory cannot take is refused
        with nothing written. A project.yaml behind its history is rewritten from it (ADR-014). A withdrawal is not
        checked for staleness: it judges nothing."""
        if action not in PERSON_ACTIONS:
            raise BrandError(f"'{action}' is not a decision; decisions: {', '.join(PERSON_ACTIONS)} "
                             "(new work on a submission is a revision)")
        with self.pinned():
            folder, project_home = self._project_dir(brand, project)
            with _locked(folder):
                seen = self._seen_revision(brand, project, submission, revision)
                current = self._current_project(brand, project)
                record = self.submission(brand, project, submission)
                revisions = self.revisions(brand, project, submission)
                latest = revisions[-1]
                if seen != latest.id:
                    raise BrandError(f"{brand}/{project}/{submission}/{seen} is not the latest revision; the latest is "
                                     f"{latest.id}: look at {brand}/{project}/{submission}/{latest.id} and decide on that")
                workflow.after(workflow.state_of([r.id for r in revisions],
                                                 self.submission_decisions(brand, project, submission)), action)
                company = self.company()
                workflow.may_act(company, decided_by, action, record, current, revisions)
                now = self.basis(brand, project)
                changed = workflow.stale(latest.review.basis, now).fields
                if changed and action in DECIDING_ACTIONS and not accept_stale:
                    raise BrandError(f"{latest.id} was reviewed against an older {brand}/{project}: "
                                     f"{', '.join(changed)} changed since. Submit a revision with a new review, or "
                                     "decide with --accept-stale to record both")
                outcome = OUTCOMES[action]
                source = self._pattern_source(brand, project, record.pattern) if outcome in MEMORY_OUTCOMES else None
                decision = _validated(SubmissionDecision, {
                    "submission": submission, "revision": latest.id, "outcome": outcome, "decided_by": decided_by,
                    "decider_role": policy.person_of(company, decided_by).role, "login": login, "reason": reason,
                    "feedback": feedback, "date": _now(), "reviewed": latest.review.basis.model_dump(),
                    "current": now.model_dump() if changed else None}, "decision")
                entry = None if source is None else _memory_entry(project, record, latest, decision, source)
                index = _record_path(folder, "memory", "index.yaml")
                # Both logs must take their entry before either is written: a decision is never recorded and then
                # reported as refused because memory could not take it.
                _appended_text(_record_path(self._submission_dir(brand, project, submission), "decisions.yaml"),
                               SubmissionDecisions, decision)
                if entry is not None:
                    _appended_text(index, MemoryIndex, entry)
                _heal_project(project_home, current)
                self._repair_memory(brand, folder, company)  # ADR-014: before the next decision
                home = self._submission_dir(brand, project, submission)
                _append_entry(_record_path(home, "decisions.yaml"), SubmissionDecisions, decision)  # the journal first
                if entry is not None:
                    _append_entry(index, MemoryIndex, entry)
        return decision

    def _repair_memory(self, brand: str, folder: Path, company: Company | None) -> None:
        """Append the memory entry of each earlier final decision that has none (a decision cut short between its two
        appends, ADR-014), but only for a decision policy.decision_problem passes and whose records fold through the
        transition table: a hand-written or invalid decision is never repaired into memory. A project or submission
        that cannot be read is skipped here; validate reports it. Hold the brand lock."""
        path = _record_path(folder, "memory", "index.yaml")
        have = {(e.project, e.submission) for e in _log_entries(path, MemoryIndex)}
        for project in self.projects(brand):
            try:
                current = self._current_project(brand, project)
                records = self.submissions(brand, project)
            except BrandError:
                continue
            for record in records:
                if (project, record.id) in have:
                    continue
                try:
                    entry = self._missing_entry(brand, project, current, record, company)
                except BrandError:
                    continue
                if entry is not None:
                    _append_entry(path, MemoryIndex, entry)

    def _missing_entry(self, brand: str, project: str, current: Project, record: Submission,
                       company: Company | None) -> MemoryEntry | None:
        """The memory entry a submission's final decision should have, or None when it has no final decision or its
        decision may not count: policy.decision_problem refuses it, its records break the transition table, or the
        role it records is not the decider's role in company.yaml today."""
        decided = self.submission_decisions(brand, project, record.id)
        if not decided or decided[-1].outcome not in MEMORY_OUTCOMES:
            return None
        revisions = self.revisions(brand, project, record.id)
        workflow.state_of([r.id for r in revisions], decided)  # records that break the table are never repaired from
        last = decided[-1]
        if policy.decision_problem(company, last, record, revisions, current) is not None:
            return None
        # Stricter than validate, which only warns when a valid role changed (OQ-P2-15): a repair writes memory without
        # the person, so the role recorded must be the decider's role in company.yaml today (a forged role is not).
        role_now = policy.person_of(company, last.decided_by).role
        if role_now != last.decider_role or role_now not in DECIDER_ROLES:
            return None
        revision = next(r for r in revisions if r.id == last.revision)
        return _memory_entry(project, record, revision, last, self._pattern_source(brand, project, record.pattern))

    def add_exception(self, brand: str, project: str, rule: str, owner: str, reason: str, until: str,
                      pattern: str | None, added_by: str, login: str) -> RuleException:
        """Person only (FR-P2-17, FR-P2-19): append exception e<n> after policy.check_exception passes (the rules and
        the patterns the project sees, with their lock state, read under the lock)."""
        with self.pinned():
            folder, home = self._project_dir(brand, project)
            with _locked(folder):
                current = self._current_project(brand, project)
                path = _record_path(home, "exceptions.yaml")
                taken = [e.id for e in _log_entries(path, ExceptionLog) if isinstance(e, RuleException)]
                exception = _validated(RuleException, {
                    "kind": "exception", "id": workflow.next_id(taken, "e"), "rule": rule, "pattern": pattern,
                    "owner": owner, "reason": reason, "until": until, "added_by": added_by, "login": login,
                    "added": _now()}, "exception")
                policy.check_exception(exception, self.rules(), self._sourced_patterns(brand, project), self.company(),
                                       self.today())
                _append_entry(path, ExceptionLog, exception)
                _heal_project(home, current)  # ADR-014
        return exception

    def end_exception(self, brand: str, project: str, exception: str, ended_by: str, login: str,
                      reason: str) -> ExceptionEnd:
        """Person only (FR-P2-17): policy.may_manage(ended_by, "end-exception"); append an end entry for an
        exception that is not ended yet (an expired one may be ended, which settles validate's warning). The
        exception's entry is unchanged."""
        with self.pinned():
            folder, home = self._project_dir(brand, project)
            with _locked(folder):
                current = self._current_project(brand, project)
                policy.may_manage(self.company(), ended_by, "end-exception", current)
                path = _record_path(home, "exceptions.yaml")
                entries = _log_entries(path, ExceptionLog)
                added = [e.id for e in entries if isinstance(e, RuleException)]
                if exception not in added:
                    raise BrandError(f"no exception '{exception}' in {brand}/{project}; exceptions: "
                                     f"{', '.join(dict.fromkeys(added)) or 'none'}")
                if any(isinstance(e, ExceptionEnd) and e.exception == exception for e in entries):
                    raise BrandError(f"exception {exception} of {brand}/{project} is already ended")
                end = _validated(ExceptionEnd, {"kind": "end", "exception": exception, "ended_by": ended_by,
                                                "login": login, "reason": reason, "date": _now()}, "exception end")
                _append_entry(path, ExceptionLog, end)
                _heal_project(home, current)  # ADR-014
        return end


def _revision_record(rid: str, submission: str, by: str, made: str, files: list[SubmittedFile],
                     values: SubmittedValues | None, note: str | None, review: StoredReview) -> Revision:
    return _validated(Revision, {"schema_version": SCHEMA_VERSION, "id": rid, "submission": submission,
                                 "submitted_by": by, "created": made, "files": [f.model_dump() for f in files],
                                 "values": values.model_dump() if values else None, "note": note,
                                 "review": review.model_dump()}, "revision")


def _write_once(path: Path, record: BaseModel) -> None:
    """A record written once and never again (submission.yaml, revision.yaml, a new project.yaml; ADR-013)."""
    if not _write_new(path, _dump(record.model_dump(exclude_none=True))):
        raise BrandError(f"{path} already exists; a record is written once")


def _heal_project(home: Path, current: Project) -> bool:
    """ADR-014: project.yaml is a copy of the record in the last history entry. When it differs (a change cut short
    between its two writes, or a hand edit) a project writer rewrites it from the history. True when it did. Hold the
    brand lock. Never reached from submit or revise: they create files and never overwrite one."""
    path = _record_path(home, "project.yaml")
    try:
        written = _validated(Project, _read(path), str(path)) if path.is_file() else None
    except BrandError:
        written = None  # unreadable: the history holds the record
    if written == current:
        return False
    _write(path, None, _dump(current.model_dump(exclude_none=True)))
    return True


def _rename_into(staging: Path, target: Path) -> None:
    """Publish a staged folder as a record by one rename (ADR-016). Hold the brand lock."""
    if target.exists() or target.is_symlink():
        raise BrandError(f"{target} already exists")
    os.rename(staging, target)


def _memory_entry(project: str, record: Submission, revision: Revision, decision: SubmissionDecision,
                  source: str) -> MemoryEntry:
    """What memory/index.yaml keeps of a final decision (FR-P2-15): the reviewed basis, never today's (ADR-018)."""
    return MemoryEntry(project=project, submission=record.id, revision=revision.id, pattern=record.pattern,
                       pattern_source=source, submitted_by=record.submitted_by, decided_by=decision.decided_by,
                       outcome=decision.outcome, reason=decision.reason, date=decision.date,
                       basis=revision.review.basis, files=revision.files)
