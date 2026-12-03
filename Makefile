PY ?= python3
.PHONY: test demo capabilities clean
test:            ## run the full test suite and regenerate tests/traceability_ledger.md
	$(PY) tests/run_tests.py
demo:            ## full pipeline evidence trace (needs qbe or llc + gcc)
	scripts/demo_trace.sh samples/b2.cm $${BACKEND:-qbe} evidence
	scripts/demo_trace.sh samples/b3.cm $${BACKEND:-qbe} evidence
capabilities:
	./cminorcc --capabilities
clean:
	rm -rf evidence tests/__pycache__ cminor/__pycache__
