from enum import Enum


class GenesisItemState(str, Enum):
    NORMAL = "NORMAL"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    INACTIVE = "INACTIVE"
    CRITICAL_ACTIVE = "CRITICAL_ACTIVE"
    RESOLVED = "RESOLVED"


class AggregationInterval(str, Enum):
    I_15M = "15M"
    I_30M = "30M"
    I_1H = "1H"
    I_1D = "1D"
