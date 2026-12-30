"""The log of a server that many people use (D24): which tool ran, how it ended and how long
it took, without what was asked.

``Server.call_tool`` reports every call with ``log_call``; on one person's computer that is
only a DEBUG line. ``keep_questions_out_of_the_log`` (``--http``) shows those lines and takes
the arguments out of the others: the HTTP client's line with each address, the SDK's line
with the text of an error, and the subject and the details in our own.
"""

import logging

from deweloperuch_mcp.consumers.mcp.support.calls import LOGGER_NAME
from deweloperuch_mcp.models.errors import DeweloperuchError, ServiceBlockedError

CALLS_LOGGER_NAME = "deweloperuch_mcp.mcp_calls"

TALKATIVE_LOGGERS = ("httpx", "mcp.server.mcpserver.server")
"""Their INFO lines repeat what was asked; the SDK reports a crash as an ERROR."""

_calls = logging.getLogger(CALLS_LOGGER_NAME)


def log_call(tool: str | None, outcome: str, seconds: float) -> None:
    """One line of a call; ``tool`` is ``None`` for a name the server does not have (the
    caller's own text)."""
    _calls.debug("%s: %s, %.1f s", tool or "(nieznane narzędzie)", outcome, seconds)


class WithoutQuestions(logging.Filter):
    """Leaves of a ``DeweloperuchError`` its type, and of a STOP also its message: that
    names only the reason (D12), and a person needs it."""

    def filter(self, record: logging.LogRecord) -> bool:
        given = record.args if isinstance(record.args, tuple) else ()
        error = next((arg for arg in given if isinstance(arg, DeweloperuchError)), None)
        if error is not None:
            name = type(error).__name__
            stop = isinstance(error, ServiceBlockedError)
            record.msg, record.args = (f"{name}: %s", (str(error),)) if stop else (name, ())
        return True


_FILTER = WithoutQuestions()


def keep_questions_out_of_the_log() -> None:
    """For the life of the process. A crash still logs its traceback."""
    _calls.setLevel(logging.DEBUG)
    logging.getLogger(LOGGER_NAME).addFilter(_FILTER)
    for name in TALKATIVE_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
