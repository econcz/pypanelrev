class PanelRevError(Exception):
    """
    Exception class for panelrev-related errors.

    Represents failures of the reversal of time series and panels and of
    the optional estimation. Supports structured messaging and an optional
    error code.

    Parameters
    ----------
    message : str, optional
        Description of the error. Defaults to a generic message.

    code : int or str, optional
        Optional error code or identifier for downstream handling.

    Usage
    -----
    raise PanelRevError("the prefix produces duplicated names", code=198)
    """
    def __init__(self, message: str              = "An error occurred in "
                                                   "panelrev",
                 code:          int | str | None = None):
        self.message = message
        self.code    = code
        full_message = f"{message} (Code: {code})" if code is not None         \
                                                   else message
        super().__init__(full_message)

    def __str__(self) -> str:
        return self.message if self.code is None                               \
                            else f"{self.message} [Code: {self.code}]"

    def as_dict(self) -> dict:
        return {"error": self.message, "code": self.code}
