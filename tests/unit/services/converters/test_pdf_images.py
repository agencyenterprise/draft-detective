import base64
import io

from PIL import Image, ImageDraw

from lib.services.converters.pdf_images import drop_decorative_images, flatten_on_white


def _embedded(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return f"![](data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode()})"


def _chart(size: tuple[int, int]) -> Image.Image:
    image = Image.new("RGB", size, "white")
    ImageDraw.Draw(image).line((0, 0, *size), fill="black", width=2)
    return image


def test_keeps_a_figure_and_the_text_around_it():
    markdown = f"Before\n{_embedded(_chart((400, 300)))}\nAfter"

    assert drop_decorative_images(markdown) == markdown


def test_keeps_a_colour_figure_whose_greys_are_alike():
    figure = Image.new("RGB", (400, 300), "red")
    figure.paste("blue", (100, 100, 300, 200))
    markdown = _embedded(figure)

    assert drop_decorative_images(markdown) == markdown


def test_drops_tiny_pictures_without_moving_any_line():
    markdown = (
        f"Before\n{_embedded(_chart((400, 22)))}\nText {_embedded(_chart((9, 9)))}"
    )

    assert drop_decorative_images(markdown) == "Before\n\nText "


def test_drops_blank_boxes_and_transparent_shadows():
    blank = _embedded(Image.new("RGB", (400, 300), "lightblue"))
    # Black under 40% opacity: a grey box on the page, though its pixels are black.
    shadow = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 102), (20, 20, 380, 280))

    assert drop_decorative_images(blank + _embedded(shadow)) == ""


def test_keeps_a_picture_it_cannot_read():
    markdown = "![](data:image/png;base64,AAAA)"

    assert drop_decorative_images(markdown) == markdown


def test_a_transparent_figure_is_put_on_white():
    figure = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
    ImageDraw.Draw(figure).line((0, 0, 400, 300), fill="black", width=2)

    result = flatten_on_white(f"Before\n{_embedded(figure)}\nAfter")

    assert result.startswith("Before\n![](") and result.endswith(")\nAfter")
    data = result.split("base64,")[1].split(")")[0]
    flat = Image.open(io.BytesIO(base64.b64decode(data)))
    assert flat.mode == "RGB"
    assert flat.getpixel((399, 0)) == (255, 255, 255)
    assert flat.getpixel((200, 150)) == (0, 0, 0)


def test_an_opaque_figure_is_left_as_it_was():
    markdown = _embedded(_chart((400, 300)))

    assert flatten_on_white(markdown) == markdown
