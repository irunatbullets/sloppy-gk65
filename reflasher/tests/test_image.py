"""Tests for firmware image loading and identification."""
from __future__ import annotations

import pytest

from gk65_reflash.image import FirmwareImage, ImageError, load_image


def test_load_image_records_size_and_hash(tmp_path):
    source = tmp_path / "fw.enc"
    source.write_bytes(b"\x01\x02\x03\x04")
    image = load_image(source)
    assert image.size == 4
    assert len(image.sha256) == 64
    assert not image.is_known
    assert image.identity == "unrecognised image"


def test_load_image_rejects_empty(tmp_path):
    source = tmp_path / "empty.enc"
    source.write_bytes(b"")
    with pytest.raises(ImageError):
        load_image(source)


def test_load_image_rejects_missing(tmp_path):
    with pytest.raises(ImageError):
        load_image(tmp_path / "missing.enc")


def test_known_image_identity():
    image = FirmwareImage(
        path="oem.enc",
        data=b"x",
    )
    assert image.to_dict()["known"] is False
