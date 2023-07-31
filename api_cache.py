
from config import APISettings

from typing import Optional
from urllib.parse import urljoin

from requests_cache import CachedSession, SQLiteCache

_settings = APISettings()


class LiveServerCachedSession(CachedSession):
    """Session with base url"""

    def __init__(self, base_url: Optional[str] = None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.base_url = base_url

    def request(self, method, url, *args, **kwargs):
        url = urljoin(self.base_url.rstrip("/") + "/", url.lstrip("/"))
        return super().request(method, url, *args, **kwargs)


REQUESTS_CACHE = SQLiteCache(db_path=_settings.cache_path, wal=True)
