"""Diagnostics: stable categories, 1-based locations, uniform formatting (CM-DIA-001/002)."""

CATEGORIES = (
    "LEXICAL_ERROR", "SYNTAX_ERROR", "NAME_ERROR", "TYPE_ERROR", "CALL_ERROR",
    "RETURN_ERROR", "CONTROL_FLOW_ERROR", "UNSUPPORTED_FEATURE",
    "UNSUPPORTED_PREPROCESSING_DIRECTIVE", "UNSUPPORTED_LINE_SPLICING",
    "IO_ERROR", "BACKEND_ERROR", "COMMAND_ERROR", "LIMIT_ERROR",
)


class CompilerAbort(Exception):
    """Stop the current compilation immediately (error limit, nesting limit)."""


class Diagnostic:
    def __init__(self, category, code, message, path, line=0, col=0,
                 severity="error", related=None):
        self.category, self.code, self.message = category, code, message
        self.path, self.line, self.col = path, line, col
        self.severity, self.related = severity, related  # related = (line, col, text)

    def format(self):
        loc = f"{self.path}:{self.line}:{self.col}" if self.line else self.path
        s = f"{loc}: {self.severity}: {self.category}[{self.code}]: {self.message}"
        if self.related:
            rl, rc, rt = self.related
            s += f"\n{self.path}:{rl}:{rc}: note: {rt}"
        return s


class DiagnosticBag:
    MAX = 50  # bounded cascades (CM-DIA-004)

    def __init__(self, path):
        self.path = path
        self.items = []

    def error(self, category, code, message, line=0, col=0, related=None):
        if len(self.items) >= self.MAX:
            self.items.append(Diagnostic("LIMIT_ERROR", "too-many-errors",
                                         "too many errors; stopping", self.path))
            raise CompilerAbort()
        self.items.append(Diagnostic(category, code, message, self.path, line, col,
                                     related=related))

    @property
    def has_errors(self):
        return any(d.severity == "error" for d in self.items)

    def flush(self, stream):
        for d in self.items:
            stream.write(d.format() + "\n")
        self.items = []
