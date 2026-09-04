from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from computer_agent.tools.image_handler import ImageHandler


def test_image_handler_inspect_file(tmp_path: Path) -> None:
    handler = ImageHandler()
    img_file = tmp_path / "sample.png"
    img_file.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)

    meta = handler.inspect_image(str(img_file))
    assert meta["status"] == "ok"
    assert meta["filename"] == "sample.png"
    assert meta["extension"] == ".png"
    assert meta["file_size_bytes"] == img_file.stat().st_size


def test_image_handler_inspect_nonexistent() -> None:
    handler = ImageHandler()
    meta = handler.inspect_image("/tmp/nonexistent_image_12345.png")
    assert meta["status"] == "error"


def test_image_handler_list_recent_images(tmp_path: Path) -> None:
    handler = ImageHandler()
    (tmp_path / "img1.png").write_bytes(b"png1")
    (tmp_path / "img2.jpg").write_bytes(b"jpg2")
    (tmp_path / "doc.txt").write_bytes(b"text")

    images = handler.list_recent_images(str(tmp_path), limit=5)
    assert len(images) == 2
    names = [img["name"] for img in images]
    assert "img1.png" in names
    assert "img2.jpg" in names


def test_image_handler_open_and_reveal(tmp_path: Path) -> None:
    handler = ImageHandler()
    img_file = tmp_path / "test.png"
    img_file.write_bytes(b"pngdata")

    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0

        res_open = handler.open_image(str(img_file), app="Preview")
        assert res_open["status"] == "ok"
        assert res_open["action"] == "open_image"

        res_reveal = handler.reveal_image(str(img_file))
        assert res_reveal["status"] == "ok"
        assert res_reveal["action"] == "reveal_image"
