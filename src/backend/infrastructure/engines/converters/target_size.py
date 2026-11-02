"""Bounded search for a per-file size ceiling, verified against actual encoded bytes."""

import math
import shutil
from pathlib import Path

from domain.errors import ConversionError
from PIL import Image

from infrastructure.processes.execution import check_cancelled, report, warn
from infrastructure.storage.temporary_files import temporary_directory as TemporaryDirectory


def image(source, output, options, limit):
    from infrastructure.engines.converters import images
    from infrastructure.engines.converters.input_rotation import rotate_frames

    with Image.open(source) as probe:
        if getattr(probe, "n_frames", 1) > 1:
            raise ConversionError(
                "Для целевого размера выберите статичное изображение, без анимации.",
                code="target_image_static",
            )
    frame = rotate_frames(images.load_frames(source), options.rotation)[0]
    target = "jpg" if source.suffix.lower() in (".jpg", ".jpeg") else source.suffix[1:].lower()
    try:
        with TemporaryDirectory(prefix="size-", dir=output.parent) as temporary:
            candidate = Path(temporary) / ("candidate" + output.suffix)
            best_size = math.inf
            trials = 0

            def encode(bitmap, quality):
                nonlocal best_size, trials
                check_cancelled()
                trials += 1
                report(
                    None,
                    f"Подбираем размер изображения · попытка {trials}",
                    code="progress_image_trial",
                    parameters={"attempt": trials},
                )
                images.save_image(bitmap, candidate, target, options.model_copy(update={"quality": quality}))
                actual = candidate.stat().st_size
                if actual < best_size:
                    shutil.copyfile(candidate, output)
                    best_size = actual
                return actual

            # First preserve dimensions. PNG has no lossy quality control.
            high_size = encode(frame, 95)
            if high_size <= limit:
                return
            if target != "png":
                low_size = encode(frame, 20)
                if low_size <= limit:
                    low, high = 20, 95
                    for _ in range(6):
                        quality = (low + high + 1) // 2
                        actual = encode(frame, quality)
                        if actual <= limit:
                            # Keep the highest quality that fits, not simply the smallest candidate.
                            shutil.copyfile(candidate, output)
                            low = quality
                        else:
                            high = quality - 1
                    return
            else:
                low_size = high_size

            width, height = frame.size
            for _ in range(8):
                scale = min(0.85, math.sqrt(limit / max(low_size, 1)) * 0.9)
                width, height = max(1, int(width * scale)), max(1, int(height * scale))
                with frame.resize((width, height), Image.Resampling.LANCZOS) as smaller:
                    actual = encode(smaller, 65)
                low_size = actual
                if actual <= limit or width == height == 1:
                    break
            warn(
                "Для достижения целевого размера уменьшено разрешение изображения.",
                code="warning_image_resized",
            )
    finally:
        frame.close()


def media(source, output, options, limit):
    from domain.formats import AUDIO

    from infrastructure.engines.capabilities import ffmpeg
    from infrastructure.engines.converters import media as converter
    from infrastructure.engines.converters.media_probe import inspect

    executable = ffmpeg()
    if not executable:
        raise ConversionError(
            "Для сжатия медиа установите компонент FFmpeg.", code="target_media_engine_missing"
        )
    duration, streams = inspect(executable, source)
    if not duration or not math.isfinite(duration) or duration <= 0:
        raise ConversionError(
            "Не удалось определить длительность для расчёта целевого размера.",
            code="target_media_duration_missing",
        )
    extension = source.suffix[1:].lower()
    video = extension not in AUDIO
    tracks = sum(kind == "Audio" for kind, _ in streams) if video else 1
    budget = int(limit * 8 * 0.90 / duration)
    audio = max(32, min(128 if video else 320, budget // (max(1, tracks) * (5 if video else 1)) // 1000))
    bitrate = max(16_000, budget - audio * 1000 * tracks) if video else None
    settings = options.model_copy(
        update={
            "video_mode": "encode",
            "video_encoder": "cpu",
            "audio_bitrate": audio,
            "video_speed": "balanced",
        }
    )
    with TemporaryDirectory(prefix="size-media-", dir=output.parent) as temporary:
        candidate = Path(temporary) / ("candidate" + output.suffix)
        best_size = math.inf
        for attempt in range(3):
            check_cancelled()
            report(
                None,
                f"Подбираем битрейт · попытка {attempt + 1} из 3",
                code="progress_bitrate_trial",
                parameters={"attempt": attempt + 1, "total": 3},
            )
            converter.convert(source, candidate, extension, settings, video_bitrate=bitrate)
            actual = candidate.stat().st_size
            if actual < best_size:
                shutil.copyfile(candidate, output)
                best_size = actual
            if actual <= limit:
                break
            ratio = limit / actual * 0.9
            if video:
                bitrate = max(16_000, int(bitrate * ratio))
            settings = settings.model_copy(
                update={"audio_bitrate": max(32, int(settings.audio_bitrate * ratio))}
            )
    warn(
        "Для целевого размера медиа перекодировано с потерей качества. Проверьте дорожки и субтитры.",
        code="warning_media_target",
    )


def convert(source, output, options):
    limit = options.compression_target_bytes
    if (
        source.stat().st_size <= limit
        and not options.rotation
        and options.photo_metadata == "preserve"
        and options.color_profile == "preserve"
    ):
        shutil.copyfile(source, output)
        return [output]
    extension = source.suffix[1:].lower()
    if extension in {"png", "jpg", "jpeg", "webp"}:
        image(source, output, options, limit)
        if extension != "png":
            warn(
                "JPEG/WebP: для достижения целевого размера возможно снижение качества.",
                code="warning_image_target",
            )
    elif extension == "pdf":
        from infrastructure.engines.converters.compression import convert as compress

        compress(source, output, "pdf", options.model_copy(update={"compression_target_bytes": None}))
    else:
        media(source, output, options, limit)
    metadata_change = (
        options.rotation or options.photo_metadata != "preserve" or options.color_profile != "preserve"
    )
    if output.stat().st_size > source.stat().st_size and not metadata_change:
        shutil.copyfile(source, output)
    if output.stat().st_size > limit:
        warn(
            f"Целевой размер не достигнут: лимит {limit} байт, результат {output.stat().st_size} байт. "
            "Сохранён лучший найденный вариант; выберите больший лимит или другой формат.",
            code="warning_target_unmet",
            parameters={"limit": limit, "actual": output.stat().st_size},
        )
    return [output]
