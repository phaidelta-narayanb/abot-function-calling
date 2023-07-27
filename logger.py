import logging
from datetime import date
from functools import wraps

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.DEBUG)

formatter = logging.Formatter('%(asctime)s : %(levelname)s :- %(message)s')

debug_file = logging.FileHandler(f"./logs/{date.today()}-DEBUG.log")
debug_file.setLevel(logging.DEBUG)
debug_file.setFormatter(formatter)

error_hander = logging.FileHandler(f"./logs/{date.today()}-error.log","a","utf-8")
error_hander.setLevel(logging.ERROR)
error_hander.setFormatter(formatter)

LOGGER.addHandler(debug_file)
LOGGER.addHandler(error_hander)
