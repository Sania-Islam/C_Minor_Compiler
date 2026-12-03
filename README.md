# cminorcc — C Minor compiler (SRS 1.0)

Python 3.9+ implementation. Pipeline (all student-owned, no third-party front end):

```
source ─lexer.py→ tokens ─parser.py→ AST ─sema.py→ symbols/diagnostics ─ir.py→ student IR
        ─backends.py→ QBE IL (.ssa) or LLVM IR (.ll) ─qbe | llc→ .s ─gcc -c→ .o ─gcc→ exe
```

| File | SRS stage / requirements |
|---|---|
| `cminor/lexer.py` | CM-LEX-*: longest match, directives, `%:`, splicing, literal rules, positions |
| `cminor/parser.py`, `nodes.py` | CM-SYN-*: Appendix A grammar, spans, `--dump-ast`, panic-mode recovery |
| `cminor/sema.py` | CM-SEM-*: scopes, calls, lvalues, return rules, `--dump-symbols` |
| `cminor/ir.py` | CM-IR-*: three-address IR, short-circuit via branches, `--dump-ir` |
| `cminor/backends.py` | CM-CG-001..003: IR → QBE `w`/LLVM `i32` (alloc/load/store slots) |
| `cminor/driver.py`, `cminorcc` | CM-CLI-*, CM-CG-004..008, CM-NFR-005 (argv lists, atomic `.s` replace) |
| `tests/` | CM-VER-*: 96 cases, IR interpreter, 100-mutant fuzz, auto traceability ledger |

## Setup
Need `gcc`/binutils plus **one** backend (the SRS requires exactly one for acceptance):
* **QBE 1.3** (default, tiny): download the 1.3 tarball from https://c9x.me/compile/releases.html, `make && sudo make install`.
* **LLVM llc 23.1.3**: install LLVM 23 and make sure `llc` is on `PATH`.
Override locations with `CMINORCC_QBE=/path/qbe`, `CMINORCC_LLC=/path/llc`; pick the default with
`CMINORCC_DEFAULT_BACKEND=llvm`. Run `./cminorcc --capabilities` to see what was detected.

## Use
```
./cminorcc prog.cm -o prog.s            # normal compile → assembly
gcc -c prog.s -o prog.o && gcc -no-pie prog.o -o prog && ./prog; echo $?
./cminorcc --check|--dump-tokens|--dump-ast|--dump-symbols|--dump-ir prog.cm
./cminorcc --emit-backend-ir [--backend=llvm|qbe] prog.cm [-o prog.ll]
```
Exit codes: 0 ok, 1 source/tool error, 2 bad command line. Diagnostics (stderr):
`file:line:col: error: CATEGORY[code]: message`.

## Test / evidence
```
make test     # runs everything, writes tests/traceability_ledger.md
make demo     # tokens/AST/symbols/IR/IL/.s/.o/exe/exit-status for a loop + a recursive call (CM-DEL-004)
```
`make test` always checks execution semantics with the IR interpreter and validates emitted IL; when `qbe`/`llc` +
`gcc` are installed it additionally builds and runs every positive program natively and compares exit status.

## Design decisions worth knowing (you must be able to explain them)
* Function body shares the parameter scope (redeclaring a parameter in the body is a NAME_ERROR, as in C).
* A variable is in scope in its own initializer (as in C); reading it there is undefined and not tested.
* Evaluation order is left-to-right: IR snapshots a variable read into a temp when a later operand assigns
  (`a + (a = 5)` reads `a` first). Calls cannot modify caller locals, so only assignments force a snapshot.
* `&&`/`||` lower to branches; in value context they write a synthesized slot `.scN` (no phi needed).
* Lexer errors stop before parsing; parse errors stop before semantic analysis; parser resyncs at `;`/`}`.
* Limits: nesting 200, input 1 MiB, 50 diagnostics, 6 params; process runs in a big-stack thread.

## Honest status / TODO before you submit
* Developed and tested without `qbe`/`llc` in the authoring sandbox: front end, IR and IL *structure* are verified;
  run `make test` and `make demo` on your Linux box to produce the native-toolchain evidence (M1/M5).
* You still owe: user guide, developer report with code pointers, filled traceability ledger (`TODO` rows),
  the M1 smoke test (Appendix C samples), and the AI-assistance/third-party disclosure (EXT-009, CM-DEL-005).
  Read and understand every file — the review requires you to walk through them.
