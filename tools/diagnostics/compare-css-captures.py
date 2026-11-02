"""Compare geometry/computed styles exactly and quantify screenshot raster noise."""

import json
from pathlib import Path

from PIL import Image, ImageChops


def main():
    before, after = Path("storage/css-baseline"), Path("storage/css-candidate")
    states, exact_images, changes, raster = 0, 0, [], []
    for source in before.glob("*-*.json"):
        target = after / source.name
        if not target.exists():
            raise AssertionError(f"Missing state: {source.name}")
        original = json.loads(source.read_text(encoding="utf-8"))
        candidate = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(original, list):
            continue
        states += 1
        if original != candidate:
            changes.append(source.stem)
        with Image.open(source.with_suffix(".png")) as a, Image.open(target.with_suffix(".png")) as b:
            if a.size != b.size:
                changes.append(source.stem + ": image size")
                continue
            difference = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
            pixels = sum(value != (0, 0, 0) for value in difference.get_flattened_data())
            if not pixels:
                exact_images += 1
            else:
                maximum = max(high for low, high in difference.getextrema())
                raster.append(dict(state=source.stem, pixels=pixels, maximum_channel_delta=maximum))
                if pixels > a.width * a.height * .0001 or maximum > 10:
                    changes.append(source.stem + ": pixels")
    report = dict(states=states, exact_images=exact_images, changes=changes, raster_differences=raster)
    (after / "comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    assert states == 42 and not changes, "The visual reference changed"


if __name__ == "__main__":
    main()
