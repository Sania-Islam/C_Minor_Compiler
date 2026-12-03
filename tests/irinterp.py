"""Tiny interpreter for the student IR: lets execution semantics be tested without a native backend."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cminor.diagnostics import DiagnosticBag
from cminor.lexer import tokenize
from cminor.parser import parse
from cminor.sema import Sema
from cminor.ir import lower, Const, Temp, Var, Copy, Bin, Un, Label, Jmp, Br, CallI, Ret


def w32(x):
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x & 0x80000000 else x


def compile_to_ir(src, path="<test>"):
    d = DiagnosticBag(path)
    toks = tokenize(src, d)
    if d.has_errors:
        return None, d
    prog = parse(toks, d)
    if d.has_errors:
        return None, d
    Sema(prog, d).analyze()
    if d.has_errors:
        return None, d
    return lower(prog), d


def run(funcs, entry="main"):
    fm = {f.name: f for f in funcs}

    def call(f, args):
        vars_ = dict(zip(f.params, args))
        temps = {}
        labels = {i.name: k for k, i in enumerate(f.code) if isinstance(i, Label)}

        def val(o):
            if isinstance(o, Const): return o.v
            if isinstance(o, Temp): return temps[o.n]
            return vars_[o.name]
        pc = 0
        while pc < len(f.code):
            i = f.code[pc]; pc += 1
            if isinstance(i, Copy):
                v = val(i.src)
                if isinstance(i.dst, Var): vars_[i.dst.name] = v
                else: temps[i.dst.n] = v
            elif isinstance(i, Bin):
                a, b = val(i.a), val(i.b)
                if i.op in "+-*": r = {"+": a + b, "-": a - b, "*": a * b}[i.op]
                elif i.op in "/%":
                    q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
                    r = q if i.op == "/" else a - q * b
                else: r = int({"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "==": a == b, "!=": a != b}[i.op])
                temps[i.dst.n] = w32(r)
            elif isinstance(i, Un):
                a = val(i.a)
                temps[i.dst.n] = w32(-a) if i.op == "-" else int(a == 0)
            elif isinstance(i, Jmp): pc = labels[i.target]
            elif isinstance(i, Br): pc = labels[i.lt if val(i.cond) != 0 else i.lf]
            elif isinstance(i, CallI):
                r = call(fm[i.name], [val(a) for a in i.args])
                if i.dst is not None: temps[i.dst.n] = r
            elif isinstance(i, Ret): return None if i.val is None else val(i.val)
        return None
    return call(fm[entry], []) & 0xFF
