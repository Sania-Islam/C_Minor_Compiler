#!/usr/bin/env bash
# Evidence trace: source -> tokens -> AST -> symbols -> student IR -> backend IL -> .s -> .o -> exe -> exit status
# usage: scripts/demo_trace.sh samples/b2.cm [qbe|llvm] [outdir]
set -u
SRC=${1:-samples/b2.cm}; BE=${2:-qbe}; OUT=${3:-evidence}
HERE=$(cd "$(dirname "$0")/.." && pwd); CC="$HERE/cminorcc"
mkdir -p "$OUT"; base="$OUT/$(basename "${SRC%.*}")"
{
  echo "date: $(date -u)"; echo "backend: $BE"; echo "python: $(python3 --version)"
  gcc --version | head -1; as --version | head -1
  if [ "$BE" = llvm ]; then llc --version | grep -i 'LLVM version'; else command -v qbe; fi
} > "$base.versions.txt" 2>&1
"$CC" --dump-tokens  "$SRC" > "$base.tokens.txt"
"$CC" --dump-ast     "$SRC" > "$base.ast.txt"
"$CC" --dump-symbols "$SRC" > "$base.symbols.txt"
"$CC" --dump-ir      "$SRC" > "$base.ir.txt"
ext=ssa; [ "$BE" = llvm ] && ext=ll
"$CC" --backend="$BE" --emit-backend-ir "$SRC" -o "$base.$ext" || exit 1
"$CC" --backend="$BE" "$SRC" -o "$base.s"                      || exit 1   # driver runs qbe/llc internally
gcc -c "$base.s" -o "$base.o"                                  || exit 1
gcc -no-pie "$base.o" -o "$base.exe"                           || exit 1
"$base.exe"; echo "exit status: $?" | tee "$base.run.txt"
echo "evidence written to $OUT/"
