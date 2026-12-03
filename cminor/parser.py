"""Handwritten recursive-descent parser for Appendix A (CM-SYN-001..005)."""
from .diagnostics import CompilerAbort
from .nodes import (Program, FuncDecl, FuncDef, Param, Block, VarDecl, ExprStmt, If, While,
                    For, Break, Continue, Return, IntLit, Var, Call, Unary, Binary, Assign, Paren)

MAX_NEST = 200          # documented implementation limit (>= 16 required)
LEVELS = [{"||"}, {"&&"}, {"==", "!="}, {"<", "<=", ">", ">="}, {"+", "-"}, {"*", "/", "%"}]


class ParseError(Exception):
    pass


def describe(t):
    return "end of file" if t.kind == "EOF" else f"'{t.text}'"


def join(a, b):
    return (a[0], a[1], b[2], b[3])


class Parser:
    def __init__(self, toks, diags):
        self.toks, self.d = toks, diags
        self.i, self.depth = 0, 0
        self.last = toks[0]

    # ---- token helpers -------------------------------------------------
    @property
    def tok(self):
        return self.toks[self.i]

    def peek(self, k=1):
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def advance(self):
        t = self.toks[self.i]
        if t.kind != "EOF":
            self.i += 1
        self.last = t
        return t

    def span_from(self, start):
        return (start.line, start.col, self.last.line, self.last.end_col)

    def fail(self, tok, msg, cat="SYNTAX_ERROR", code="unexpected-token", at=None):
        line, col = at if at else (tok.line, tok.col)
        self.d.error(cat, code, msg, line, col)
        raise ParseError()

    def expect(self, kind, what=None):
        if self.tok.kind == kind:
            return self.advance()
        what = what or f"'{kind}'"
        at = (self.last.line, self.last.end_col) if kind == ";" and self.i > 0 else None
        self.fail(self.tok, f"expected {what} but found {describe(self.tok)}", at=at)

    def enter(self, tok):
        self.depth += 1
        if self.depth > MAX_NEST:
            self.d.error("LIMIT_ERROR", "nesting-too-deep",
                         f"nesting deeper than {MAX_NEST} levels", tok.line, tok.col)
            raise CompilerAbort()

    # ---- recovery ------------------------------------------------------
    def sync_external(self):
        depth = 0
        while self.tok.kind != "EOF":
            k = self.advance().kind
            if k == "{":
                depth += 1
            elif k == "}":
                depth -= 1
                if depth <= 0:
                    return
            elif k == ";" and depth == 0:
                return

    def sync_block(self):
        depth = 0
        while self.tok.kind != "EOF":
            k = self.tok.kind
            if k == "}":
                if depth == 0:
                    return
                depth -= 1
                self.advance()
            elif k == "{":
                depth += 1
                self.advance()
            elif k == ";" and depth == 0:
                self.advance()
                return
            else:
                self.advance()

    # ---- declarations --------------------------------------------------
    def program(self):
        funcs = []
        start = self.tok
        while self.tok.kind != "EOF":
            try:
                funcs.append(self.external())
            except ParseError:
                self.sync_external()
        return Program((start.line, start.col, self.tok.line, self.tok.col), funcs=funcs)

    def ident_after_type(self, what):
        if self.tok.kind == "*":
            self.fail(self.tok, "pointer declarators are outside C Minor", "UNSUPPORTED_FEATURE", "pointer")
        if self.tok.kind != "IDENT":
            self.fail(self.tok, f"expected {what} but found {describe(self.tok)}")
        return self.advance()

    def external(self):
        start = self.tok
        if start.kind not in ("int", "void"):
            self.fail(start, f"expected 'int' or 'void' to start a function declaration or definition, found {describe(start)}")
        ret = self.advance().kind
        name = self.ident_after_type("function name")
        if self.tok.kind != "(":
            if self.tok.kind in (";", "=", ","):
                self.fail(name, f"global object '{name.text}': global variables are outside C Minor",
                          "UNSUPPORTED_FEATURE", "global-object")
            self.fail(self.tok, f"expected '(' after function name but found {describe(self.tok)}")
        self.advance()
        params = []
        if self.tok.kind == "void" and self.peek().kind == ")":
            self.advance()
        elif self.tok.kind == ")":
            self.fail(self.tok, "empty parameter list is not allowed; write (void)")
        else:
            while True:
                if self.tok.kind != "int":
                    if self.tok.kind == "void":
                        self.fail(self.tok, "'void' may only appear as the sole parameter list (void)")
                    self.fail(self.tok, f"expected parameter type 'int' but found {describe(self.tok)}")
                pt = self.advance()
                pname = None
                if self.tok.kind == "IDENT":
                    pname = self.advance()
                elif self.tok.kind == "*":
                    self.fail(self.tok, "pointer declarators are outside C Minor", "UNSUPPORTED_FEATURE", "pointer")
                p = Param(self.span_from(pt), name=pname.text if pname else None)
                p.pos = (pname or pt).line, (pname or pt).col
                params.append(p)
                if self.tok.kind == ",":
                    self.advance()
                    continue
                break
        self.expect(")")
        if self.tok.kind == ";":
            self.advance()
            f = FuncDecl(self.span_from(start), ret=ret, name=name.text, params=params)
        elif self.tok.kind == "{":
            for p in params:
                if p.name is None:
                    self.d.error("SYNTAX_ERROR", "unnamed-parameter",
                                 "parameter name omitted in function definition", p.pos[0], p.pos[1])
                    raise ParseError()
            body = self.block()
            f = FuncDef(self.span_from(start), ret=ret, name=name.text, params=params, body=body)
        else:
            self.fail(self.tok, f"expected ';' or function body but found {describe(self.tok)}")
        f.name_pos = (name.line, name.col)
        return f

    def local_decl(self):
        start = self.advance()  # int
        name = self.ident_after_type("variable name")
        init = None
        if self.tok.kind == "=":
            self.advance()
            init = self.assignment()
        if self.tok.kind == ",":
            self.fail(self.tok, "a declaration declares exactly one name; split it into separate declarations")
        self.expect(";")
        d = VarDecl(self.span_from(start), name=name.text, init=init)
        d.name_pos = (name.line, name.col)
        return d

    # ---- statements ----------------------------------------------------
    def block(self):
        lb = self.expect("{")
        self.enter(lb)
        try:
            items = []
            while self.tok.kind not in ("}", "EOF"):
                try:
                    items.append(self.block_item())
                except ParseError:
                    self.sync_block()
            if self.tok.kind == "EOF":
                self.fail(self.tok, f"expected '}}' to close block opened at line {lb.line}, found end of file")
            rb = self.advance()
            b = Block(self.span_from(lb), items=items)
            b.end_pos = (rb.line, rb.col)
            return b
        finally:
            self.depth -= 1

    def block_item(self):
        if self.tok.kind == "int":
            return self.local_decl()
        if self.tok.kind == "void":
            self.fail(self.tok, "'void' cannot be used to declare an object")
        return self.statement()

    def statement(self):
        t = self.tok
        self.enter(t)
        try:
            return self._statement(t)
        finally:
            self.depth -= 1

    def _statement(self, t):
        k = t.kind
        if k == "{":
            return self.block()
        if k == "int":
            self.fail(t, "a declaration is not allowed here; wrap it in a block { ... }",
                      code="declaration-not-statement")
        if k == ";":
            self.advance()
            return ExprStmt(self.span_from(t), expr=None)
        if k == "if":
            self.advance(); self.expect("(")
            cond = self.assignment(); self.expect(")")
            then = self.statement()
            els = None
            if self.tok.kind == "else":     # greedy: binds to the nearest if
                self.advance()
                els = self.statement()
            return If(self.span_from(t), cond=cond, then=then, els=els)
        if k == "while":
            self.advance(); self.expect("(")
            cond = self.assignment(); self.expect(")")
            return While(self.span_from(t), cond=cond, body=self.statement())
        if k == "for":
            return self.for_stmt()
        if k == "break" or k == "continue":
            self.advance(); self.expect(";")
            return (Break if k == "break" else Continue)(self.span_from(t))
        if k == "return":
            self.advance()
            e = None if self.tok.kind == ";" else self.assignment()
            self.expect(";")
            return Return(self.span_from(t), expr=e)
        e = self.assignment()
        self.expect(";")
        return ExprStmt(self.span_from(t), expr=e)

    def for_stmt(self):
        t = self.advance()
        self.expect("(")
        if self.tok.kind == "int":
            init = self.local_decl()
        elif self.tok.kind == ";":
            init = None
            self.advance()
        else:
            init = self.assignment()
            self.expect(";")
        cond = None if self.tok.kind == ";" else self.assignment()
        self.expect(";")
        update = None if self.tok.kind == ")" else self.assignment()
        self.expect(")")
        body = self.statement()
        return For(self.span_from(t), init=init, cond=cond, update=update, body=body)

    # ---- expressions ---------------------------------------------------
    def assignment(self):
        t = self.tok
        self.enter(t)
        try:
            left = self.binary(0)
            if self.tok.kind == "=":
                op = self.advance()
                right = self.assignment()
                n = Assign(join(left.span, right.span), target=left, value=right)
                n.op_pos = (op.line, op.col)
                return n
            return left
        finally:
            self.depth -= 1

    def binary(self, level):
        if level == len(LEVELS):
            return self.unary()
        ops = LEVELS[level]
        left = self.binary(level + 1)
        while self.tok.kind in ops:
            op = self.advance()
            right = self.binary(level + 1)
            n = Binary(join(left.span, right.span), op=op.kind, left=left, right=right)
            n.op_pos = (op.line, op.col)
            left = n
        return left

    def unary(self):
        t = self.tok
        if t.kind in ("+", "-", "!"):
            self.enter(t)
            try:
                self.advance()
                operand = self.unary()
                n = Unary(self.span_from(t), op=t.kind, operand=operand)
                n.op_pos = (t.line, t.col)
                return n
            finally:
                self.depth -= 1
        return self.primary()

    def primary(self):
        t = self.tok
        if t.kind == "INT":
            self.advance()
            return IntLit(self.span_from(t), value=t.value)
        if t.kind == "IDENT":
            self.advance()
            if self.tok.kind == "(":
                self.advance()
                args = []
                if self.tok.kind != ")":
                    args.append(self.assignment())
                    while self.tok.kind == ",":
                        self.advance()
                        args.append(self.assignment())
                self.expect(")")
                n = Call(self.span_from(t), name=t.text, args=args)
            else:
                n = Var(self.span_from(t), name=t.text)
            n.name_pos = (t.line, t.col)
            return n
        if t.kind == "(":
            self.advance()
            e = self.assignment()
            self.expect(")")
            return Paren(self.span_from(t), expr=e)
        self.fail(t, f"expected expression but found {describe(t)}")


def parse(toks, diags):
    return Parser(toks, diags).program()
