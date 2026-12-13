"""Structured JSON logging with request IDs and redaction of secrets and long digit runs."""
import contextvars
import json
import logging
import re
import sys
import time

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
_DIGITS = re.compile(r"(?<!\d)(\d[\d\s-]{4,}\d)(?!\d)")
_SECRET_KEYS = re.compile(r"(password|token|cookie|secret|authorization)", re.I)


def redact(text: str) -> str:
    return _DIGITS.sub(lambda m: "[REDACTED]" if sum(c.isdigit() for c in m.group(1)) >= 6 else m.group(1), text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + f".{int(record.msecs):03d}Z",
            "level": record.levelname, "logger": record.name,
            "request_id": request_id_var.get(), "msg": redact(record.getMessage()),
        }
        for k, v in getattr(record, "extra_fields", {}).items():
            data[k] = "[REDACTED]" if _SECRET_KEYS.search(k) else v
        if record.exc_info:
            data["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(data, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO") -> None:
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(level)
    for noisy in ("httpx", "httpcore", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def log_event(logger: logging.Logger, msg: str, level: int = logging.INFO, **fields) -> None:
    logger.log(level, msg, extra={"extra_fields": fields})
