import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
s = p.read_text()
# Preserve the EL10 build/UI identifier from our previous working workflow.
assert "OS_PACKAGE_RELEASE=el9" in s
s = s.replace("OS_PACKAGE_RELEASE=el9", "OS_PACKAGE_RELEASE=el10")
s, n = re.subn(r"(?m)^(Release:[ \t]*)(\d+)(%\{\?dist\})[ \t]*$", r"\g<1>\g<2>.1\g<3>", s, count=1)
assert n == 1, "Unexpected upstream release format"
deps = "BuildRequires: make, git, curl, ca-certificates, nodejs, npm, jq, moreutils, python3, gcc, gcc-c++, tar, gzip\n"
s, n = re.subn(r"(?m)^%description\b", lambda m: deps + "\n" + m.group(), s, count=1)
assert n == 1
# Install the same Yarn toolchain as the previously successful EL10 workflow.
bootstrap = 'export PATH="$PWD/.copr-node/bin:$PATH"\nnpm install --global --prefix "$PWD/.copr-node" --force corepack\ncorepack enable --install-directory "$PWD/.copr-node/bin"\ncorepack prepare yarn@4.6.0 --activate\n'
s, n = re.subn(r"(?m)^%build[ \t]*$", lambda m: m.group() + "\n" + bootstrap, s, count=1)
assert n == 1
# The install phase can invoke make/yarn again.
s = re.sub(r"(?m)^%install[ \t]*$", lambda m: m.group() + '\nexport PATH="$PWD/.copr-node/bin:$PATH"\n', s, count=1)
p.write_text(s)
