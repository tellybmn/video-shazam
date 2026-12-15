"""The simplest possible test: the package installs and imports."""

import video_shazam


def test_package_imports() -> None:
    assert video_shazam.__doc__
