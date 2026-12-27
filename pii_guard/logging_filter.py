"""Logging filter: PII never reaches log files.

    import logging
    from pii_guard import RedactingFilter
    handler = logging.StreamHandler()
    handler.addFilter(RedactingFilter())
"""
import logging

from .core import redact


class RedactingFilter(logging.Filter):
    def __init__(self, mode: str = "label"):
        super().__init__()
        self.mode = mode

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage(), self.mode)[0]
        record.args = ()
        return True
