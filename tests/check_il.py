"""Structural sanity checker for emitted LLVM IR / QBE IL (a stand-in when llc/qbe are not installed).
Checks: every block ends in exactly one terminator, nothing follows it, branch targets exist,
SSA temps (%tN, %lN, %cN) are defined once and before use in layout order, no use of undefined names."""
import re


def check(text, backend):
    errs = []
    funcs = re.split(r"\n(?=define |export function )", text)
    for fn in funcs:
        if not (fn.startswith("define") or fn.startswith("export function")):
            continue
        lines = [l for l in fn.splitlines()[1:] if l.strip() and l.strip() != "}"]
        blocks, cur, labels = [], None, set()
        for l in lines:
            s = l.strip()
            if backend == "qbe" and s.startswith("@"):
                cur = [s[1:], []]; blocks.append(cur); labels.add(s[1:])
            elif backend == "llvm" and re.match(r"^[A-Za-z_.][\w.]*:$", s):
                cur = [s[:-1], []]; blocks.append(cur); labels.add(s[:-1])
            else:
                if cur is None: errs.append("instruction before first label"); continue
                cur[1].append(s)
        term = ("jmp", "jnz", "ret") if backend == "qbe" else ("br ", "ret ")
        defined = set(re.findall(r"%([\w.]+)", fn.splitlines()[0]))
        defs_seen = set()
        for name, ins in blocks:
            if not ins: errs.append(f"empty block {name}"); continue
            for k, i in enumerate(ins):
                is_t = i.startswith(term)
                if is_t and k != len(ins) - 1: errs.append(f"code after terminator in {name}")
                if k == len(ins) - 1 and not is_t: errs.append(f"block {name} lacks terminator")
                m = re.match(r"%([\w.]+) =", i)
                body = re.sub(r"label %[\w.]+", "", i.split("=", 1)[1] if m else i)
                uses = re.findall(r"%([\w.]+)", body)
                for u in uses:
                    if u not in defined and u not in defs_seen: errs.append(f"use before def: %{u} in {name}: {i}")
                if m:
                    if m.group(1) in defs_seen: errs.append(f"redefined %{m.group(1)}")
                    defs_seen.add(m.group(1)); defined.add(m.group(1))
                for t in re.findall(r"(?:label %|@)([\w.]+)", i if is_t else ""):
                    if t not in labels and not any(t == b[0] for b in blocks): errs.append(f"undefined label {t}")
    return errs
