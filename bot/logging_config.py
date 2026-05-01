"""
Logging configuration for the Binance Futures Trading Bot.
Outputs structured logs to both console and rotating log files.
"""

import logging
import logging.handlers
import os
from pathlib import Path


LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "trading_bot.log"

# Custom formatter for structured log lines
class StructuredFormatter(logging.Formatter):
    FORMATS = {
        logging.DEBUG:    "\033[90m[%(asctime)s] [DEBUG]   %(name)s - %(message)s\033[0m",
        logging.INFO:     "\033[36m[%(asctime)s] [INFO]    %(name)s - %(message)s\033[0m",
        logging.WARNING:  "\033[33m[%(asctime)s] [WARNING] %(name)s - %(message)s\033[0m",
        logging.ERROR:    "\033[31m[%(asctime)s] [ERROR]   %(name)s - %(message)s\033[0m",
        logging.CRITICAL: "\033[35m[%(asctime)s] [CRITICAL]%(name)s - %(message)s\033[0m",
    }
    FILE_FORMAT = "[%(asctime)s] [%(levelname)-8s] %(name)s - %(message)s"
    DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

    def __init__(self, use_color: bool = True):
        super().__init__(datefmt=self.DATE_FORMAT)
        self.use_color = use_color

    def format(self, record: logging.LogRecord) -> str:
        if self.use_color:
            fmt = self.FORMATS.get(record.levelno, self.FILE_FORMAT)
        else:
            fmt = self.FILE_FORMAT
        formatter = logging.Formatter(fmt, datefmt=self.DATE_FORMAT)
        return formatter.format(record)


def setup_logging(level: str = "INFO") -> None:
    """
    Configure root logger with:
    - Console handler (colourised, INFO+)
    - Rotating file handler (plain text, DEBUG+, 5 MB × 3 backups)
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    # Avoid adding duplicate handlers on repeated calls
    if root.handlers:
        return

    # --- Console handler ---
    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(StructuredFormatter(use_color=True))

    # --- File handler ---
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,   # 5 MB
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(StructuredFormatter(use_color=False))

    root.addHandler(console_handler)
    root.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """Return a named child logger (call after setup_logging)."""
    return logging.getLogger(name)
