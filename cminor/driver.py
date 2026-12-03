"""cminorcc command-line driver (CM-CLI-001..005, CM-CG-004..008, CM-NFR-005)."""
import argparse, os, re, shutil, subprocess, sys, tempfile, threading

from . import __version__
from .diagnostics import DiagnosticBag, CompilerAbort
from .lexer import tokenize, dump_tokens
from .parser import parse, MAX_NEST
from .sema import Sema
from .nodes import dump_ast
from .ir import lower, dump_ir
from .backends import EMITTERS, EXTENSIONS

DEFAULT_BACKEND = os.environ.get("CMINORCC_DEFAULT_BACKEND", "qbe")
MAX_INPUT = 1 << 20
TOOLS = {"llvm": ("llc", "CMINORCC_LLC"), "qbe": ("qbe", "CMINORCC_QBE")}
MODES = ["check", "dump_tokens", "dump_ast", "dump_symbols", "dump_ir", "emit_backend_ir", "capabilities"]


class ToolError(Exception):
    def __init__(self, category, code, message):
        super().__init__(message)
        self.category, self.code, self.message = category, code, message


class Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write(f"cminorcc: error: COMMAND_ERROR: {message}\n")
        raise SystemExit(2)


def build_parser():
    p = Parser(prog="cminorcc", allow_abbrev=False,
               description="C Minor compiler: .cm/.c -> x86-64 GNU assembly via LLVM llc or QBE.")
    p.add_argument("source", nargs="*", help="exactly one .cm or .c file")
    p.add_argument("-o", dest="output", metavar="PATH", help="output path")
    p.add_argument("--check", action="store_true", help="run through semantic analysis only")
    p.add_argument("--dump-tokens", action="store_true")
    p.add_argument("--dump-ast", action="store_true")
    p.add_argument("--dump-symbols", action="store_true")
    p.add_argument("--dump-ir", action="store_true", help="dump the student IR")
    p.add_argument("--emit-backend-ir", action="store_true", help="write .ll (llvm) or .ssa (qbe)")
    p.add_argument("--capabilities", action="store_true")
    p.add_argument("--backend", choices=sorted(EMITTERS), default=None)
    p.add_argument("--version", action="version", version=f"cminorcc {__version__}")
    return p


def find_tool(backend):
    exe, env = TOOLS[backend]
    path = os.environ.get(env)
    if path:
        return path if os.path.isfile(path) and os.access(path, os.X_OK) else None
    return shutil.which(exe)


def tool_version(backend):
    path = find_tool(backend)
    if not path:
        return None, "not found"
    if backend == "llvm":
        try:
            r = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=10)
            m = re.search(r"LLVM version (\S+)", r.stdout)
            return path, m.group(1) if m else "unknown"
        except (OSError, subprocess.SubprocessError):
            return path, "unknown"
    return path, "qbe (no version flag; reference release 1.3)"


def capabilities():
    lines = [
        f"cminorcc {__version__}",
        "language: C Minor 1.0 (course-defined teaching subset; not ISO C23)",
        "target: x86_64-pc-linux-gnu (Linux x86-64, System V AMD64 ABI, ELF)",
        f"selected (default) backend: {DEFAULT_BACKEND}",
        "supported backends (implemented):",
    ]
    for b in sorted(EMITTERS):
        path, ver = tool_version(b)
        lines.append(f"  {b}: {TOOLS[b][0]} at {path or '-'}; installed version: {ver}"
                     + ("" if b == DEFAULT_BACKEND else " [optional extension]"))
    lines += [
        "accepted source forms: exactly one self-contained .cm or .c file; decimal int literals 0..2147483647;",
        "  int/void functions with 0..6 int params; blocks, if/else, while, for, break, continue, return;",
        "  + - * / % < <= > >= == != ! && || =, direct calls, recursion; // and /* */ comments; LF/CRLF",
        "preprocessing: DISABLED (# and %: directives, backslash-newline are rejected, never expanded)",
        f"limits: input {MAX_INPUT} bytes, nesting {MAX_NEST} levels, max 6 params/function, "
        "max 50 reported diagnostics; no other fixed limits (>= SRS minima)",
        "excluded: char/bool/unsigned/float/double, pointers, arrays, structs, globals, ++/--, compound",
        "  assignment, bitwise ops, shifts, ?:, casts, comma operator, do-while, switch, goto, strings",
        "optional extensions: second backend (see above); no optimizer; no other extensions",
    ]
    return "\n".join(lines)


def read_source(path, diags):
    try:
        with open(path, "rb") as fh:
            data = fh.read(MAX_INPUT + 1)
    except OSError as e:
        raise ToolError("IO_ERROR", "cannot-read", f"cannot read '{path}': {e.strerror}")
    if len(data) > MAX_INPUT:
        raise ToolError("LIMIT_ERROR", "input-too-large", f"input exceeds {MAX_INPUT} bytes")
    return data.decode("latin-1")


def run_backend(backend, il_text, out_path):
    """IL -> .s using structured argv (no shell). Atomic replace of out_path on success only."""
    path = find_tool(backend)
    if not path:
        raise ToolError("BACKEND_ERROR", "backend-missing",
                        f"backend executable '{TOOLS[backend][0]}' not found "
                        f"(install it or set {TOOLS[backend][1]})")
    outdir = os.path.dirname(os.path.abspath(out_path))
    try:
        fd, tmp_s = tempfile.mkstemp(dir=outdir, prefix=".cminorcc-", suffix=".s")
        os.close(fd)
    except OSError as e:
        raise ToolError("IO_ERROR", "cannot-write", f"cannot write in '{outdir}': {e.strerror}")
    try:
        with tempfile.TemporaryDirectory(prefix="cminorcc-") as td:
            il = os.path.join(td, "module" + EXTENSIONS[backend])
            with open(il, "w") as fh:
                fh.write(il_text)
            if backend == "llvm":
                cmd = [path, "-O0", "-mtriple=x86_64-pc-linux-gnu", "-filetype=asm", il, "-o", tmp_s]
            else:
                cmd = [path, "-t", "amd64_sysv", "-o", tmp_s, il]
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            except (OSError, subprocess.SubprocessError) as e:
                raise ToolError("BACKEND_ERROR", "backend-failed", f"{cmd[0]} {' '.join(cmd[1:])}: {e}")
            if r.returncode != 0:
                msg = (r.stderr or r.stdout).strip().splitlines()
                raise ToolError("BACKEND_ERROR", "backend-failed",
                                f"{os.path.basename(cmd[0])} {' '.join(cmd[1:])} exited with status "
                                f"{r.returncode}: {' | '.join(msg[:5])}")
        um = os.umask(0); os.umask(um)
        os.chmod(tmp_s, 0o666 & ~um)
        try:
            os.replace(tmp_s, out_path)
        except OSError as e:
            raise ToolError("IO_ERROR", "cannot-write", f"cannot write '{out_path}': {e.strerror}")
    finally:
        if os.path.exists(tmp_s):
            os.unlink(tmp_s)


def write_text(path, text):
    try:
        with open(path, "w") as fh:
            fh.write(text)
    except OSError as e:
        raise ToolError("IO_ERROR", "cannot-write", f"cannot write '{path}': {e.strerror}")


def compile_file(args, mode):
    path = args.source[0]
    diags = DiagnosticBag(path)
    try:
        src = read_source(path, diags)
        toks = tokenize(src, diags)
        if diags.has_errors:
            return diags, 1
        if mode == "dump_tokens":
            print(dump_tokens(toks, path))
            return diags, 0
        prog = parse(toks, diags)
        if diags.has_errors:
            return diags, 1
        if mode == "dump_ast":
            Sema(prog, DiagnosticBag(path)).analyze()   # annotate types; errors are not part of this stage
            print(dump_ast(prog))
            return diags, 0
        sema = Sema(prog, diags)
        sema.analyze()
        if mode == "dump_symbols":
            print(sema.dump_symbols())
            return diags, 1 if diags.has_errors else 0
        if diags.has_errors:
            return diags, 1
        if mode == "check":
            return diags, 0
        funcs = lower(prog)
        if mode == "dump_ir":
            print(dump_ir(funcs))
            return diags, 0
        backend = args.backend or DEFAULT_BACKEND
        il = EMITTERS[backend](funcs)
        if mode == "emit_backend_ir":
            if args.output:
                write_text(args.output, il)
            else:
                sys.stdout.write(il)
            return diags, 0
        out = args.output or os.path.splitext(path)[0] + ".s"
        run_backend(backend, il, out)
        return diags, 0
    except CompilerAbort:
        return diags, 1
    except ToolError as e:
        sys.stderr.write(f"cminorcc: error: {e.category}[{e.code}]: {e.message}\n")
        return diags, 1
    except RecursionError:
        sys.stderr.write(f"{path}: error: LIMIT_ERROR[recursion]: input too deeply nested for the compiler\n")
        return diags, 1


def _main(argv):
    ap = build_parser()
    args = ap.parse_args(argv)
    modes = [m for m in MODES if getattr(args, m)]
    if len(modes) > 1:
        ap.error("options --" + " and --".join(m.replace("_", "-") for m in modes) + " are mutually exclusive")
    mode = modes[0] if modes else None
    if mode == "capabilities":
        if args.source or args.output:
            ap.error("--capabilities takes no input file or -o")
        print(capabilities())
        return 0
    if len(args.source) != 1:
        ap.error("expected exactly one input file (.cm or .c)")
    if not args.source[0].endswith((".cm", ".c")):
        ap.error("input file must have extension .cm or .c")
    if args.output and mode not in (None, "emit_backend_ir"):
        ap.error("-o is only valid for normal compilation and --emit-backend-ir")
    try:
        diags, code = compile_file(args, mode)
    except BrokenPipeError:
        return 1
    except Exception as e:  # never crash with a traceback
        if os.environ.get("CMINORCC_DEBUG"):
            raise
        sys.stderr.write(f"cminorcc: error: internal compiler error: {type(e).__name__}: {e}\n")
        return 1
    diags.flush(sys.stderr)
    sys.stdout.flush()
    return code


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    sys.setrecursionlimit(100000)
    result = []

    def target():
        try:
            result.append(_main(argv))
        except SystemExit as e:
            result.append(e.code if isinstance(e.code, int) else (0 if e.code is None else 1))
    for size in (512, 128, 32):
        try:
            threading.stack_size(size * 1024 * 1024)
            break
        except (ValueError, RuntimeError):
            continue
    t = threading.Thread(target=target)
    t.start()
    t.join()
    sys.stdout.flush()
    return result[0] if result else 1
