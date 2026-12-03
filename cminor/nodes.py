"""AST node definitions + stable AST dump (CM-SYN-002/003)."""


class Node:
    attrs = ()
    kids = ()
    ty = None          # set by semantic analysis: 'int' | 'void' | 'error'
    lvalue = False
    sym = None


def _make(name, attrs="", kids=""):
    a, k = tuple(attrs.split()), tuple(kids.split())

    def __init__(self, span, **kw):
        self.span = span
        for f in a + k:
            setattr(self, f, kw.get(f))
    return type(name, (Node,), {"attrs": a, "kids": k, "__init__": __init__})


Program = _make("Program", kids="funcs")
FuncDecl = _make("FuncDecl", attrs="ret name", kids="params")
FuncDef = _make("FuncDef", attrs="ret name", kids="params body")
Param = _make("Param", attrs="name")
Block = _make("Block", kids="items")
VarDecl = _make("VarDecl", attrs="name", kids="init")
ExprStmt = _make("ExprStmt", kids="expr")
If = _make("If", kids="cond then els")
While = _make("While", kids="cond body")
For = _make("For", kids="init cond update body")
Break = _make("Break")
Continue = _make("Continue")
Return = _make("Return", kids="expr")
IntLit = _make("IntLit", attrs="value")
Var = _make("Var", attrs="name")
Call = _make("Call", attrs="name", kids="args")
Unary = _make("Unary", attrs="op", kids="operand")
Binary = _make("Binary", attrs="op", kids="left right")
Assign = _make("Assign", kids="target value")
Paren = _make("Paren", kids="expr")


def dump_ast(root):
    lines = []

    def rec(node, depth):
        pad = "  " * depth
        parts = [type(node).__name__]
        for f in node.attrs:
            parts.append(f"{f}={getattr(node, f)!r}")
        sp = node.span
        parts.append(f"@{sp[0]}:{sp[1]}-{sp[2]}:{sp[3]}")
        if node.ty:
            parts.append(f": {node.ty}" + (" lvalue" if node.lvalue else ""))
        lines.append(pad + " ".join(parts))
        for f in node.kids:
            v = getattr(node, f)
            if v is None or v == []:
                continue
            lines.append(f"{pad}  {f}:")
            for ch in (v if isinstance(v, list) else [v]):
                rec(ch, depth + 2)
    rec(root, 0)
    return "\n".join(lines)
