import base64
import io
import json

import numpy as np
from PIL import Image, ImageDraw

from app.scan_editor import ScanSettings
from app.scan_processing import deskew_angle, process


def encoded(image):
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def decoded(result):
    return Image.open(io.BytesIO(base64.b64decode(result["image"].split(",")[1])))


def document():
    image = Image.new("RGB", (1000, 800), "white")
    draw = ImageDraw.Draw(image)
    for y in range(180, 600, 45):
        for x in range(160, 800, 85):
            draw.rectangle((x, y, x + 65, y + 10), fill="black")
    return image


def test_blank_scan_preserves_legacy_notes_and_coded_notes_through_worker(client):
    content = encoded(Image.new("RGB", (96, 64), "white"))
    response = client.post("/api/editor/scan", files={"file": ("Настройки.png", content)},
                           data={"settings": json.dumps({"crop_margins": True,
                                "remove_shadows": False, "contrast": False})})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["notes"] == [
        "Наклон не определён надёжно. При необходимости задайте угол вручную.",
        "Область с текстом не найдена: поля не обрезаны.",
    ]
    assert [info["code"] for info in result["note_info"]] == ["scan_angle_uncertain", "scan_text_not_found"]
    assert (result["width"], result["height"], result["angle"]) == (96, 64, 0)


def test_auto_deskew_corrects_known_inclination():
    image = document().rotate(6, expand=True, fillcolor="white")
    result = process(encoded(image), ScanSettings(remove_shadows=False, contrast=False))
    assert abs(result["angle"] + 6) < 1
    with decoded(result) as corrected:
        remaining, confident = deskew_angle(np.asarray(corrected.convert("L")))
        assert confident and abs(remaining) < 1


def test_shadows_are_evened_without_destroying_ink():
    gradient = np.linspace(140, 250, 1000).astype(np.uint8)
    paper = np.tile(gradient, (800, 1))
    image = Image.fromarray(paper).convert("RGB")
    draw = ImageDraw.Draw(image)
    draw.rectangle((300, 300, 700, 310), fill="black")
    result = process(encoded(image), ScanSettings(auto_deskew=False, contrast=False))
    with decoded(result) as cleaned:
        array = np.asarray(cleaned.convert("L"))
        assert array[100, 100:900].std() < paper[100, 100:900].std() / 2
        assert array[305, 500] < 30


def test_crop_and_black_white_are_explicit():
    result = process(
        encoded(document()),
        ScanSettings(
            auto_deskew=False, crop_margins=True, remove_shadows=False, mode="bw"
        ),
    )
    assert result["width"] < 1000 and result["height"] < 800
    with decoded(result) as image:
        assert set(np.unique(np.asarray(image))) <= {0, 255}


def test_blank_page_does_not_get_guessed_rotation():
    result = process(
        encoded(Image.new("RGB", (200, 150), "white")), ScanSettings(crop_margins=True)
    )
    assert result["angle"] == 0 and result["width"] == 200 and result["height"] == 150
    assert result["notes"]


def test_api_and_invalid_parameters(client):
    content = encoded(document())
    response = client.post(
        "/api/editor/scan",
        files={"file": ("scan.png", content)},
        data={"settings": json.dumps({"auto_deskew": False, "angle": 2})},
    )
    assert response.status_code == 200, response.text
    assert response.json()["angle"] == 2
    invalid = client.post(
        "/api/editor/scan",
        files={"file": ("scan.png", content)},
        data={"settings": '{"angle":999}'},
    )
    assert invalid.status_code == 422
    corrupt = client.post("/api/editor/scan", files={"file": ("bad.png", b"bad")})
    assert corrupt.status_code == 400
