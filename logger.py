import os
import logging
from datetime import date


def setup_logger(logger: logging.Logger = None, log_dir: str = "./logs/"):
    _logger = logger or logging.getLogger()  # Root logger
    _logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # stderr
    stderr_logger = logging.StreamHandler()
    stderr_logger.setLevel(logging.INFO)
    stderr_logger.setFormatter(formatter)
    _logger.addHandler(stderr_logger)

    # Make sure log dir exists. If not, auto-create
    os.makedirs(log_dir, exist_ok=True)

    log_file_name = os.path.join(log_dir, "{log_date}-{log_level}.log")
    curr_time = date.today().strftime("%Y_%m_%d")

    debug_file = logging.FileHandler(
        log_file_name.format(
            log_date=curr_time, log_level=logging.getLevelName(logging.DEBUG)
        )
    )
    debug_file.setLevel(logging.DEBUG)
    debug_file.setFormatter(formatter)
    _logger.addHandler(debug_file)

    error_hander = logging.FileHandler(
        log_file_name.format(
            log_date=curr_time, log_level=logging.getLevelName(logging.ERROR)
        )
    )
    error_hander.setLevel(logging.ERROR)
    error_hander.setFormatter(formatter)
    _logger.addHandler(error_hander)
