# Active product FOLLOWTHROUGH. BEFORE recovery: git switch archive/before.
.PHONY: install dev db migrate test build smoke seed benchmark package oss-up oss-pull oss-down
install dev db migrate test build smoke seed oss-up oss-pull oss-down:
	$(MAKE) -C followthrough $@
benchmark:
	cd followthrough/apps/api && uv run python ../../scripts/evaluate.py
package:
	python3 followthrough/scripts/package_source.py
