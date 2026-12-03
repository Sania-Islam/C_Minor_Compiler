"""Student-written lowering: student IR -> LLVM IR (.ll) or QBE IL (.ssa) (CM-CG-001..003).

Variables become stack slots (LLVM alloca/load/store, QBE alloc4/loadw/storew); temps are SSA values.
"""
from .ir import Const, Temp, Var, Copy, Bin, Un, Label, Jmp, Br, CallI, Ret

ARITH = {"+": "add", "-": "sub", "*": "mul", "/": "div", "%": "rem"}
COMPARE = {"<", "<=", ">", ">=", "==", "!="}


class _Base:
    def __init__(self, f, rets):
        self.f, self.rets = f, rets
        self.lines, self.alias = [], {}
        self.k, self.terminated, self.ndead = 0, False, 0

    def new(self, prefix):
        self.k += 1
        return f"{prefix}{self.k}"

    def operand(self, o):
        if isinstance(o, Const):
            return str(o.v)
        if isinstance(o, Temp):
            return self.alias.get(o.n, f"%t{o.n}")
        return self.load(o.name)

    def instr(self, text):
        if self.terminated:                       # unreachable code after a terminator
            self.begin_block(f"dead{self.ndead}"); self.ndead += 1
        self.lines.append(self.IND + text)

    def terminate(self, text):
        self.instr(text)
        self.terminated = True

    def label(self, name):
        if not self.terminated:
            self.terminate(self.jmp_text(name))
        self.begin_block(name)

    def run(self):
        self.header()
        for ins in self.f.code:
            if isinstance(ins, Copy):
                if isinstance(ins.dst, Var):
                    self.store(ins.dst.name, self.operand(ins.src))
                else:
                    self.alias[ins.dst.n] = self.operand(ins.src)
            elif isinstance(ins, Bin):
                a, b = self.operand(ins.a), self.operand(ins.b)
                self.binop(ins.op, ins.dst, a, b)
            elif isinstance(ins, Un):
                a = self.operand(ins.a)
                self.neg(ins.dst, a) if ins.op == "-" else self.lnot(ins.dst, a)
            elif isinstance(ins, Label):
                self.label(ins.name)
            elif isinstance(ins, Jmp):
                self.terminate(self.jmp_text(ins.target))
            elif isinstance(ins, Br):
                self.branch(self.operand(ins.cond), ins.lt, ins.lf)
            elif isinstance(ins, CallI):
                args = [self.operand(a) for a in ins.args]
                self.call(ins.dst, ins.name, args)
            elif isinstance(ins, Ret):
                self.ret(None if ins.val is None else self.operand(ins.val))
        if not self.terminated:                   # defensive; lowering always ends functions with a terminator
            self.ret(None if self.f.ret == "void" else "0")
        self.lines.append("}")
        return "\n".join(self.lines)


class _LLVM(_Base):
    IND = "  "
    CMP = {"<": "slt", "<=": "sle", ">": "sgt", ">=": "sge", "==": "eq", "!=": "ne"}
    ARI = {"+": "add", "-": "sub", "*": "mul", "/": "sdiv", "%": "srem"}

    def header(self):
        f = self.f
        rt = "i32" if f.ret == "int" else "void"
        ps = ", ".join(f"i32 %a{i}" for i in range(len(f.params)))
        self.lines.append(f"define {rt} @{f.name}({ps}) {{")
        self.lines.append("entry:")
        for v in f.locals:
            self.lines.append(f"  %{v} = alloca i32, align 4")
        for i, p in enumerate(f.params):
            self.lines.append(f"  store i32 %a{i}, ptr %{p}, align 4")

    def begin_block(self, name):
        self.lines.append(f"{name}:")
        self.terminated = False

    def jmp_text(self, l): return f"br label %{l}"

    def load(self, name):
        r = "%" + self.new("l")
        self.instr(f"{r} = load i32, ptr %{name}, align 4")
        return r

    def store(self, name, val): self.instr(f"store i32 {val}, ptr %{name}, align 4")

    def binop(self, op, dst, a, b):
        if op in self.ARI:
            self.instr(f"%t{dst.n} = {self.ARI[op]} i32 {a}, {b}")
        else:
            c = "%" + self.new("c")
            self.instr(f"{c} = icmp {self.CMP[op]} i32 {a}, {b}")
            self.instr(f"%t{dst.n} = zext i1 {c} to i32")

    def neg(self, dst, a): self.instr(f"%t{dst.n} = sub i32 0, {a}")

    def lnot(self, dst, a):
        c = "%" + self.new("c")
        self.instr(f"{c} = icmp eq i32 {a}, 0")
        self.instr(f"%t{dst.n} = zext i1 {c} to i32")

    def branch(self, v, lt, lf):
        c = "%" + self.new("c")
        self.instr(f"{c} = icmp ne i32 {v}, 0")
        self.terminate(f"br i1 {c}, label %{lt}, label %{lf}")

    def call(self, dst, name, args):
        al = ", ".join(f"i32 {a}" for a in args)
        if dst is None:
            self.instr(f"call void @{name}({al})")
        else:
            self.instr(f"%t{dst.n} = call i32 @{name}({al})")

    def ret(self, v):
        self.terminate("ret void" if v is None else f"ret i32 {v}")


class _QBE(_Base):
    IND = "\t"
    CMP = {"<": "csltw", "<=": "cslew", ">": "csgtw", ">=": "csgew", "==": "ceqw", "!=": "cnew"}

    def header(self):
        f = self.f
        rt = "w " if f.ret == "int" else ""
        ps = ", ".join(f"w %a{i}" for i in range(len(f.params)))
        self.lines.append(f"export function {rt}${f.name}({ps}) {{")
        self.lines.append("@start")
        for v in f.locals:
            self.lines.append(f"\t%{v} =l alloc4 4")
        for i, p in enumerate(f.params):
            self.lines.append(f"\tstorew %a{i}, %{p}")

    def begin_block(self, name):
        self.lines.append(f"@{name}")
        self.terminated = False

    def jmp_text(self, l): return f"jmp @{l}"

    def load(self, name):
        r = "%" + self.new("l")
        self.instr(f"{r} =w loadw %{name}")
        return r

    def store(self, name, val): self.instr(f"storew {val}, %{name}")

    def binop(self, op, dst, a, b):
        ins = ARITH[op] if op in ARITH else self.CMP[op]
        self.instr(f"%t{dst.n} =w {ins} {a}, {b}")

    def neg(self, dst, a): self.instr(f"%t{dst.n} =w sub 0, {a}")
    def lnot(self, dst, a): self.instr(f"%t{dst.n} =w ceqw {a}, 0")
    def branch(self, v, lt, lf): self.terminate(f"jnz {v}, @{lt}, @{lf}")

    def call(self, dst, name, args):
        al = ", ".join(f"w {a}" for a in args)
        lhs = f"%t{dst.n} =w " if dst is not None else ""
        self.instr(f"{lhs}call ${name}({al})")

    def ret(self, v): self.terminate("ret" if v is None else f"ret {v}")


def emit_llvm(funcs):
    rets = {f.name: f.ret for f in funcs}
    parts = ["; generated by cminorcc (student IR -> LLVM IR)", 'target triple = "x86_64-pc-linux-gnu"', ""]
    parts += [_LLVM(f, rets).run() + "\n" for f in funcs]
    return "\n".join(parts)


def emit_qbe(funcs):
    rets = {f.name: f.ret for f in funcs}
    parts = ["# generated by cminorcc (student IR -> QBE IL)"]
    parts += [_QBE(f, rets).run() + "\n" for f in funcs]
    return "\n".join(parts)


EMITTERS = {"llvm": emit_llvm, "qbe": emit_qbe}
EXTENSIONS = {"llvm": ".ll", "qbe": ".ssa"}
