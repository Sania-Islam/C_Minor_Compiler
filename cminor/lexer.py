"""Handwritten scanner (CM-LEX-001..007). Source is decoded as latin-1 so every byte is one char."""
import re

KEYWORDS = frozenset("int void if else while for break continue return".split())
RESERVED = frozenset("""alignas alignof auto bool case char const constexpr default do double enum
extern false float goto inline long nullptr register restrict short signed sizeof static
static_assert struct switch thread_local true typedef typeof typeof_unqual union unsigned
volatile _Alignas _Alignof _Atomic _BitInt _Bool _Complex _Decimal128 _Decimal32 _Decimal64
_Generic _Imaginary _Noreturn _Static_assert _Thread_local""".split())

VALID1 = set("(){};,+-*/%<>!=")
VALID2 = {"<=", ">=", "==", "!=", "&&", "||"}
UNSUP1 = set("?:[].&|^~")
UNSUP2 = {"++", "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<", ">>", "->",
          "##", "::", "<:", ":>", "<%", "%>"}
UNSUP3 = {"<<=", ">>=", "..."}

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUM_RE = re.compile(r"[0-9][0-9A-Za-z_.]*")
EXP_RE = re.compile(r"[+-][0-9][0-9A-Za-z_.]*")
DEC_RE = re.compile(r"(0|[1-9][0-9]*)\Z")
ALLDIG_RE = re.compile(r"[0-9]+\Z")
FLOAT_RE = re.compile(r"([0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)([eE][+-]?[0-9]+)?[fFlL]?\Z")
SUFFIX_RE = re.compile(r"[0-9]+[uUlL]+\Z")
INT_MAX = 2147483647


class Token:
    __slots__ = ("kind", "text", "value", "line", "col", "end_col")

    def __init__(self, kind, text, value, line, col):
        self.kind, self.text, self.value = kind, text, value
        self.line, self.col, self.end_col = line, col, col + len(text)


def tokenize(src, diags):
    toks = []
    n, i, line, ls, at_ls = len(src), 0, 1, 0, True
    err = diags.error
    while i < n:
        c = src[i]
        if c == "\n":
            i += 1; line += 1; ls = i; at_ls = True
            continue
        if c == "\r":
            if src.startswith("\n", i + 1):
                i += 2; line += 1; ls = i; at_ls = True
            else:
                err("LEXICAL_ERROR", "bare-cr", "carriage return not followed by line feed", line, i - ls + 1)
                i += 1
            continue
        if c in " \t\v\f":
            i += 1
            continue
        if c == "/" and src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "/" and src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                err("LEXICAL_ERROR", "unterminated-comment", "unterminated /* comment", line, i - ls + 1)
                i = n
                break
            nl = src.count("\n", i, j + 2)
            if nl:
                line += nl
                ls = src.rfind("\n", i, j + 2) + 1
            i = j + 2
            continue

        col = i - ls + 1
        dir_pos, at_ls = at_ls, False

        if c == "#" or (c == "%" and src.startswith("%:", i)):
            if dir_pos:
                err("UNSUPPORTED_PREPROCESSING_DIRECTIVE", "preprocessing-directive",
                    "preprocessing directives are not supported by C Minor (no preprocessor is run)", line, col)
                j = src.find("\n", i)
                i = n if j < 0 else j
            else:
                err("LEXICAL_ERROR", "stray-hash", f"stray '{src[i:i+2] if c == '%' else '#'}' outside a directive position", line, col)
                i += 2 if c == "%" else 1
            continue
        if c == "\\":
            if src.startswith("\n", i + 1) or src.startswith("\r\n", i + 1):
                err("UNSUPPORTED_LINE_SPLICING", "line-splicing", "backslash-newline line splicing is not supported", line, col)
            else:
                err("LEXICAL_ERROR", "unknown-char", "unexpected character '\\'", line, col)
            i += 1
            continue
        if c.isascii() and (c.isalpha() or c == "_"):
            m = IDENT_RE.match(src, i)
            text = m.group()
            if text in KEYWORDS:
                toks.append(Token(text, text, None, line, col))
            elif text in RESERVED:
                err("UNSUPPORTED_FEATURE", "reserved-word", f"'{text}' is a C23 reserved word outside C Minor", line, col)
            else:
                toks.append(Token("IDENT", text, text, line, col))
            i = m.end()
            continue
        if "0" <= c <= "9":
            m = NUM_RE.match(src, i)
            j, text = m.end(), m.group()
            if text[-1] in "eE" and not text[:2] in ("0x", "0X") and j < n and src[j] in "+-":
                m2 = EXP_RE.match(src, j)
                if m2:
                    j, text = m2.end(), src[i:m2.end()]
            if DEC_RE.match(text):
                v = int(text)
                if v > INT_MAX:
                    err("UNSUPPORTED_FEATURE", "literal-range", f"integer literal {text} exceeds 2147483647", line, col)
                else:
                    toks.append(Token("INT", text, v, line, col))
            elif ALLDIG_RE.match(text):
                err("UNSUPPORTED_FEATURE", "leading-zero-literal", f"literal '{text}': octal/leading-zero literals are not supported", line, col)
            elif text[:2] in ("0x", "0X", "0b", "0B") or SUFFIX_RE.match(text) or FLOAT_RE.match(text):
                err("UNSUPPORTED_FEATURE", "unsupported-literal", f"literal '{text}' is outside C Minor (only decimal ints)", line, col)
            else:
                err("LEXICAL_ERROR", "malformed-literal", f"malformed numeric literal '{text}'", line, col)
            i = j
            continue
        if c == '"' or c == "'":
            j = i + 1
            closed = False
            while j < n and src[j] != "\n":
                if src[j] == "\\" and j + 1 < n and src[j + 1] != "\n":
                    j += 2
                    continue
                if src[j] == c:
                    closed = True
                    j += 1
                    break
                j += 1
            if closed:
                err("UNSUPPORTED_FEATURE", "string-or-char-literal", "string and character literals are outside C Minor", line, col)
            else:
                err("LEXICAL_ERROR", "unterminated-literal", "unterminated string or character literal", line, col)
            i = j
            continue

        s3, s2 = src[i:i + 3], src[i:i + 2]
        if s3 in UNSUP3:
            err("UNSUPPORTED_FEATURE", "unsupported-operator", f"operator '{s3}' is not part of C Minor", line, col); i += 3
        elif s2 in VALID2:
            toks.append(Token(s2, s2, None, line, col)); i += 2
        elif s2 in UNSUP2:
            err("UNSUPPORTED_FEATURE", "unsupported-operator", f"operator '{s2}' is not part of C Minor", line, col); i += 2
        elif c in VALID1:
            toks.append(Token(c, c, None, line, col)); i += 1
        elif c in UNSUP1:
            err("UNSUPPORTED_FEATURE", "unsupported-operator", f"operator or punctuator '{c}' is not part of C Minor", line, col); i += 1
        elif ord(c) > 127:
            err("LEXICAL_ERROR", "non-ascii", f"unsupported non-ASCII byte 0x{ord(c):02X}", line, col); i += 1
        else:
            err("LEXICAL_ERROR", "unknown-char", f"unexpected character {c!r}", line, col); i += 1

    toks.append(Token("EOF", "", None, line, i - ls + 1))
    return toks


def dump_tokens(toks, path):
    out = []
    for t in toks:
        if t.kind == "INT":
            cat = "INT_LIT"
        elif t.kind in ("IDENT", "EOF"):
            cat = t.kind
        else:
            cat = "KEYWORD" if t.kind in KEYWORDS else "PUNCT"
        out.append(f"{path}:{t.line}:{t.col}\t{cat}\t{t.text!r}")
    return "\n".join(out)
