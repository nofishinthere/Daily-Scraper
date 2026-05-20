from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FieldConfig:
    selector: str
    attribute: str = "text"
    transform: Optional[str] = None
    optional: bool = False


@dataclass
class PaginationConfig:
    type: str = "none"  # next_page | load_more | infinite_scroll | none
    next_selector: Optional[str] = None
    max_pages: int = 50
    scroll_pause: float = 2.0


@dataclass
class AntiDetectConfig:
    request_delay_min: float = 1.0
    request_delay_max: float = 3.0
    rotate_user_agent: bool = True
    headless: bool = True


@dataclass
class AuthConfig:
    type: str = "none"  # cookie | form | none
    cookies_file: Optional[str] = None
    login_url: Optional[str] = None
    username_selector: Optional[str] = None
    password_selector: Optional[str] = None
    submit_selector: Optional[str] = None
    credentials_env_prefix: Optional[str] = None


@dataclass
class SelectorsConfig:
    container: str
    fields: dict[str, FieldConfig]


@dataclass
class RetryConfig:
    max_retries: int = 3
    base_delay: float = 1.0
    backoff_factor: float = 2.0


@dataclass
class DedupConfig:
    fields: list[str] = field(default_factory=lambda: ["url"])


@dataclass
class SiteConfig:
    name: str
    url: str
    enabled: bool = True
    schedule: str = "0 */6 * * *"
    anti_detect: AntiDetectConfig = field(default_factory=AntiDetectConfig)
    pagination: PaginationConfig = field(default_factory=PaginationConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    selectors: Optional[SelectorsConfig] = None
    retry: RetryConfig = field(default_factory=RetryConfig)
    dedup: DedupConfig = field(default_factory=DedupConfig)
    notifiers: list[str] = field(default_factory=lambda: ["console"])


@dataclass
class WebConfig:
    host: str = "127.0.0.1"
    port: int = 5000
    debug: bool = False


@dataclass
class DatabaseConfig:
    path: str = "data/scraper.db"


@dataclass
class DefaultsConfig:
    anti_detect: AntiDetectConfig = field(default_factory=AntiDetectConfig)
    pagination: PaginationConfig = field(default_factory=PaginationConfig)
    retry: RetryConfig = field(default_factory=RetryConfig)
    dedup: DedupConfig = field(default_factory=DedupConfig)


@dataclass
class ConsoleNotifierConfig:
    enabled: bool = True


@dataclass
class WebhookNotifierConfig:
    enabled: bool = False
    url: str = ""
    headers: dict = field(default_factory=dict)


@dataclass
class EmailNotifierConfig:
    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    from_addr: str = ""
    to_addrs: list[str] = field(default_factory=list)


@dataclass
class NotifiersConfig:
    console: ConsoleNotifierConfig = field(default_factory=ConsoleNotifierConfig)
    webhook: WebhookNotifierConfig = field(default_factory=WebhookNotifierConfig)
    email: EmailNotifierConfig = field(default_factory=EmailNotifierConfig)


@dataclass
class AppSettings:
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    defaults: DefaultsConfig = field(default_factory=DefaultsConfig)
    notifiers: NotifiersConfig = field(default_factory=NotifiersConfig)
    web: WebConfig = field(default_factory=WebConfig)
