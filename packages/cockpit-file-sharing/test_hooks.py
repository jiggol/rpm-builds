import unittest
from pathlib import Path
from package_config import load_hooks

adapt = load_hooks(Path(__file__).resolve().parent)


class CockpitPreparation(unittest.TestCase):
    def test_cockpit_spec_preserves_toolchain_and_release(self):
        source = (
            "Release: 1%{?dist}\n%description\nExample\n"
            "%build\nOS_PACKAGE_RELEASE=el9 make\n%install\nmake install\n"
        )
        result = adapt.adapt_spec(source)

        self.assertIn("Release: 1.1%{?dist}", result)
        self.assertIn("OS_PACKAGE_RELEASE=el10", result)
        self.assertIn("BuildRequires: make, git", result)
        self.assertIn(f"corepack@{adapt.COREPACK_VERSION}", result)
        self.assertIn("corepack prepare yarn@4.6.0 --activate", result)
        self.assertEqual(result.count(adapt.NODE_PATH), 2)

