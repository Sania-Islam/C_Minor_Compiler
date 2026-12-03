"""Semantic analysis: scopes, symbols, types, calls, returns, control flow (CM-SEM-001..007)."""
from .nodes import (FuncDecl, FuncDef, Block, VarDecl, ExprStmt, If, While, For, Break, Continue,
                    Return, IntLit, Var, Call, Unary, Binary, Assign, Paren)


class Symbol:
    def __init__(self, kind, name, ty, pos, scope):
        self.kind, self.name, self.ty, self.pos, self.scope = kind, name, ty, pos, scope
        self.nparams, self.defined, self.def_pos, self.ir_name = 0, False, None, None


class Scope:
    def __init__(self, sid, kind, label, parent):
        self.id, self.kind, self.label, self.parent = sid, kind, label, parent
        self.syms, self.names = [], {}


def unwrap(e):
    while isinstance(e, Paren):
        e = e.expr
    return e


class Sema:
    def __init__(self, prog, diags):
        self.prog, self.d = prog, diags
        self.scopes = []
        self.cur = None
        self.push("file", "")
        self.funcs = {}
        self.resolutions = []
        self.cur_func, self.loop, self.counter = None, 0, 0

    # ---- helpers -------------------------------------------------------
    def err(self, cat, code, msg, pos, related=None):
        rel = (related[0][0], related[0][1], related[1]) if related else None
        self.d.error(cat, code, msg, pos[0], pos[1], rel)

    def push(self, kind, label):
        sc = Scope(len(self.scopes), kind, label, self.cur.id if self.cur else None)
        self.scopes.append(sc)
        self.cur = sc
        return sc

    def pop(self):
        self.cur = self.scopes[self.cur.parent]

    def lookup(self, name):
        s = self.cur
        while s is not None:
            if name in s.names:
                return s.names[name]
            s = self.scopes[s.parent] if s.parent is not None else None
        return None

    def declare_var(self, name, kind, pos):
        prior = self.cur.names.get(name)
        sym = Symbol(kind, name, "int", pos, self.cur.id)
        self.counter += 1
        sym.ir_name = f"{name}.{self.counter}"
        if prior:
            self.err("NAME_ERROR", "redeclaration", f"redeclaration of '{name}' in the same scope", pos,
                     (prior.pos, f"previous declaration of '{name}' is here"))
        else:
            self.cur.names[name] = sym
            self.cur.syms.append(sym)
        return sym

    # ---- file level ----------------------------------------------------
    def analyze(self):
        for f in self.prog.funcs:
            self.declare_func(f)
            if isinstance(f, FuncDef):
                self.check_function(f)
        for sym in self.funcs.values():
            if not sym.defined:
                self.err("NAME_ERROR", "undefined-function",
                         f"function '{sym.name}' is declared but never defined", sym.pos)
        main = self.funcs.get("main")
        if main is None or not main.defined:
            self.err("NAME_ERROR", "missing-main", "missing definition of 'int main(void)'", (1, 1))
        elif main.ty != "int" or main.nparams != 0:
            self.err("TYPE_ERROR", "bad-main", "main must be declared exactly as 'int main(void)'", main.def_pos or main.pos)

    def declare_func(self, f):
        is_def = isinstance(f, FuncDef)
        if len(f.params) > 6:
            self.err("UNSUPPORTED_FEATURE", "too-many-params",
                     f"function '{f.name}' has {len(f.params)} parameters; C Minor allows at most 6", f.name_pos)
        seen = {}
        for p in f.params:
            if p.name:
                if p.name in seen:
                    self.err("NAME_ERROR", "redeclaration", f"duplicate parameter '{p.name}'", p.pos,
                             (seen[p.name], "previous parameter is here"))
                seen[p.name] = p.pos
        sym = self.funcs.get(f.name)
        if sym is None:
            sym = Symbol("func", f.name, f.ret, f.name_pos, 0)
            sym.nparams = len(f.params)
            self.funcs[f.name] = sym
            self.scopes[0].names[f.name] = sym
            self.scopes[0].syms.append(sym)
        elif sym.ty != f.ret or sym.nparams != len(f.params):
            self.err("TYPE_ERROR", "conflicting-declaration", f"conflicting declaration of function '{f.name}'",
                     f.name_pos, (sym.pos, "previous declaration is here"))
        if is_def:
            if sym.defined:
                self.err("NAME_ERROR", "redefinition", f"redefinition of function '{f.name}'", f.name_pos,
                         (sym.def_pos, "previous definition is here"))
            else:
                sym.defined, sym.def_pos = True, f.name_pos
        f.sym = sym

    def check_function(self, f):
        self.cur_func, self.counter, self.loop = f, 0, 0
        self.push("function", f.name)
        for p in f.params:
            p.sym = self.declare_var(p.name, "param", p.pos)
        self.block(f.body, new_scope=False)       # body shares the parameter scope (as in C)
        if f.ret == "int":
            items = f.body.items
            if not (items and isinstance(items[-1], Return) and items[-1].expr is not None):
                self.err("RETURN_ERROR", "missing-final-return",
                         f"int function '{f.name}' must end with an explicit 'return <expr>;' (course rule)",
                         f.body.end_pos)
        self.pop()
        self.cur_func = None

    # ---- statements ----------------------------------------------------
    def block(self, b, new_scope=True):
        if new_scope:
            self.push("block", "")
        for it in b.items:
            self.stmt(it)
        if new_scope:
            self.pop()

    def need_int(self, e, what):
        if e.ty == "void":
            self.err("TYPE_ERROR", "void-value", f"void value used as {what}", e.span[:2])
        return e.ty != "void"

    def stmt(self, s):
        if isinstance(s, Block):
            self.block(s)
        elif isinstance(s, VarDecl):
            s.sym = self.declare_var(s.name, "var", s.name_pos)   # in scope in its own initializer, as in C
            if s.init is not None:
                self.expr(s.init)
                self.need_int(s.init, "an initializer")
        elif isinstance(s, ExprStmt):
            if s.expr is not None:
                self.expr(s.expr)
        elif isinstance(s, If):
            self.expr(s.cond); self.need_int(s.cond, "a condition")
            self.stmt(s.then)
            if s.els is not None:
                self.stmt(s.els)
        elif isinstance(s, While):
            self.expr(s.cond); self.need_int(s.cond, "a condition")
            self.loop += 1; self.stmt(s.body); self.loop -= 1
        elif isinstance(s, For):
            self.push("for", "")
            if isinstance(s.init, VarDecl):
                self.stmt(s.init)
            elif s.init is not None:
                self.expr(s.init)
            if s.cond is not None:
                self.expr(s.cond); self.need_int(s.cond, "a condition")
            if s.update is not None:
                self.expr(s.update)
            self.loop += 1; self.stmt(s.body); self.loop -= 1
            self.pop()
        elif isinstance(s, (Break, Continue)):
            if self.loop == 0:
                kw = "break" if isinstance(s, Break) else "continue"
                self.err("CONTROL_FLOW_ERROR", f"{kw}-outside-loop", f"'{kw}' outside of a loop", s.span[:2])
        elif isinstance(s, Return):
            f = self.cur_func
            if s.expr is not None:
                self.expr(s.expr)
            if f.ret == "void":
                if s.expr is not None:
                    self.err("RETURN_ERROR", "void-return-value", f"void function '{f.name}' cannot return a value", s.span[:2])
            elif s.expr is None:
                self.err("RETURN_ERROR", "missing-return-value", f"int function '{f.name}' must return a value", s.span[:2])
            else:
                self.need_int(s.expr, "a return value")

    # ---- expressions ---------------------------------------------------
    def expr(self, e, target=False):
        e.ty, e.lvalue = "int", False
        if isinstance(e, IntLit):
            pass
        elif isinstance(e, Var):
            sym = self.lookup(e.name)
            if sym is None:
                self.err("NAME_ERROR", "undeclared", f"use of undeclared identifier '{e.name}'", e.name_pos)
                e.ty = "error"
            else:
                e.sym = sym
                self.resolutions.append((e.name_pos[0], e.name_pos[1], e.name, sym))
                if sym.kind == "func":
                    msg = (f"cannot assign to function '{e.name}'" if target
                           else f"function '{e.name}' used as a value")
                    self.err("TYPE_ERROR", "function-as-value", msg, e.name_pos, (sym.pos, "function declared here"))
                    e.ty = "error"
                else:
                    e.lvalue = True
        elif isinstance(e, Paren):
            self.expr(e.expr, target)
            e.ty, e.lvalue = e.expr.ty, e.expr.lvalue
        elif isinstance(e, Call):
            self.call(e)
        elif isinstance(e, Unary):
            self.expr(e.operand)
            self.need_int(e.operand, f"operand of '{e.op}'")
        elif isinstance(e, Binary):
            self.expr(e.left); self.expr(e.right)
            self.need_int(e.left, f"left operand of '{e.op}'")
            self.need_int(e.right, f"right operand of '{e.op}'")
        elif isinstance(e, Assign):
            self.expr(e.target, target=True)
            inner = unwrap(e.target)
            if not isinstance(inner, Var):
                self.err("TYPE_ERROR", "not-lvalue", "left operand of '=' is not a modifiable lvalue", e.target.span[:2])
            self.expr(e.value)
            self.need_int(e.value, "an assigned value")

    def call(self, e):
        sym = self.lookup(e.name)
        for a in e.args:
            self.expr(a)
        for a in e.args:
            self.need_int(a, "a call argument")
        if sym is None:
            self.err("NAME_ERROR", "undeclared-function",
                     f"call to undeclared function '{e.name}'; define or declare it earlier", e.name_pos)
            e.ty = "error"
            return
        e.sym = sym
        self.resolutions.append((e.name_pos[0], e.name_pos[1], e.name, sym))
        if sym.kind != "func":
            self.err("CALL_ERROR", "not-a-function", f"'{e.name}' is not a function", e.name_pos,
                     (sym.pos, f"'{e.name}' declared here"))
            e.ty = "error"
        else:
            if len(e.args) != sym.nparams:
                self.err("CALL_ERROR", "arg-count",
                         f"function '{e.name}' expects {sym.nparams} argument(s) but {len(e.args)} given",
                         e.name_pos, (sym.pos, f"'{e.name}' declared here"))
            e.ty = sym.ty

    # ---- dump ----------------------------------------------------------
    @staticmethod
    def describe(s):
        if s.kind == "func":
            sig = "void" if s.nparams == 0 else ", ".join(["int"] * s.nparams)
            d = f"{s.def_pos[0]}:{s.def_pos[1]}" if s.def_pos else "-"
            return f"func {s.name} : {s.ty}({sig}) declared {s.pos[0]}:{s.pos[1]} defined {d}"
        return f"{s.kind} {s.name} : int at {s.pos[0]}:{s.pos[1]} ir={s.ir_name}"

    def dump_symbols(self):
        out = []
        for sc in self.scopes:
            par = "-" if sc.parent is None else sc.parent
            out.append(f"scope {sc.id} {sc.kind}{(' ' + sc.label) if sc.label else ''} parent={par}")
            out.extend("  " + self.describe(s) for s in sc.syms)
        out.append("resolutions:")
        for line, col, name, s in self.resolutions:
            out.append(f"  {line}:{col} {name} -> {s.kind} {s.name} (scope {s.scope}, declared {s.pos[0]}:{s.pos[1]})")
        return "\n".join(out)
