#!/usr/bin/env python
# encoding: utf-8

import os
import sys
from unittest.mock import patch

import pytest

from wurf.symlink import create_symlink
from wurf.error import RelativeSymlinkError


def test_symlink_directory(testdirectory):

    foo_dir = testdirectory.mkdir("foo")
    link_dir = os.path.join(testdirectory.path(), "foo-link")

    assert not os.path.exists(link_dir)

    create_symlink(from_path=foo_dir.path(), to_path=link_dir)

    assert os.path.exists(link_dir)
    assert os.path.isdir(link_dir)

    create_symlink(from_path=foo_dir.path(), to_path=link_dir, overwrite=True)

    assert os.path.isdir(link_dir)

    try:
        create_symlink(
            from_path=foo_dir.path(), to_path=link_dir, overwrite=True, relative=True
        )
    except RelativeSymlinkError:

        # Not all windows versions support relative symlinks - so we fallback
        # to non-realtive there
        assert sys.platform == "win32"
        create_symlink(
            from_path=foo_dir.path(), to_path=link_dir, overwrite=True, relative=False
        )

    assert os.path.isdir(link_dir)


def test_symlink_file(testdirectory):
    sub1 = testdirectory.mkdir("sub1")
    sub2 = testdirectory.mkdir("sub2")

    ok_path = sub1.write_text("ok.txt", "hello_world", encoding="utf-8")

    # Create a symlink to 'ok.txt' inside sub2
    link_path = os.path.join(sub2.path(), "ok.txt")
    create_symlink(from_path=ok_path, to_path=link_path)

    assert sub2.contains_file("ok.txt")
    assert os.path.isfile(link_path)

    create_symlink(from_path=ok_path, to_path=link_path, overwrite=True)

    assert os.path.isfile(link_path)

    try:
        create_symlink(
            from_path=ok_path, to_path=link_path, overwrite=True, relative=True
        )
    except RelativeSymlinkError:
        # Not all windows versions support relative symlinks - so we fallback
        # to non-realtive there
        assert sys.platform == "win32"
        create_symlink(
            from_path=ok_path, to_path=link_path, overwrite=True, relative=False
        )

    assert os.path.isfile(link_path)


@pytest.mark.parametrize("relative", [True, False])
@pytest.mark.parametrize("directory", [True, False])
def test_symlink_target_type(tmp_path, monkeypatch, relative, directory):
    # The same relative name in the working directory has the opposite type.
    parent = tmp_path / "links"
    parent.mkdir()
    target = parent / "target"
    working = tmp_path / "elsewhere"
    working.mkdir()
    other = working / "target"
    if directory:
        target.mkdir()
        other.touch()
    else:
        target.touch()
        other.mkdir()
    monkeypatch.chdir(working)

    link = parent / "link"
    link.touch()
    # Check the Windows flag without needing permission to create a symlink.
    with patch("os.symlink") as symlink:
        create_symlink(str(target), str(link), overwrite=True, relative=relative)
        symlink.assert_called_once_with(
            src="target" if relative else str(target),
            dst=str(link),
            target_is_directory=directory,
        )
    assert not link.exists()
