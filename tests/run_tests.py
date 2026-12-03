#!/usr/bin/env python3
"""Test suite + traceability ledger generator (CM-VER-001..005, CM-NFR-003).

  python3 tests/run_tests.py            # run everything, write tests/traceability_ledger.md
Execution tests run (a) the student IR interpreter always, (b) the full toolchain
(cminorcc -> qbe/llc -> as -> link -> run) for every backend whose tool is installed.
"""
import os, random, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
CC = [sys.executable, os.path.join(ROOT, "cminorcc")]
import irinterp

POS, NEG = [], []


def pos(name, reqs, src, exit_code=0):
    POS.append((name, reqs.split(), src, exit_code))


def neg(name, reqs, src, category, loc=None):
    NEG.append((name, reqs.split(), src, category, loc))


def main_wrap(body, pre=""):
    return f"{pre}\nint main(void) {{\n{body}\n}}\n"


# ------------------------------------------------------------------ positive cases
pos("P01 appendix B.1 comments/precedence", "CM-LEX-002 CM-LEX-003 CM-EXP-002", open(os.path.join(ROOT, "samples/b1.cm")).read())
pos("P02 appendix B.2 prototype + recursion", "CM-LANG-003 CM-STM-004", open(os.path.join(ROOT, "samples/b2.cm")).read())
pos("P03 appendix B.3 loops/shadow/short-circuit", "CM-EXP-005 CM-STM-003 CM-LANG-004", open(os.path.join(ROOT, "samples/b3.cm")).read())
pos("P04 appendix B.4 void functions/args", "CM-STM-004 CM-STM-005", open(os.path.join(ROOT, "samples/b4.cm")).read())
pos("P05 exit status carries value", "CM-LANG-005 CM-VER-003", "int main(void) { return 42; }", 42)
pos("P06 precedence", "CM-EXP-002 CM-SYN-001", main_wrap("if (2+3*4 != 14) return 1; if ((2+3)*4 != 20) return 2; if (1+2<4 == 1) return 0; return 3;"))
pos("P07 left associativity", "CM-EXP-002", main_wrap("if (10-3-2 != 5) return 1; if (100/10/5 != 2) return 2; if (2*3%4 != 2) return 3; return 0;"))
pos("P08 unary operators", "CM-EXP-001 CM-EXP-003", main_wrap("if (-(-5) != 5) return 1; if (!0 != 1) return 2; if (!5 != 0) return 3; if (+3 != 3) return 4; if (!!7 != 1) return 5; if (- -1 != 1) return 6; return 0;"))
pos("P09 division truncates to zero", "CM-EXP-004", main_wrap("if (-7/2 != -3) return 1; if (-7%2 != -1) return 2; if (7%-2 != 1) return 3; if (7/-2 != -3) return 4; return 0;"))
pos("P10 comparisons yield 0/1", "CM-EXP-003", main_wrap("return (3<4)+(4<3)+(3<=3)+(3>=4)+(2==2)+(2!=2)+(5>1);", ""), 4)
pos("P11 short-circuit avoids division by zero", "CM-EXP-005", main_wrap("int z = 0; if (z && 1/z) return 1; if (!(1 || 1/z)) return 2; return 0;"))
pos("P12 assignment right assoc and value", "CM-EXP-002", main_wrap("int a; int b; int c; a = b = c = 7; if (a+b+c != 21) return 1; c = (a = 3) + 1; if (c != 4 || a != 3) return 2; return 0;"))
pos("P13 left-to-right evaluation order", "CM-EXP-006 CM-EXP-007", main_wrap("int a = 1; int r = a + (a = 5); if (r != 6) return 1; a = 1; if (f(a, a = 9) != 19) return 2; return 0;", "int f(int x, int y) { return x*10 + y; }"))
pos("P14 nested loops break/continue", "CM-STM-003", main_wrap("int n = 0; int i = 0; while (i < 10) { i = i + 1; if (i % 2) continue; for (int j = 0; j < 10; j = j + 1) { if (j == 3) break; n = n + 1; } if (i == 8) break; } return n;"), 12)
pos("P15 for with omitted parts / for continue->update", "CM-STM-002 CM-STM-003", main_wrap("int s = 0; int i = 0; for (;;) { i = i + 1; if (i > 5) break; } for (i = 0; i < 6; i = i + 1) { if (i == 2) continue; s = s + i; } return s*10 + i;"), 136)
pos("P16 mutual recursion with prototypes", "CM-STM-004 CM-LANG-003", "int odd(int n);\nint even(int n) { if (n == 0) return 1; return odd(n-1); }\nint odd(int n) { if (n == 0) return 0; return even(n-1); }\nint main(void) { if (even(10) != 1) return 1; if (odd(7) != 1) return 2; return 0; }")
pos("P17 six parameters", "CM-LANG-003 CM-STM-004", "int f(int a,int b,int c,int d,int e,int g){ return a+2*b+3*c+4*d+5*e+6*g; }\nint main(void){ return f(1,2,3,4,5,6); }", 91)
pos("P18 multiple early returns", "CM-STM-004 CM-STM-006", "int sign(int x) { if (x < 0) return -1; if (x == 0) return 0; return 1; }\nint main(void) { if (sign(-9) != -1) return 1; if (sign(0) != 0) return 2; if (sign(8) != 1) return 3; return 0; }")
pos("P19 shadowing and scopes", "CM-LANG-004 CM-SEM-001", "int f(int x) { { int x = 100; x = x + 1; } return x; }\nint main(void) { int x = 1; { int x = 2; { int x = 3; if (x != 3) return 1; } if (x != 2) return 2; } if (f(7) != 7) return 3; if (x != 1) return 4; return 0; }")
pos("P20 fibonacci", "CM-STM-004", "int fib(int n) { if (n < 2) return n; return fib(n-1) + fib(n-2); }\nint main(void) { return fib(10); }", 55)
pos("P21 void early return / fallthrough", "CM-STM-005", "void g(int x) { if (x) return; x = 1; }\nint main(void) { g(0); g(1); return 3; }", 3)
pos("P22 dangling else + empty statements", "CM-SYN-004 CM-STM-001", main_wrap("int r = 0; if (1) if (0) r = 1; else r = 2; ; ; if (r != 2) return 1; return 0;"))
pos("P23 CRLF source with comments containing # and %:", "CM-LEX-003 CM-LEX-006 CM-LEX-005", "/* multi\r\n#include <x>\r\n%:define Y */\r\n// #define Z\r\nint main(void) {\r\n int a = 1; /* # */ return a - 1;\r\n}\r\n")
pos("P24 literal boundaries", "CM-LEX-002", main_wrap("int x = 2147483647; if (x != 2147483647) return 1; int y = -2147483647; if (y + 2147483647 != 0) return 2; int z = 0; return z;"))
pos("P25 prototype with unnamed / differently named params", "CM-LANG-003 CM-SEM-002", "int add(int, int);\nint add(int p, int q);\nint main(void) { return add(2, 3); }\nint add(int a, int b) { return a + b; }", 5)
pos("P26 nested calls and discarded result", "CM-EXP-007", "int f(int x) { return x + 1; }\nint main(void) { f(1); return f(f(f(1))); }", 4)
pos("P27 assignment inside condition", "CM-EXP-001", main_wrap("int x = 5; if (x = 0) return 1; if (!(x = 3)) return 2; return x;"), 3)
pos("P28 gcd with while loop", "CM-STM-001", "int gcd(int a, int b) { while (b != 0) { int t = a % b; a = b; b = t; } return a; }\nint main(void) { return gcd(84, 36); }", 12)
pos("P29 16 nested blocks and 16 nested parens", "CM-NFR-002", main_wrap("{" * 16 + "int x = " + "(" * 16 + "7" + ")" * 16 + "; if (x != 7) return 1;" + "}" * 16 + " return 0;"))
pos("P30 parameter shadowed by inner local", "CM-SEM-002", "int f(int a) { { int a = 9; a = a + 1; } return a; }\nint main(void) { return f(4); }", 4)
pos("P31 for-declared variable scoped to loop", "CM-STM-002 CM-SEM-001", main_wrap("int i = 100; for (int i = 0; i < 3; i = i + 1) { } return i;"), 100)
pos("P32 large expression chain (>3000 tokens)", "CM-NFR-002", main_wrap("return 1" + "+1" * 1600 + ";"), (1601 & 255))
pos("P33 32 functions", "CM-NFR-002", "".join(f"int f{i}(int x) {{ return x + 1; }}\n" for i in range(31)) + "int main(void) { return f0(f1(f2(f3(f4(f5(f6(f7(f8(f9(f10(f11(f12(f13(f14(f15(f16(f17(f18(f19(f20(f21(f22(f23(f24(f25(f26(f27(f28(f29(f30(0))))))))))))))))))))))))))))))); }", 31)
pos("P34 64 locals in one block", "CM-NFR-002", main_wrap("".join(f"int v{i} = {i};" for i in range(64)) + "return v63 - v62 - 1 + v0;"))
pos("P35 deep recursion value", "CM-STM-004", "int sum(int n) { if (n == 0) return 0; return n + sum(n - 1); }\nint main(void) { return sum(100) - 5050 + 9; }", 9)
pos("P36 token boundary a/**/b and keywords-in-comment", "CM-LEX-003", "int main(void) { int/**/q = 3; /* int x = ; */ return q; }", 3)

# ------------------------------------------------------------------ negative cases
LEX, SYN, NAM, TYP, CAL, RET, CTL, UNS, PRE, SPL = ("LEXICAL_ERROR", "SYNTAX_ERROR", "NAME_ERROR", "TYPE_ERROR", "CALL_ERROR",
    "RETURN_ERROR", "CONTROL_FLOW_ERROR", "UNSUPPORTED_FEATURE", "UNSUPPORTED_PREPROCESSING_DIRECTIVE", "UNSUPPORTED_LINE_SPLICING")
M = main_wrap
neg("N01 #include at line start", "CM-LEX-005 CM-DIA-003", "#include <stdio.h>\nint main(void) { return 0; }", PRE, (1, 1))
neg("N02 %:define digraph directive", "CM-LEX-005 CM-DIA-003", "%:define X 5\nint main(void) { return 0; }", PRE, (1, 1))
neg("N03 indented #define and after comment", "CM-LEX-005", "int main(void) { return 0; }\n  /* c */ #define X 1\n", PRE, (2, 11))
neg("N04 mid-line # is lexical error", "CM-LEX-005", M("int x = 1; # return 0;"), LEX, (3, 12))
neg("N05 backslash-newline", "CM-LEX-006", "int main(void) { return \\\n0; }", SPL, (1, 25))
neg("N06 unterminated block comment", "CM-LEX-003 CM-LEX-007", "int main(void) { return 0; } /* oops", LEX, (1, 30))
neg("N07 hex literal", "CM-LEX-002", M("int x = 0x10; return 0;"), UNS)
neg("N08 literal out of range", "CM-LEX-002", M("int x = 2147483648; return 0;"), UNS)
neg("N09 leading zero literal", "CM-LEX-002", M("int x = 012; return 0;"), UNS)
neg("N10 00 literal", "CM-LEX-002", M("int x = 00; return 0;"), UNS)
neg("N11 suffix literal 4u", "CM-LEX-002", M("int x = 4u; return 0;"), UNS)
neg("N12 float literal 1.0", "CM-LEX-002", M("int x = 1.0; return 0;"), UNS)
neg("N13 x++ unsupported", "CM-LEX-004", M("int x = 2; x++; return 0;"), UNS)
neg("N14 compound assignment", "CM-LEX-004", M("int x = 2; x += 1; return 0;"), UNS)
neg("N15 shift operator", "CM-LEX-004", M("int x = 1 << 2; return 0;"), UNS)
neg("N16 conditional operator", "CM-LEX-004", M("int x = 1 ? 2 : 3; return 0;"), UNS)
neg("N17 bitwise and", "CM-LEX-004", M("int x = 1 & 2; return 0;"), UNS)
neg("N18 string literal", "CM-LEX-007", M('int x = "a"; return 0;'), UNS)
neg("N19 char literal", "CM-LEX-007", M("int x = 'a'; return 0;"), UNS)
neg("N20 unterminated string", "CM-LEX-007", M('int x = "abc; return 0;'), LEX)
neg("N21 array declaration", "CM-LANG-001", M("int x[2]; return 0;"), UNS)
neg("N22 float type", "CM-LANG-001 CM-LEX-001", M("float x; return 0;"), UNS)
neg("N23 pointer declaration", "CM-LANG-001", M("int *p; return 0;"), UNS)
neg("N24 global variable", "CM-LANG-002", "int g;\nint main(void) { return 0; }", UNS)
neg("N25 unknown character @", "CM-LEX-007", M("int x = 1 @ 2; return 0;"), LEX)
neg("N26 non-ASCII character", "CM-LEX-006", "int main(void) { return 0; } \u00e9", LEX)
neg("N27 missing semicolon", "CM-SYN-001", M("int x = 1 return 0;"), SYN)
neg("N28 missing closing brace", "CM-SYN-001", "int main(void) { return 0;", SYN)
neg("N29 empty parameter list int f()", "CM-SYN-001 CM-LANG-003", "int f() { return 0; }\nint main(void) { return 0; }", SYN)
neg("N30 declaration as if body", "CM-SYN-004", M("if (1) int x = 1; return 0;"), SYN)
neg("N31 multiple declarators", "CM-LANG-004 CM-SYN-001", M("int a, b; return 0;"), SYN)
neg("N32 unbalanced parenthesis", "CM-SYN-001", M("return (1 + 2;"), SYN)
neg("N33 do-while rejected", "CM-LEX-001", M("do { } while (0); return 0;"), UNS)
neg("N34 redeclaration same scope", "CM-SEM-002 CM-LANG-004", M("int x = 5; int x = 6; return 0;"), NAM, (3, 16))
neg("N35 parameter redeclared in body", "CM-SEM-002", "int f(int a) { int a = 1; return a; }\nint main(void) { return 0; }", NAM)
neg("N36 undeclared variable with location", "CM-SEM-001 CM-DIA-001", M("return y;"), NAM, (3, 8))
neg("N37 undeclared function", "CM-SEM-002", M("return g(1);"), NAM)
neg("N38 call before declaration", "CM-LANG-003 CM-SEM-002", "int main(void) { return f(); }\nint f(void) { return 0; }", NAM)
neg("N39 prototype without definition", "CM-LANG-002", "int f(void);\nint main(void) { return 0; }", NAM)
neg("N40 function redefinition", "CM-SEM-002", "int f(void) { return 0; }\nint f(void) { return 1; }\nint main(void) { return 0; }", NAM)
neg("N41 for variable not visible after loop", "CM-STM-002", M("for (int i = 0; i < 1; i = i + 1) { } return i;"), NAM)
neg("N42 assign to function", "CM-SEM-003", "int f(void) { return 0; }\nint main(void) { f = 1; return 0; }", TYP)
neg("N43 assign to non-lvalue 1 = 2", "CM-SEM-003 CM-EXP-002", M("1 = 2; return 0;"), TYP)
neg("N44 assign to (a + b)", "CM-SEM-003", M("int a = 1; int b = 2; (a + b) = 3; return 0;"), TYP)
neg("N45 assign to (a = 1)", "CM-EXP-002", M("int a = 1; (a = 1) = 2; return 0;"), TYP)
neg("N46 void value as initializer", "CM-SEM-003", "void n(void) { }\nint main(void) { int x = n(); return 0; }", TYP)
neg("N47 void value in arithmetic", "CM-SEM-003", "void n(void) { }\nint main(void) { return n() + 1; }", TYP)
neg("N48 conflicting prototype", "CM-SEM-002", "int f(int a);\nint f(int a, int b) { return 0; }\nint main(void) { return 0; }", TYP)
neg("N49 main with parameter", "CM-SEM-004 CM-STM-004", "int main(int a) { return 0; }", TYP)
neg("N50 void main", "CM-SEM-004", "void main(void) { }", TYP)
neg("N51 missing main", "CM-LANG-002", "int f(void) { return 0; }", NAM)
neg("N52 wrong argument count", "CM-SEM-004", "int f(int a) { return a; }\nint main(void) { return f(1, 2); }", CAL)
neg("N53 calling a variable", "CM-SEM-004", M("int f = 1; return f(2);"), CAL)
neg("N54 return; in int function", "CM-STM-005", "int main(void) { return; }", RET)
neg("N55 return value in void function", "CM-STM-005", "void f(void) { return 1; }\nint main(void) { return 0; }", RET)
neg("N56 missing top-level final return", "CM-STM-006", "int main(void) { if (1) return 0; }", RET)
neg("N57 empty int function body", "CM-STM-006", "int f(void) { }\nint main(void) { return 0; }", RET)
neg("N58 break outside loop", "CM-STM-003", M("break; return 0;"), CTL)
neg("N59 continue outside loop", "CM-STM-003", M("if (1) continue; return 0;"), CTL)
neg("N60 more than six parameters", "CM-LANG-003", "int f(int a,int b,int c,int d,int e,int g,int h){ return 0; }\nint main(void) { return 0; }", UNS)

ALL_REQ = []
for pfx, hi in [("CM-SCP", 7), ("EXT", 10), ("CM-LANG", 6), ("CM-LEX", 7), ("CM-SYN", 5), ("CM-SEM", 7), ("CM-EXP", 8),
                ("CM-STM", 6), ("CM-IR", 4), ("CM-CG", 9), ("CM-CLI", 5), ("CM-DIA", 4), ("CM-NFR", 5), ("CM-VER", 6),
                ("CM-DEL", 6), ("CM-CHG", 3)]:
    ALL_REQ += [f"{pfx}-{i:03d}" for i in range(1, hi + 1)]

results = {}   # req -> list of (case, ok, expected, observed)


def record(reqs, case, ok, expected, observed):
    for r in reqs:
        results.setdefault(r, []).append((case, ok, expected, observed))


def cc(args, **kw):
    return subprocess.run(CC + args, capture_output=True, text=True, timeout=5 if "timeout" not in kw else kw["timeout"])


def tools():
    avail = []
    for b, exe in (("qbe", "qbe"), ("llvm", "llc")):
        if shutil.which(os.environ.get("CMINORCC_" + exe.upper(), exe)) and shutil.which("gcc"):
            avail.append(b)
    return avail


def native_run(src, backend, tmp):
    cm = os.path.join(tmp, "t.cm")
    open(cm, "w", newline="").write(src)
    s, o, exe = (os.path.join(tmp, "t" + e) for e in (".s", ".o", ""))
    r = cc(["--backend=" + backend, cm, "-o", s], timeout=60)
    if r.returncode:
        return None, r.stderr
    for cmd in (["gcc", "-c", s, "-o", o], ["gcc", "-no-pie", o, "-o", exe]):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            return None, r.stderr
    return subprocess.run([exe], capture_output=True).returncode, ""


def run_all():
    fails = 0
    backends = tools()
    print(f"native toolchains available: {backends or 'none (IR interpreter + backend-IL checks only)'}")
    with tempfile.TemporaryDirectory() as tmp:
        for name, reqs, src, expected in POS:
            funcs, d = irinterp.compile_to_ir(src, "t.cm")
            if funcs is None:
                observed, ok = "compile error: " + "; ".join(x.format() for x in d.items)[:200], False
            else:
                got = irinterp.run(funcs)
                observed, ok = f"IR interpreter exit {got}", got == expected
                p = os.path.join(tmp, "p.cm"); open(p, "w", newline="").write(src)
                for b in ("qbe", "llvm"):          # backend IL must always be emitted without crashing
                    r = cc(["--emit-backend-ir", "--backend=" + b, p])
                    if r.returncode or not r.stdout.strip():
                        ok, observed = False, f"{b} IL emission failed: {r.stderr[:100]}"
                for b in backends:
                    code, why = native_run(src, b, tmp)
                    observed += f"; {b} native exit {code}"
                    if code != expected:
                        ok = False; observed += f" ({why[:100]})"
            record(reqs + ["CM-VER-003", "CM-VER-002"], name, ok, f"exit {expected}", observed)
            print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + observed)); fails += not ok
        for name, reqs, src, cat, loc in NEG:
            p = os.path.join(tmp, "n.cm"); open(p, "w", newline="").write(src)
            r = cc([p])
            first = r.stderr.splitlines()[0] if r.stderr else ""
            ok = r.returncode == 1 and cat in first and not os.path.exists(os.path.join(tmp, "n.s")) and "internal" not in r.stderr
            if ok and loc:
                ok = f"n.cm:{loc[0]}:{loc[1]}:" in first
            record(reqs + ["CM-VER-005", "CM-VER-002", "CM-DIA-001", "CM-CLI-005"], name, ok, f"exit 1, {cat}" + (f" at {loc}" if loc else ""), f"exit {r.returncode}: {first[:140]}")
            print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {first}")); fails += not ok
        fails += driver_tests(tmp)
        fails += fuzz(tmp)
    return fails


def driver_tests(tmp):
    fails = 0
    good = os.path.join(tmp, "g.cm"); open(good, "w").write("int main(void) { return 0; }\n")
    bad = os.path.join(tmp, "b.cm"); open(bad, "w").write("int main(void) { return x; }\n")
    out = os.path.join(tmp, "out.s")
    cases = []

    def case(name, reqs, ok, observed):
        nonlocal fails
        record(reqs.split(), name, ok, "see test", observed)
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -> " + str(observed))); fails += not ok

    r = cc([]); case("D01 no args -> exit 2", "CM-CLI-005 CM-CLI-001", r.returncode == 2, r.returncode)
    r = cc([good, good]); case("D02 two inputs -> exit 2", "CM-CLI-001", r.returncode == 2, r.returncode)
    r = cc(["--check", "--dump-ast", good]); case("D03 --check + --dump-ast exclusive", "CM-CLI-003", r.returncode == 2, r.returncode)
    r = cc(["--bogus", good]); case("D04 unknown option -> exit 2", "CM-CLI-005 CM-DIA-002", r.returncode == 2 and "COMMAND_ERROR" in r.stderr, r.stderr)
    r = cc([os.path.join(tmp, "missing.cm")]); case("D05 missing file -> IO_ERROR exit 1", "CM-DIA-002 CM-DIA-004", r.returncode == 1 and "IO_ERROR" in r.stderr, r.stderr)
    r = cc(["--capabilities"]); case("D06 --capabilities lists backend/limits/preprocessing", "CM-CLI-004 CM-LANG-006 CM-CG-005", r.returncode == 0 and "preprocessing: DISABLED" in r.stdout and "supported backends" in r.stdout, r.stdout[:80])
    r = cc(["--version"]); case("D07 --version", "CM-CLI-002", r.returncode == 0 and "cminorcc" in r.stdout, r.stdout)
    r = cc(["--help"]); case("D08 --help", "CM-CLI-002", r.returncode == 0 and "usage" in r.stdout.lower(), "")
    for flag in ("--dump-tokens", "--dump-ast", "--dump-symbols", "--dump-ir"):
        a, b = cc([flag, good]), cc([flag, good])
        case(f"D09 {flag} deterministic, stdout only, no .s", "CM-CLI-003 CM-NFR-004 CM-SYN-003 CM-SEM-006 CM-IR-004",
             a.returncode == 0 and a.stdout == b.stdout and a.stdout.strip() and not os.path.exists(os.path.join(tmp, "g.s")), a.returncode)
    r = cc(["--check", good]); case("D10 --check ok creates no .s", "CM-CLI-002 CM-SEM-005", r.returncode == 0 and not os.path.exists(os.path.join(tmp, "g.s")), r.returncode)
    r = cc([bad, "-o", out]); case("D11 failed compile creates no .s", "CM-SEM-005 CM-SYN-005 CM-CLI-005", r.returncode == 1 and not os.path.exists(out), r.returncode)
    open(out, "w").write("OLD CONTENT\n")
    env = dict(os.environ, CMINORCC_QBE="/nonexistent/qbe", CMINORCC_LLC="/nonexistent/llc")
    for b in ("qbe", "llvm"):
        r = subprocess.run(CC + ["--backend=" + b, good, "-o", out], capture_output=True, text=True, env=env)
        left = [f for f in os.listdir(tmp) if f.startswith(".cminorcc-")]
        case(f"D12 missing {b} backend -> BACKEND_ERROR, .s preserved, temps cleaned", "CM-CG-007 CM-DIA-002 CM-CG-005",
             r.returncode == 1 and "BACKEND_ERROR" in r.stderr and open(out).read() == "OLD CONTENT\n" and not left, r.stderr)
    if os.geteuid() != 0:
        ro = os.path.join(tmp, "ro"); os.mkdir(ro); os.chmod(ro, 0o500)
        r = cc([good, "-o", os.path.join(ro, "x.s")]); os.chmod(ro, 0o700)
        case("D13 unwritable dir -> IO_ERROR or BACKEND_ERROR", "CM-CG-007 CM-DIA-004", r.returncode == 1 and ("IO_ERROR" in r.stderr or "BACKEND_ERROR" in r.stderr), r.stderr)
    r = cc(["--emit-backend-ir", "--backend=qbe", good]); case("D14 --emit-backend-ir qbe -> stdout", "CM-CG-001 CM-CLI-003", "export function w $main" in r.stdout, r.stdout[:60])
    r = cc(["--emit-backend-ir", "--backend=llvm", good]); case("D15 --emit-backend-ir llvm -> stdout", "CM-CG-001 CM-CG-003", "define i32 @main" in r.stdout and 'target triple = "x86_64-pc-linux-gnu"' in r.stdout, r.stdout[:60])
    p = os.path.join(tmp, "weird name; echo pwned.cm"); open(p, "w").write("int main(void) { return 0; }\n")
    r = cc(["--check", p]); case("D16 odd file name is never shell-evaluated", "CM-NFR-005", r.returncode == 0, r.stderr)
    p = os.path.join(tmp, "e.cm"); open(p, "w").write("")
    r = cc([p]); case("D17 empty file -> controlled error", "CM-DIA-004 CM-LANG-002", r.returncode == 1 and "internal" not in r.stderr, r.stderr)
    r = cc(["--dump-ir", good]); case("D18 IR dump is not LLVM/QBE text", "CM-IR-001 CM-IR-004", "define" not in r.stdout and "alloc" not in r.stdout and "function int main" in r.stdout, r.stdout[:60])
    p = os.path.join(tmp, "m.cm"); open(p, "w").write("int main(void) { return (((1))); }\n")
    r = cc(["--dump-ast", p]); case("D19 AST dump distinguishes parentheses and spans", "CM-SYN-002 CM-SYN-003", "Paren" in r.stdout and "@1:" in r.stdout, r.stdout[-120:])
    r = cc(["--dump-symbols", os.path.join(ROOT, "samples/b3.cm")]); case("D20 symbol dump has scopes + resolutions", "CM-SEM-006 CM-SEM-001", "scope" in r.stdout and "resolutions:" in r.stdout and "func main" in r.stdout, "")
    p = os.path.join(tmp, "deep.cm"); open(p, "w").write("int main(void) { return " + "(" * 5000 + "1" + ")" * 5000 + "; }\n")
    r = cc([p]); case("D21 absurd nesting -> controlled LIMIT_ERROR", "CM-DIA-004 CM-NFR-003", r.returncode == 1 and "LIMIT_ERROR" in r.stderr, r.stderr[:100])
    p = os.path.join(tmp, "many.cm"); open(p, "w").write("int main(void) {" + "x = ;" * 500 + "return 0; }\n")
    r = cc([p]); case("D22 error cascades are bounded", "CM-DIA-004 CM-SYN-005", r.returncode == 1 and r.stderr.count("\n") <= 60, r.stderr.count("\n"))
    return fails


def fuzz(tmp, n=100):
    random.seed(20261009)
    bases = [s for _, _, s, _ in POS[:12]]
    junk = list("{}();+-*/%<>=!&|#\\\"'@0x,.\n \t") + ["int ", "return ", "/*", "*/", "//", "%:"]
    bad = 0
    t0 = time.time()
    for k in range(n):
        s = random.choice(bases)
        for _ in range(random.randint(1, 4)):
            i = random.randrange(len(s) + 1); op = random.randrange(4)
            if op == 0: s = s[:i] + random.choice(junk) + s[i:]
            elif op == 1: s = s[:i] + s[i + 1:]
            elif op == 2: s = s[:i] + random.choice(junk) + s[i + 1:]
            else: s = s[:i]
        p = os.path.join(tmp, "f.cm"); open(p, "w", newline="", errors="ignore").write(s)
        try:
            r = cc(["--check", p])
            ok = r.returncode in (0, 1) and "internal" not in r.stderr and "Traceback" not in r.stderr
        except subprocess.TimeoutExpired:
            ok = False
        bad += not ok
        if not ok: print("FAIL fuzz case", k, repr(s[:80]))
    ok = bad == 0
    record(["CM-NFR-003", "CM-DIA-004", "CM-VER-002"], f"F01 {n} mutated inputs, 5 s timeout each", ok, "no crash/hang", f"{bad} bad of {n} in {time.time()-t0:.1f}s")
    print(("PASS " if ok else "FAIL ") + f"F01 {n} mutated inputs ({bad} bad)")
    return bad


def ledger():
    lines = ["# Requirement traceability ledger (auto-generated by tests/run_tests.py)", "",
             "| Requirement | Evidence (tests) | Expected | Observed | Result |", "|---|---|---|---|---|"]
    for r in ALL_REQ:
        rs = results.get(r)
        if not rs:
            lines.append(f"| {r} | _inspection / documentation deliverable_ | see SRS | fill in manually | TODO |")
            continue
        ok = all(x[1] for x in rs)
        ex = rs[0]
        lines.append(f"| {r} | {len(rs)} automated case(s), e.g. {ex[0]} | {ex[2]} | {str(ex[3])[:60].replace('|','/').replace(chr(10),' ')} | {'PASS' if ok else 'FAIL'} |")
    open(os.path.join(HERE, "traceability_ledger.md"), "w").write("\n".join(lines) + "\n")


def _entry(out):
    f = run_all()
    ledger()
    total = len(POS) + len(NEG)
    print(f"\n{total} language cases ({len(POS)} positive, {len(NEG)} negative) + driver/fuzz checks; failures: {f}")
    out.append(f)


if __name__ == "__main__":
    import threading
    sys.setrecursionlimit(100000)
    threading.stack_size(256 * 1024 * 1024)
    out = []
    t = threading.Thread(target=_entry, args=(out,)); t.start(); t.join()
    sys.exit(1 if (not out or out[0]) else 0)
