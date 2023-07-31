from pydantic import BaseSettings, AnyUrl

from pathlib import PurePath
from datetime import timedelta


class GenesisSettings(BaseSettings):
    auth_token: str
    api_base_url: AnyUrl
    twc_warlvl_id = 10

    class Config:
        env_file = '.env'
        env_prefix = 'genesis_'


class GenesisVectorStoreSettings(GenesisSettings):
    cache_path: PurePath = ".cache/requests.db"
    requests_cache_expiry: timedelta = timedelta(minutes=3)
