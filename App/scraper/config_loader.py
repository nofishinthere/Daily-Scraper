from __future__ import annotations

import os
import re
from pathlib import Path

import yaml

from scraper.models import (
    AntiDetectConfig,
    AppSettings,
    AuthConfig,
    ConsoleNotifierConfig,
    DatabaseConfig,
    DedupConfig,
    DefaultsConfig,
    EmailNotifierConfig,
    FieldConfig,
    NotifiersConfig,
    PaginationConfig,
    RetryConfig,
    SelectorsConfig,
    SiteConfig,
    WebConfig,
    WebhookNotifierConfig,
)

_ENV_VAR_RE = re.compile(r"\$\{(\w+)\}")


def _interpolate_env(value: str) -> str:
    def _replace(m: re.Match) -> str:
        var = m.group(1)
        val = os.environ.get(var)
        if val is None:
            raise ConfigError(f"Environment variable '{var}' is not set")
        return val

    return _ENV_VAR_RE.sub(_replace, value)


def _interpolate_dict(obj: object) -> object:
    if isinstance(obj, str):
        return _interpolate_env(obj)
    if isinstance(obj, dict):
        return {k: _interpolate_dict(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_interpolate_dict(v) for v in obj]
    return obj


class ConfigError(Exception):
    pass


def _dict_to_dataclass(cls: type, data: dict, parent_path: str = "") -> object:
    """Recursively convert dict to dataclass instance with field validation."""
    kwargs = {}
    for f_name, f_def in cls.__dataclass_fields__.items():
        key = f_name
        raw = data.get(key)
        if raw is None:
            if f_def.default is not f_def.default_factory:  # has default
                kwargs[f_name] = f_def.default
            elif isinstance(f_def.default_factory, type):  # use factory
                kwargs[f_name] = f_def.default_factory()
            else:
                kwargs[f_name] = f_def.default_factory()  # call it
        else:
            kwargs[f_name] = raw

    if cls is SiteConfig:
        return _build_site_config(kwargs)
    if cls is AppSettings:
        return _build_app_settings(kwargs)
    if cls is SelectorsConfig:
        return _build_selectors_config(kwargs)
    if cls is AntiDetectConfig:
        return AntiDetectConfig(**kwargs)
    if cls is PaginationConfig:
        return PaginationConfig(**kwargs)
    if cls is AuthConfig:
        return AuthConfig(**kwargs)
    if cls is RetryConfig:
        return RetryConfig(**kwargs)
    if cls is DedupConfig:
        return DedupConfig(**kwargs)
    if cls is DatabaseConfig:
        return DatabaseConfig(**kwargs)
    if cls is WebConfig:
        return WebConfig(**kwargs)
    if cls is DefaultsConfig:
        return DefaultsConfig(**kwargs)
    if cls is NotifiersConfig:
        return _build_notifiers_config(kwargs)
    if cls is ConsoleNotifierConfig:
        return ConsoleNotifierConfig(**kwargs)
    if cls is WebhookNotifierConfig:
        return WebhookNotifierConfig(**kwargs)
    if cls is EmailNotifierConfig:
        return EmailNotifierConfig(**kwargs)
    if cls is FieldConfig:
        return FieldConfig(**kwargs)
    return cls(**kwargs)


def _build_selectors_config(data: dict) -> SelectorsConfig:
    fields = {}
    for name, fdata in data.get("fields", {}).items():
        fields[name] = FieldConfig(**fdata)
    return SelectorsConfig(container=data["container"], fields=fields)


def _build_site_config(data: dict) -> SiteConfig:
    anti = AntiDetectConfig(**data["anti_detect"]) if data.get("anti_detect") else AntiDetectConfig()
    pagination = PaginationConfig(**data["pagination"]) if data.get("pagination") else PaginationConfig()
    auth = AuthConfig(**data["auth"]) if data.get("auth") else AuthConfig()
    retry = RetryConfig(**data["retry"]) if data.get("retry") else RetryConfig()
    dedup = DedupConfig(**data["dedup"]) if data.get("dedup") else DedupConfig()

    selectors = None
    if data.get("selectors"):
        selectors = _build_selectors_config(data["selectors"])

    return SiteConfig(
        name=data["name"],
        url=data["url"],
        enabled=data.get("enabled", True),
        schedule=data.get("schedule", "0 */6 * * *"),
        anti_detect=anti,
        pagination=pagination,
        auth=auth,
        selectors=selectors,
        retry=retry,
        dedup=dedup,
        notifiers=data.get("notifiers", ["console"]),
    )


def _build_notifiers_config(data: dict) -> NotifiersConfig:
    return NotifiersConfig(
        console=ConsoleNotifierConfig(**(data.get("console") or {})),
        webhook=WebhookNotifierConfig(**(data.get("webhook") or {})),
        email=EmailNotifierConfig(**(data.get("email") or {})),
    )


def _build_app_settings(data: dict) -> AppSettings:
    db = DatabaseConfig(**data.get("database", {}))
    web = WebConfig(**data.get("web", {}))
    defaults_data = data.get("defaults", {})
    defaults = DefaultsConfig(
        anti_detect=AntiDetectConfig(**defaults_data.get("anti_detect", {})),
        pagination=PaginationConfig(**defaults_data.get("pagination", {})),
        retry=RetryConfig(**defaults_data.get("retry", {})),
        dedup=DedupConfig(**defaults_data.get("dedup", {})),
    )
    notifiers = _build_notifiers_config(data.get("notifiers", {}))
    return AppSettings(database=db, defaults=defaults, notifiers=notifiers, web=web)


def load_settings(path: str = "config/settings.yaml") -> AppSettings:
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"Settings file not found: {path}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    raw = _interpolate_dict(raw)
    return _build_app_settings(raw)


def load_site_config(path: str) -> SiteConfig:
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"Site config not found: {path}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    raw = _interpolate_dict(raw)
    return _build_site_config(raw)


def load_all_site_configs(sites_dir: str = "config/sites") -> list[SiteConfig]:
    d = Path(sites_dir)
    if not d.exists():
        return []
    configs = []
    for f in sorted(list(d.glob("*.yaml")) + list(d.glob("*.yml"))):
        configs.append(load_site_config(str(f)))
    return configs


def save_site_config(config: SiteConfig, sites_dir: str = "config/sites") -> str:
    """Save a site config to YAML. Returns the file path."""
    import copy

    d = Path(sites_dir)
    d.mkdir(parents=True, exist_ok=True)

    data: dict = {
        "name": config.name,
        "url": config.url,
        "enabled": config.enabled,
        "schedule": config.schedule,
    }
    if config.anti_detect:
        data["anti_detect"] = config.anti_detect.__dict__
    if config.pagination:
        data["pagination"] = {k: v for k, v in config.pagination.__dict__.items() if v is not None}
    if config.auth and config.auth.type != "none":
        data["auth"] = {k: v for k, v in config.auth.__dict__.items() if v is not None}
    if config.selectors:
        fields_data = {}
        for fname, fcfg in config.selectors.fields.items():
            fields_data[fname] = {k: v for k, v in fcfg.__dict__.items() if v is not None}
        data["selectors"] = {"container": config.selectors.container, "fields": fields_data}
    if config.retry:
        data["retry"] = config.retry.__dict__
    if config.dedup:
        data["dedup"] = config.dedup.__dict__
    if config.notifiers:
        data["notifiers"] = config.notifiers

    yaml_str = yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False)
    filepath = d / f"{config.name}.yaml"
    filepath.write_text(yaml_str, encoding="utf-8")
    return str(filepath)
