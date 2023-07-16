
from uuid import uuid4
from threading import Lock


# This will break when using multithreading because
# using Lock is tricky as it may cause deadlock

class Storage(dict):
    _current_storage: "Storage" = None
    _lck = Lock()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._old_storage = None

    def var(self, val):
        name = uuid4().hex
        self[name] = val
        return name

    def __enter__(self):
        Storage._lck.acquire()
        self._old_storage = Storage._current_storage
        Storage._current_storage = self

    def __exit__(self, exception_type, exception_value, exception_traceback):
        Storage._current_storage = self._old_storage
        self._old_storage = None
        Storage._lck.release()

    @classmethod
    @property
    def storage(cls):
        return cls._current_storage
