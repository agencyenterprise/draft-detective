"""Pictures cropped by the page, on small PDFs written here.

The picture is 100 by 200 points: a red top half over a blue bottom half.
"""

import base64
import io
from pathlib import Path

import pytest
from PIL import Image

from lib.services.converters.pdf_image_crops import (
    Box,
    PicturePlace,
    crop_pictures,
    picture_digest,
)

SRC = "data:image/png;base64,AAAA"
RED, BLUE = (255, 0, 0), (0, 0, 255)


def _pdf(path: Path, content: str, rotation: int = 0) -> str:
    pixels = bytes(RED) * 20 + bytes(BLUE) * 20
    streams = {
        4: (b"", content.encode()),
        5: (
            b"/Type /XObject /Subtype /Image /Width 2 /Height 20"
            b" /ColorSpace /DeviceRGB /BitsPerComponent 8 ",
            pixels,
        ),
    }
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 300] /Contents 4 0 R"
        b" /Rotate %d /Resources << /XObject << /Im 5 0 R >> >> >>" % rotation,
        **{
            number: b"<< %s/Length %d >>\nstream\n%s\nendstream"
            % (entries, len(data), data)
            for number, (entries, data) in streams.items()
        },
    }
    out = b"%PDF-1.4\n"
    offsets = []
    for number in sorted(objects):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, objects[number])
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n"
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % start
    path.write_bytes(out)
    return str(path)


def _drawn(x: int, y: int, clip: tuple[int, int, int, int] | None = None) -> str:
    clipping = "{} {} {} {} re W n".format(*clip) if clip else ""
    return f"q {clipping} 100 0 0 200 {x} {y} cm /Im Do Q\n"


def _place(x: int, y: int) -> PicturePlace:
    return PicturePlace(
        page=1, box=Box(x, y, x + 100, y + 200), digest=picture_digest(SRC)
    )


def _pictures(markdown: str) -> list[Image.Image]:
    return [
        Image.open(io.BytesIO(base64.b64decode(part.split(")")[0])))
        for part in markdown.split("base64,")[1:]
    ]


def test_a_picture_shown_whole_is_left_as_it_was(tmp_path):
    pdf = _pdf(tmp_path / "a.pdf", _drawn(50, 50, clip=(51, 51, 98, 198)))
    markdown = f"Before\n![Alt]({SRC})\nAfter"

    assert crop_pictures(markdown, [_place(50, 50)], pdf) == markdown


def test_a_cropped_picture_shows_only_what_the_page_shows(tmp_path):
    pdf = _pdf(tmp_path / "a.pdf", _drawn(50, 50, clip=(50, 160, 100, 80)))

    result = crop_pictures(f"Before\n![Alt]({SRC})\nAfter", [_place(50, 50)], pdf)

    assert result.startswith("Before\n![Alt](data:image/png;base64,")
    assert result.endswith(")\nAfter")
    [picture] = _pictures(result)
    assert picture.width / picture.height == 100 / 80
    colours = picture.getcolors()
    assert colours is not None and {colour for _, colour in colours} == {RED}


def test_two_crops_that_line_up_become_one_figure(tmp_path):
    # The top strip of one copy sits just above the bottom half of the other.
    pdf = _pdf(
        tmp_path / "a.pdf",
        _drawn(50, 0, clip=(50, 160, 100, 40))
        + _drawn(50, 57, clip=(50, 57, 100, 100)),
    )
    markdown = f"![]({SRC})\nCaption\n![]({SRC})\nAfter"

    result = crop_pictures(markdown, [_place(50, 0), _place(50, 57)], pdf)

    [picture] = _pictures(result)
    assert picture.height > picture.width
    assert result.count("\n") == markdown.count("\n")
    assert result.endswith("\nCaption\n\nAfter")


def test_crops_far_apart_stay_two_pictures(tmp_path):
    pdf = _pdf(
        tmp_path / "a.pdf",
        _drawn(20, 50, clip=(20, 160, 100, 80))
        + _drawn(250, 50, clip=(250, 60, 100, 80)),
    )

    result = crop_pictures(
        f"![]({SRC})\n![]({SRC})", [_place(20, 50), _place(250, 50)], pdf
    )

    assert len(_pictures(result)) == 2


def test_pictures_dropped_from_the_markdown_do_not_shift_the_others(tmp_path):
    pdf = _pdf(tmp_path / "a.pdf", _drawn(50, 50, clip=(50, 160, 100, 80)))
    dropped = PicturePlace(page=1, box=Box(0, 0, 5, 5), digest="a bullet")

    result = crop_pictures(f"![]({SRC})", [dropped, _place(50, 50)], pdf)

    assert SRC not in result


def test_a_picture_with_no_known_place_is_left_as_it_was(tmp_path):
    pdf = _pdf(tmp_path / "a.pdf", _drawn(50, 50, clip=(50, 160, 100, 80)))

    assert crop_pictures(f"![]({SRC})", [], pdf) == f"![]({SRC})"


@pytest.mark.parametrize(
    ("rotation", "box", "size"),
    [
        (90, Box(30, 250, 230, 350), (80, 100)),
        (180, Box(250, 70, 350, 270), (100, 80)),
        (270, Box(70, 50, 270, 150), (80, 100)),
    ],
)
def test_a_cropped_picture_on_a_rotated_page(tmp_path, rotation, box, size):
    # The boxes are the ones OpenDataLoader gives for these pages.
    drawn = _drawn(50, 30, clip=(50, 140, 100, 80))
    pdf = _pdf(tmp_path / "a.pdf", drawn, rotation)
    place = PicturePlace(page=1, box=box, digest=picture_digest(SRC))

    [picture] = _pictures(crop_pictures(f"![]({SRC})", [place], pdf))

    assert picture.width / picture.height == size[0] / size[1]
    colours = picture.getcolors()
    assert colours is not None and {colour for _, colour in colours} == {RED}


def test_a_picture_the_page_hides_is_removed(tmp_path):
    hidden = _drawn(50, 50, clip=(300, 50, 50, 50)) + _drawn(500, 50)
    pdf = _pdf(tmp_path / "a.pdf", hidden)
    markdown = f"Before\n![]({SRC})\nMiddle\n![]({SRC})\nAfter"

    result = crop_pictures(markdown, [_place(50, 50), _place(500, 50)], pdf)

    assert result == "Before\n\nMiddle\n\nAfter"
