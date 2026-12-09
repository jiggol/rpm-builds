"""Adapt the upstream Cockpit File Sharing RPM spec for EL10."""

import pathlib
import re
import sys


BUILD_DEPENDENCIES = (
    "BuildRequires: make, git, curl, ca-certificates, nodejs, npm, jq, "
    "moreutils, python3, gcc, gcc-c++, tar, gzip\n"
)
NODE_PATH = 'export PATH="$PWD/.copr-node/bin:$PATH"\n'
YARN_BOOTSTRAP = (
    NODE_PATH
    + 'npm install --global --prefix "$PWD/.copr-node" --force corepack\n'
    + 'corepack enable --install-directory "$PWD/.copr-node/bin"\n'
    + "corepack prepare yarn@4.6.0 --activate\n"
)


def adapt_spec(spec):
    # Preserve the EL10 build/UI identifier and downstream release suffix.
    assert "OS_PACKAGE_RELEASE=el9" in spec
    spec = spec.replace("OS_PACKAGE_RELEASE=el9", "OS_PACKAGE_RELEASE=el10")

    spec, count = re.subn(
        r"(?m)^(Release:[ \t]*)(\d+)(%\{\?dist\})[ \t]*$",
        r"\g<1>\g<2>.1\g<3>",
        spec,
        count=1,
    )
    assert count == 1, "Unexpected upstream release format"

    spec, count = re.subn(
        r"(?m)^%description\b",
        lambda match: BUILD_DEPENDENCIES + "\n" + match.group(),
        spec,
        count=1,
    )
    assert count == 1, "Missing %description section"

    # Bootstrap Yarn during build and reuse it during installation.
    spec, count = re.subn(
        r"(?m)^%build[ \t]*$",
        lambda match: match.group() + "\n" + YARN_BOOTSTRAP,
        spec,
        count=1,
    )
    assert count == 1, "Missing %build section"

    return re.sub(
        r"(?m)^%install[ \t]*$",
        lambda match: match.group() + "\n" + NODE_PATH,
        spec,
        count=1,
    )


def main(path):
    path.write_text(adapt_spec(path.read_text()))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
