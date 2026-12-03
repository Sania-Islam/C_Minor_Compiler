"""Student IR: linear three-address code with labels (CM-IR-001..004).

Operands : Const(5)   Temp(t3)   Var(x.2)   (Var = named local/parameter slot; names are unique per function)
Temps are assigned exactly once. Variables are mutable. Values that must survive a later side
effect in the same expression are snapshotted into a temp (guarantees left-to-right semantics).
Short-circuit && and || become explicit branches that write a synthesized variable ('.scN').
"""
from .nodes import (FuncDef, Block, VarDecl, ExprStmt, If, While, For, Break, Continue, Return,
                    IntLit, Var as VarNode, Call, Unary, Binary, Assign, Paren)


class Const:
    def __init__(self, v): self.v = v
    def __str__(self): return str(self.v)


class Temp:
    def __init__(self, n): self.n = n
    def __str__(self): return f"t{self.n}"


class Var:
    def __init__(self, name): self.name = name
    def __str__(self): return self.name


class Copy:
    def __init__(self, dst, src): self.dst, self.src = dst, src
    def __str__(self): return f"{self.dst} = {self.src}"


class Bin:
    def __init__(self, op, dst, a, b): self.op, self.dst, self.a, self.b = op, dst, a, b
    def __str__(self): return f"{self.dst} = {self.a} {self.op} {self.b}"


class Un:
    def __init__(self, op, dst, a): self.op, self.dst, self.a = op, dst, a
    def __str__(self): return f"{self.dst} = {self.op}{self.a}"


class Label:
    def __init__(self, name): self.name = name
    def __str__(self): return f"{self.name}:"


class Jmp:
    def __init__(self, target): self.target = target
    def __str__(self): return f"goto {self.target}"


class Br:
    def __init__(self, cond, lt, lf): self.cond, self.lt, self.lf = cond, lt, lf
    def __str__(self): return f"if {self.cond} goto {self.lt} else {self.lf}"


class CallI:
    def __init__(self, dst, name, args): self.dst, self.name, self.args = dst, name, args
    def __str__(self):
        c = f"call {self.name}({', '.join(map(str, self.args))})"
        return f"{self.dst} = {c}" if self.dst is not None else c


class Ret:
    def __init__(self, val=None): self.val = val
    def __str__(self): return "return" if self.val is None else f"return {self.val}"


class Function:
    def __init__(self, name, ret, params):
        self.name, self.ret, self.params = name, ret, params
        self.locals = list(params)   # every variable slot, params first
        self.code = []


def has_assign(e):
    if isinstance(e, Assign):
        return True
    if isinstance(e, Paren):
        return has_assign(e.expr)
    if isinstance(e, Unary):
        return has_assign(e.operand)
    if isinstance(e, Binary):
        return has_assign(e.left) or has_assign(e.right)
    if isinstance(e, Call):
        return any(has_assign(a) for a in e.args)
    return False


class IRGen:
    def lower(self, prog):
        return [self.function(f) for f in prog.funcs if isinstance(f, FuncDef)]

    # ---- helpers -------------------------------------------------------
    def temp(self):
        t = Temp(self.ntemp); self.ntemp += 1
        return t

    def label(self):
        l = f"L{self.nlabel}"; self.nlabel += 1
        return l

    def emit(self, i):
        self.f.code.append(i)

    def place(self, l):
        self.emit(Label(l))

    def jump(self, l):
        if not (self.f.code and isinstance(self.f.code[-1], (Ret, Jmp, Br))):
            self.emit(Jmp(l))

    def protect(self, op, later):
        """Snapshot a variable read if a later operand may assign (left-to-right rule, CM-EXP-006)."""
        if isinstance(op, Var) and any(has_assign(e) for e in later):
            t = self.temp(); self.emit(Copy(t, op)); return t
        return op

    # ---- functions / statements ----------------------------------------
    def function(self, fd):
        self.f = Function(fd.name, fd.ret, [p.sym.ir_name for p in fd.params])
        self.ntemp = self.nlabel = self.nsynth = 0
        self.loops = []
        self.stmt(fd.body)
        c = self.f.code
        if not (c and isinstance(c[-1], (Ret, Jmp, Br))):
            self.emit(Ret(None if fd.ret == "void" else Const(0)))
        return self.f

    def stmt(self, s):
        if isinstance(s, Block):
            for it in s.items:
                self.stmt(it)
        elif isinstance(s, VarDecl):
            self.f.locals.append(s.sym.ir_name)
            if s.init is not None:
                self.emit(Copy(Var(s.sym.ir_name), self.expr(s.init)))
        elif isinstance(s, ExprStmt):
            if s.expr is not None:
                self.expr(s.expr)
        elif isinstance(s, If):
            lt, lend = self.label(), self.label()
            le = self.label() if s.els is not None else lend
            self.cond(s.cond, lt, le)
            self.place(lt); self.stmt(s.then)
            if s.els is not None:
                self.jump(lend)
                self.place(le); self.stmt(s.els)
            self.place(lend)
        elif isinstance(s, While):
            lc, lb, le = self.label(), self.label(), self.label()
            self.place(lc); self.cond(s.cond, lb, le)
            self.place(lb)
            self.loops.append((le, lc)); self.stmt(s.body); self.loops.pop()
            self.jump(lc)
            self.place(le)
        elif isinstance(s, For):
            if isinstance(s.init, VarDecl):
                self.stmt(s.init)
            elif s.init is not None:
                self.expr(s.init)
            lc, lb, lu, le = self.label(), self.label(), self.label(), self.label()
            self.place(lc)
            if s.cond is not None:
                self.cond(s.cond, lb, le)
            self.place(lb)
            self.loops.append((le, lu)); self.stmt(s.body); self.loops.pop()
            self.place(lu)
            if s.update is not None:
                self.expr(s.update)
            self.jump(lc)
            self.place(le)
        elif isinstance(s, Break):
            self.jump(self.loops[-1][0])
        elif isinstance(s, Continue):
            self.jump(self.loops[-1][1])
        elif isinstance(s, Return):
            self.emit(Ret(self.expr(s.expr) if s.expr is not None else None))

    # ---- expressions ---------------------------------------------------
    def expr(self, e):
        if isinstance(e, IntLit):
            return Const(e.value)
        if isinstance(e, VarNode):
            return Var(e.sym.ir_name)
        if isinstance(e, Paren):
            return self.expr(e.expr)
        if isinstance(e, Assign):
            v = self.expr(e.value)
            self.emit(Copy(Var(self.target(e.target).sym.ir_name), v))
            return v
        if isinstance(e, Call):
            args = []
            for i, a in enumerate(e.args):
                args.append(self.protect(self.expr(a), e.args[i + 1:]))
            dst = self.temp() if e.ty == "int" else None
            self.emit(CallI(dst, e.name, args))
            return dst
        if isinstance(e, Unary):
            a = self.expr(e.operand)
            if e.op == "+":
                return a
            t = self.temp(); self.emit(Un(e.op, t, a)); return t
        if isinstance(e, Binary):
            if e.op in ("&&", "||"):
                return self.bool_value(e)
            a = self.protect(self.expr(e.left), [e.right])
            b = self.expr(e.right)
            t = self.temp(); self.emit(Bin(e.op, t, a, b)); return t
        raise AssertionError(type(e))

    @staticmethod
    def target(e):
        while isinstance(e, Paren):
            e = e.expr
        return e

    def bool_value(self, e):
        res = f".sc{self.nsynth}"; self.nsynth += 1
        self.f.locals.append(res)
        lt, lf, lend = self.label(), self.label(), self.label()
        self.cond(e, lt, lf)
        self.place(lt); self.emit(Copy(Var(res), Const(1))); self.emit(Jmp(lend))
        self.place(lf); self.emit(Copy(Var(res), Const(0)))
        self.place(lend)
        return Var(res)

    def cond(self, e, lt, lf):
        if isinstance(e, Paren):
            return self.cond(e.expr, lt, lf)
        if isinstance(e, Unary) and e.op == "!":
            return self.cond(e.operand, lf, lt)
        if isinstance(e, Binary) and e.op in ("&&", "||"):
            mid = self.label()
            if e.op == "&&":
                self.cond(e.left, mid, lf)
            else:
                self.cond(e.left, lt, mid)
            self.place(mid)
            return self.cond(e.right, lt, lf)
        if isinstance(e, IntLit):
            return self.emit(Jmp(lt if e.value else lf))
        self.emit(Br(self.expr(e), lt, lf))


def lower(prog):
    return IRGen().lower(prog)


def dump_ir(funcs):
    out = ["# C Minor student IR (three-address code)"]
    for f in funcs:
        out.append(f"function {f.ret} {f.name}({', '.join(f.params)})")
        extra = [v for v in f.locals if v not in f.params]
        if extra:
            out.append(f"  locals {', '.join(extra)}")
        for i in f.code:
            out.append(str(i) if isinstance(i, Label) else f"    {i}")
        out.append("end")
    return "\n".join(out)
