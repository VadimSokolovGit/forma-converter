"""Non-destructive per-input quarter turns; temporary PDF keeps vector content."""

from contextlib import contextmanager
from pathlib import Path

from infrastructure.storage.temporary_files import temporary_directory as TemporaryDirectory


def rotate_frames(frames, angle):
    if not angle:
        return frames
    result = []
    for frame in frames:
        rotated = frame.rotate(-angle, expand=True)
        result.append(rotated)
        frame.close()
    return result


@contextmanager
def prepared_source(source, options):
    if (
        source.suffix.lower() != ".pdf"
        or not options.rotation
        or options.operation not in ("convert", "compress")
    ):
        yield source, options
        return
    from pypdf import PdfWriter

    from infrastructure.engines.converters.pdf import reader

    with TemporaryDirectory(prefix="forma-rotation-") as temporary:
        rotated = Path(temporary) / source.name
        document = reader(source)
        with PdfWriter() as writer:
            writer.append(document)
            if document.metadata:
                writer.add_metadata(document.metadata)
            for page in writer.pages:
                page.rotate(options.rotation)
            writer.write(rotated)
        yield rotated, options.model_copy(update={"rotation": 0})
