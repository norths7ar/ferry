"""DSH's independently owned Ferry provider fragment.

Restore is fragment-based, not a whole-file rollback.
"""

from __future__ import annotations

import copy
import io
from pathlib import Path

from pydantic import BaseModel, ConfigDict, JsonValue
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.emitter import RoundTripEmitter
from ruamel.yaml.error import CommentMark, YAMLError
from ruamel.yaml.tokens import CommentToken
from ruamel.yaml.util import load_yaml_guess_indent

from backend.storage import ModelRecord

from .files import read_text
from .types import FieldChange, FileChange, HarnessError, Snapshot

LEGACY_FIELD = "llm-pi-ai.providers.ferry"
PROFILE_FIELD = "[id=llm-pi-ai].config.providers.ferry"


class DshOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _BoundaryComment(CommentToken):
    """A standalone comment retained after its adjacent owned value is removed."""


class _DshEmitter(RoundTripEmitter):
    def write_comment(self, comment, pre=False):
        if pre and isinstance(comment, _BoundaryComment):
            comment.start_mark.column = self.indent or 0
        super().write_comment(comment, pre)


def _yaml() -> YAML:
    parser = YAML()
    parser.preserve_quotes = True
    parser.width = 4096
    parser.allow_duplicate_keys = False
    return parser


def _target(target: Path) -> tuple[Path, bool]:
    profile = target / "profiles" / "desktop" / "cordis.patch.yml"
    if profile.exists():
        return profile, True
    if (profile.parent / "package.json").exists():
        raise HarnessError(
            "missing_profile",
            "DSH desktop profile exists but its patch file is missing; create an empty YAML list first.",
            profile,
        )
    return target / "settings.yaml", False


def lock_path(config_path: Path) -> Path:
    target = (
        config_path.parent / "package.json"
        if config_path.name == "cordis.patch.yml"
        else config_path
    )
    return target.with_name(target.name + ".lock")


def _parse(source: str | None, profile: bool) -> CommentedMap | CommentedSeq:
    try:
        data = _yaml().load(source) if source is not None else None
    except YAMLError, ValueError, RecursionError:
        raise HarnessError("invalid_config", "DSH configuration is not valid YAML.") from None
    if data is None and not profile:
        data = CommentedMap()
    if source is None and profile:
        data = CommentedSeq()
    if profile:
        if not isinstance(data, CommentedSeq) or any(
            not isinstance(row, CommentedMap) for row in data
        ):
            raise HarnessError("invalid_config", "DSH profile must be a list of loader mappings.")
    elif not isinstance(data, CommentedMap):
        raise HarnessError("invalid_config", "DSH settings must be a mapping.")
    return data


def _check_mapping(mapping: CommentedMap) -> None:
    if mapping.yaml_anchor() or mapping.merge:
        raise HarnessError(
            "unsafe_container", "DSH managed containers must not use YAML anchors or merges."
        )


def _container(
    data: CommentedMap | CommentedSeq,
    profile: bool,
    *,
    create: bool = False,
    trail: list[tuple[CommentedMap | CommentedSeq, str | int]] | None = None,
) -> CommentedMap | None:
    if profile:
        if not isinstance(data, CommentedSeq):
            raise HarnessError("invalid_config", "DSH profile must be a list.")
        matches = [
            (index, row)
            for index, row in enumerate(data)
            if isinstance(row, CommentedMap) and row.get("id") == "llm-pi-ai"
        ]
        if len(matches) > 1:
            raise HarnessError(
                "ambiguous_loader", "DSH profile contains multiple llm-pi-ai loaders."
            )
        if not matches:
            if not create:
                return None
            data.append(CommentedMap({"id": "llm-pi-ai", "config": CommentedMap()}))
            matches = [(len(data) - 1, data[-1])]
        index, cursor = matches[0]
        if trail is not None:
            trail.append((data, index))
        parts = ("config", "providers")
    else:
        if not isinstance(data, CommentedMap):
            raise HarnessError("invalid_config", "DSH settings must be a mapping.")
        cursor, parts = data, ("llm-pi-ai", "providers")
    for part in parts:
        _check_mapping(cursor)
        if part not in cursor:
            if not create:
                return None
            cursor[part] = CommentedMap()
        if trail is not None:
            trail.append((cursor, part))
        cursor = cursor[part]
        if not isinstance(cursor, CommentedMap):
            raise HarnessError("unsafe_container", "DSH provider container is not a mapping.")
    _check_mapping(cursor)
    return cursor


def _fragment(data: CommentedMap | CommentedSeq, profile: bool) -> object:
    container = _container(data, profile)
    return container.get("ferry") if container is not None else None


def _owned_comments(
    data: CommentedMap | CommentedSeq, profile: bool, source: str | None
) -> list[str]:
    container = _container(data, profile)
    if not source or container is None or "ferry" not in (container.lc.data or {}):
        return []
    key_line, key_column = container.lc.key("ferry")
    lines = source.splitlines()
    comments: dict[int, str] = {}
    for token in _comment_tokens([container["ferry"], container.ca.items.get("ferry")]):
        line_no = token.start_mark.line
        for part in token.value.splitlines():
            if not part.strip():
                continue
            while line_no < len(lines) and not lines[line_no].strip():
                line_no += 1
            if line_no >= len(lines):
                break
            line = lines[line_no]
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if line_no == key_line or not stripped.startswith("#") or indent > key_column:
                comments[line_no] = part.strip()
            line_no += 1
    return list(comments.values())


def _check_owned(
    data: CommentedMap | CommentedSeq,
    source: str | None,
    applied: str | None,
    profile: bool,
    path: Path,
) -> None:
    recorded = _parse(applied, profile)
    fragment = _fragment(data, profile)
    if fragment != _fragment(recorded, profile) or _owned_comments(
        data, profile, source
    ) != _owned_comments(recorded, profile, applied):
        raise HarnessError(
            "managed_conflict", "DSH Ferry provider was changed outside Ferry.", path
        )
    pending = [fragment]
    while pending:
        item = pending.pop()
        if isinstance(item, CommentedMap):
            _check_mapping(item)
            pending.extend(item.values())
        elif isinstance(item, CommentedSeq):
            if item.yaml_anchor():
                raise HarnessError(
                    "managed_conflict", "DSH Ferry provider gained a YAML anchor.", path
                )
            pending.extend(item)


def _comment_tokens(node: object):
    seen: set[int] = set()
    stack = [node]
    while stack:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, CommentToken):
            yield item
            continue
        if isinstance(item, CommentedMap | CommentedSeq):
            stack.extend((item.ca.comment, item.ca.end, *item.ca.items.values()))
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list | tuple):
            stack.extend(item)


def _boundary_comments(
    container: CommentedMap, source: str | None, *, remove: bool
) -> list[CommentToken]:
    if not source or "ferry" not in (container.lc.data or {}):
        return []
    key_line, key_column = container.lc.key("ferry")
    lines = source.splitlines()
    key_comments = container.ca.items.get("ferry")
    discarded = (key_comments or []) if remove else (key_comments or [])[2:]
    boundary: dict[int, CommentToken] = {}
    for token in _comment_tokens([container["ferry"], discarded]):
        line_no = token.start_mark.line
        for part in token.value.splitlines():
            if not part.strip():
                continue
            while line_no < len(lines) and not lines[line_no].strip():
                line_no += 1
            if line_no >= len(lines):
                break
            line = lines[line_no]
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if line_no != key_line and stripped.startswith("#") and indent <= key_column:
                boundary[line_no] = _BoundaryComment(stripped + "\n", CommentMark(0))
            line_no += 1
    if key_comments and not remove:
        key_comments[2:] = [None, None]
    return [boundary[line] for line in sorted(boundary)]


def _edit(
    data: CommentedMap | CommentedSeq,
    profile: bool,
    source: str | None,
    block: dict[str, JsonValue] | None,
) -> list[CommentToken]:
    trail: list[tuple[CommentedMap | CommentedSeq, str | int]] = []
    container = _container(data, profile, create=block is not None, trail=trail)
    if container is None:
        return []
    comments = _boundary_comments(container, source, remove=block is None)
    if block is None:
        container.pop("ferry", None)
        container.ca.items.pop("ferry", None)
    else:
        container["ferry"] = copy.deepcopy(block)
    if not comments:
        return []
    for parent, key in reversed([*trail, (container, "ferry")]):
        if isinstance(parent, CommentedMap):
            if key not in (parent.lc.data or {}):
                continue
            line = parent.lc.key(key)[0]
            siblings = [
                other
                for other in parent
                if other in parent.lc.data and parent.lc.key(other)[0] > line
            ]
        else:
            if not isinstance(key, int):
                continue
            siblings = list(range(key + 1, len(parent)))
        for next_key in siblings:
            slots = parent.ca.items.setdefault(next_key, [None, None, None, None])
            slots[1] = comments + (slots[1] or [])
            return []
    return comments


def _render(
    data: CommentedMap | CommentedSeq, original: str | None, tail: list[CommentToken]
) -> str:
    stream = io.StringIO()
    parser = _yaml()
    if original:
        _, indent, offset = load_yaml_guess_indent(original, yaml=_yaml())
        if isinstance(indent, int) and indent > 0:
            parser.indent(mapping=indent, sequence=indent, offset=offset or 0)
    parser.Emitter = _DshEmitter
    parser.dump(data, stream)
    rendered = stream.getvalue() + "".join(token.value for token in tail)
    if original and "\r\n" in original and original.count("\n") == original.count("\r\n"):
        rendered = rendered.replace("\r\n", "\n").replace("\n", "\r\n")
    return rendered


def _prune_created_containers(
    data: CommentedMap | CommentedSeq, original: CommentedMap | CommentedSeq, profile: bool
) -> None:
    """Remove empty scaffolding only when Ferry introduced it and no comment was added."""
    if profile:
        if not isinstance(data, CommentedSeq) or not isinstance(original, CommentedSeq):
            return
        rows = [
            (index, row)
            for index, row in enumerate(data)
            if isinstance(row, CommentedMap) and row.get("id") == "llm-pi-ai"
        ]
        if not rows:
            return
        index, current = rows[0]
        before = next(
            (
                row
                for row in original
                if isinstance(row, CommentedMap) and row.get("id") == "llm-pi-ai"
            ),
            CommentedMap(),
        )
        paths = ("config", "providers")
    else:
        if not isinstance(data, CommentedMap) or not isinstance(original, CommentedMap):
            return
        current, before = data, original
        index = -1
        paths = ("llm-pi-ai", "providers")
    chain: list[tuple[CommentedMap, CommentedMap, str]] = []
    for key in paths:
        child = current.get(key)
        if not isinstance(child, CommentedMap):
            break
        chain.append((current, before, key))
        old_child = before.get(key)
        current = child
        before = old_child if isinstance(old_child, CommentedMap) else CommentedMap()
    for parent, old_parent, key in reversed(chain):
        child = parent.get(key)
        if (
            key not in old_parent
            and isinstance(child, CommentedMap)
            and not child
            and not list(_comment_tokens(child))
            and not list(_comment_tokens(parent.ca.items.get(key)))
        ):
            del parent[key]
    if profile and isinstance(data, CommentedSeq) and index >= 0:
        row = data[index]
        existed = any(
            isinstance(old, CommentedMap) and old.get("id") == "llm-pi-ai" for old in original
        )
        if not existed and set(row) == {"id"} and not list(_comment_tokens(row)):
            del data[index]


def _provider(models: list[ModelRecord], base_url: str) -> dict[str, JsonValue]:
    rows: list[JsonValue] = []
    for model in sorted(models, key=lambda item: (-item.priority, item.route_id)):
        modalities: list[JsonValue] = list(
            dict.fromkeys(value for value in model.input_modalities if value in {"text", "image"})
        )
        if not model.visible or not modalities:
            continue
        row: dict[str, JsonValue] = {
            "id": model.public_id,
            "name": model.display_name,
            "input": modalities,
        }
        if model.context_length is not None and model.context_length > 0:
            row["contextWindow"] = model.context_length
        if model.max_output_tokens is not None and model.max_output_tokens > 0:
            row["maxTokens"] = model.max_output_tokens
        # Declaring "off" changes requests with no explicit effort in pi-ai.
        efforts: dict[str, JsonValue] = {
            level: level
            for level in ("minimal", "low", "medium", "high", "xhigh", "max")
            if level in model.reasoning_levels
        }
        if efforts:
            row["reasoningEfforts"] = efforts
        rows.append(row)
    return {"displayName": "Ferry", "api": "openai-responses", "baseURL": base_url, "models": rows}


def inspect_target(target: Path) -> tuple[str, bool]:
    path, profile = _target(target)
    source = read_text(path)
    data = _parse(source, profile)
    container = _container(data, profile)
    return str(path), container is not None and "ferry" in container


def prepare_apply(
    target: Path,
    options: DshOptions,
    models: list[ModelRecord],
    base_url: str,
    snapshot: Snapshot | None,
) -> list[FileChange]:
    path, profile = _target(target)
    source = read_text(path)
    data = _parse(source, profile)
    field = PROFILE_FIELD if profile else LEGACY_FIELD
    container = _container(data, profile)
    current = _fragment(data, profile)
    if snapshot is not None:
        if str(path) not in snapshot.files:
            raise HarnessError(
                "target_changed",
                "DSH moved to another configuration store; restore the recorded target first.",
                path,
            )
        previous = snapshot.files[str(path)]
        _check_owned(data, source, previous.applied, profile, path)
    elif container is not None and "ferry" in container:
        raise HarnessError("unowned_conflict", "DSH already has an unmanaged Ferry provider.", path)
    desired = _provider(models, base_url)
    baseline = source
    if snapshot is not None:
        previous = snapshot.files[str(path)]
        if source == previous.applied:
            baseline = previous.original
        else:
            baseline_data = _parse(source, profile)
            baseline_tail = _edit(baseline_data, profile, source, None)
            _prune_created_containers(baseline_data, _parse(previous.original, profile), profile)
            baseline = _render(baseline_data, source, baseline_tail)
    if current == desired:
        return [
            FileChange(
                path=path,
                before=source,
                after=source,
                owned=[field],
                changes=[],
                baseline=baseline,
                rebase=True,
            )
        ]
    tail = _edit(data, profile, source, desired)
    after = _render(data, source, tail)
    return [
        FileChange(
            path=path,
            before=source,
            after=after,
            owned=[field],
            changes=[FieldChange(field=field, operation="set", value=desired)],
            baseline=baseline,
            rebase=True,
        )
    ]


def prepare_restore(target: Path, snapshot: Snapshot) -> list[FileChange]:
    changes: list[FileChange] = []
    for raw_path, stored in snapshot.files.items():
        path = Path(raw_path)
        profile = path.name == "cordis.patch.yml"
        source = read_text(path)
        if source == stored.applied:
            after = stored.original
        else:
            data = _parse(source, profile)
            _check_owned(data, source, stored.applied, profile, path)
            tail = _edit(data, profile, source, None)
            _prune_created_containers(data, _parse(stored.original, profile), profile)
            after = (
                None
                if stored.original is None
                and not data
                and not list(_comment_tokens(data))
                and not tail
                else _render(data, source, tail)
            )
        field = PROFILE_FIELD if profile else LEGACY_FIELD
        changes.append(
            FileChange(
                path=path,
                before=source,
                after=after,
                owned=stored.owned,
                changes=[FieldChange(field=field, operation="remove", value=None)]
                if source != after
                else [],
            )
        )
    return changes
