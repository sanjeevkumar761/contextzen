"""Load local, trusted plugin packages; never import plugin-supplied code."""

from pathlib import Path
from typing import TypeVar

import yaml

from contextzen.models import (
    AppError,
    Context,
    ContextCatalog,
    Fixture,
    Model,
    PluginManifest,
    Settings,
)

T = TypeVar("T", bound=Model)


def inside(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise AppError("Configured file must remain inside its package/workspace.")
    return path


def load_yaml(path: Path, schema: type[T]) -> T:
    try:
        contents = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise AppError(f"Invalid YAML in {path.name}. Check its syntax.") from error
    return schema.model_validate(contents)


class Plugin:
    def __init__(self, directory: Path) -> None:
        self.directory = directory.resolve()
        self.manifest = load_yaml(directory / "plugin.yaml", PluginManifest)
        catalog = load_yaml(inside(directory, self.manifest.context), ContextCatalog)
        self.contexts = {entry.id: entry for entry in catalog.contexts}
        self.skills = {entry.id: entry for entry in self.manifest.skills}
        if len(self.contexts) != len(catalog.contexts):
            raise AppError("Duplicate context IDs in plugin.")
        if len(self.skills) != len(self.manifest.skills):
            raise AppError("Duplicate skill IDs in plugin.")
        for skill in self.skills.values():
            path = inside(self.directory, skill.path)
            if not path.is_file():
                raise AppError(f"Missing skill file: {skill.id}")
        for context in self.contexts.values():
            allowed = (
                {"report-catalog", "company-financials"}
                if context.kind == "analytics"
                else {"operational-documents"}
            )
            if context.binding not in allowed:
                raise AppError(f"Context binding does not match kind: {context.id}")
            if context.kind == "document" and not context.document_id:
                raise AppError(f"Document context needs document_id: {context.id}")

    def load_skill(self, skill_id: str) -> str:
        if skill_id not in self.skills:
            raise AppError("Unknown skill. Use a skill ID from the plugin catalog.")
        return inside(self.directory, self.skills[skill_id].path).read_text(encoding="utf-8")

    def catalog(self) -> dict[str, object]:
        return {
            "plugin": self.manifest.model_dump(exclude={"context"}),
            "contexts": [context.model_dump() for context in self.contexts.values()],
        }


class PluginRegistry:
    """Explicit local packages sharing unambiguous skill and context IDs."""

    def __init__(self, plugins: list[Plugin]) -> None:
        if not plugins:
            raise AppError("At least one plugin must be configured.")
        self.plugins = plugins
        self.contexts: dict[str, Context] = {}
        self.skill_owners: dict[str, Plugin] = {}
        ids: set[str] = set()
        for plugin in plugins:
            if plugin.manifest.id in ids:
                raise AppError(f"Duplicate plugin ID: {plugin.manifest.id}")
            ids.add(plugin.manifest.id)
            for skill_id in plugin.skills:
                if skill_id in self.skill_owners:
                    raise AppError(f"Duplicate skill ID across plugins: {skill_id}")
                self.skill_owners[skill_id] = plugin
            for context_id, context in plugin.contexts.items():
                if context_id in self.contexts:
                    raise AppError(f"Duplicate context ID across plugins: {context_id}")
                self.contexts[context_id] = context

    def load_skill(self, skill_id: str) -> str:
        owner = self.skill_owners.get(skill_id)
        if owner is None:
            raise AppError("Unknown skill. Use a skill ID from the plugin catalog.")
        return owner.load_skill(skill_id)

    def catalog(self) -> dict[str, object]:
        return {"plugins": [plugin.catalog() for plugin in self.plugins]}

    def versions(self) -> list[str]:
        return [f"{p.manifest.id}@{p.manifest.version}" for p in self.plugins]


def load_workspace(root: Path) -> tuple[Settings, PluginRegistry, Fixture]:
    settings = load_yaml(root / "config" / "sources.yaml", Settings)
    fixture = load_yaml(inside(root, settings.fixture_file), Fixture)
    registry = PluginRegistry([Plugin(inside(root, path)) for path in settings.plugins])
    return settings, registry, fixture
