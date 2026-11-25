"""Structured JSON logging. Never log request bodies, tokens or environment values."""
from __future__ import annotations
import json, logging, re, sys, time

_SECRET = re.compile(r"(gsk_[A-Za-z0-9]{10,}|Bearer\s+[A-Za-z0-9._\-]{8,})")

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = _SECRET.sub("[redacted]", record.getMessage())
        out = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + "Z", "level": record.levelname, "logger": record.name, "msg": msg}
        for k in ("request_id", "method", "path", "status", "duration_ms"):
            if hasattr(record, k):
                out[k] = getattr(record, k)
        if record.exc_info:
            out["exc"] = _SECRET.sub("[redacted]", self.formatException(record.exc_info))[-1500:]
        return json.dumps(out)

def setup(level: str = "INFO") -> None:
    h = logging.StreamHandler(sys.stderr); h.setFormatter(JsonFormatter())
    root = logging.getLogger(); root.handlers[:] = [h]; root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = True
