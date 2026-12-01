"""Public automation errors sharing the existing four-field error envelope."""

from typing import Any, Dict

from cst_solver.failures import structured_error

__all__ = ['AutomationError']


class AutomationError(Exception):
    """An analysis or workflow failure with actionable structured context.

    ``retryable`` describes whether retrying the same operation can help. It is
    not permission to submit a new native request after an uncertain outcome.
    Additional context, including ``stage`` and ``next_step``, stays in details.
    """

    def __init__(self, code: str, message: str, *, retryable: bool = False,
                 **details):
        super().__init__(message)
        self.code = code
        self.retryable = bool(retryable)
        self.details = dict(details)

    def to_dict(self) -> Dict[str, Any]:
        """Return the shared code/message/details/retryable envelope."""
        return structured_error(self.code, str(self), retryable=self.retryable,
                                **self.details)

    def as_dict(self) -> Dict[str, Any]:
        """Return the same envelope for callers using the ``as_dict`` spelling."""
        return self.to_dict()
