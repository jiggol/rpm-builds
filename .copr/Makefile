.PHONY: srpm
srpm:
	dnf -y install rpm-build redhat-rpm-config curl git jq python3 gzip
	bash "$(dir $(abspath $(lastword $(MAKEFILE_LIST))))../scripts/prepare-srpm.sh" "$(spec)" "$(outdir)"
