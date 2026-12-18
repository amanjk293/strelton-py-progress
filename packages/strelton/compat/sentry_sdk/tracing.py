from __future__ import annotations

from . import Span, continue_trace, start_span, start_transaction

Transaction = Span
NoOpSpan = Span

__all__ = [
    "NoOpSpan",
    "Span",
    "Transaction",
    "continue_trace",
    "start_span",
    "start_transaction",
]
