"""Проверка потоков и реальной доступности аппаратного H.264 через FFmpeg."""

import re
from functools import lru_cache

from domain.errors import ConversionError

from infrastructure.processes.execution import Cancelled
from infrastructure.processes.runner import run

# Консервативная совместимость; окончательную проверку выполняет muxer FFmpeg.
COPY_CODECS = {
    "mp4": ({"h264", "hevc", "av1", "mpeg4"}, {"aac", "mp3", "ac3", "eac3", "alac"}, {"mov_text"}),
    "m4v": ({"h264", "mpeg4"}, {"aac", "mp3", "ac3"}, {"mov_text"}),
    "mov": (
        {"h264", "hevc", "mpeg4", "prores", "mjpeg"},
        {"aac", "mp3", "alac", "pcm_s16le", "pcm_s24le", "pcm_s32le"},
        {"mov_text"},
    ),
    "webm": ({"vp8", "vp9", "av1"}, {"opus", "vorbis"}, {"webvtt"}),
    "avi": ({"h264", "mpeg4", "mjpeg"}, {"mp3", "pcm_s16le"}, set()),
    "wmv": ({"wmv1", "wmv2", "wmv3", "vc1"}, {"wmav1", "wmav2", "mp3", "pcm_s16le"}, set()),
    "mpeg": ({"mpeg1video", "mpeg2video"}, {"mp2", "mp3", "ac3"}, set()),
    "mpg": ({"mpeg1video", "mpeg2video"}, {"mp2", "mp3", "ac3"}, set()),
    "3gp": ({"h263", "h264", "mpeg4"}, {"aac", "amr_nb", "amr_wb"}, set()),
}


def inspect(executable, source):
    result = run(
        [executable, "-hide_banner", "-protocol_whitelist", "file,pipe", "-i", str(source)],
        check=False,
        timeout=30,
    )
    text = result.stderr.decode(errors="replace")
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    duration = int(match[1]) * 3600 + int(match[2]) * 60 + float(match[3]) if match else None
    streams = re.findall(
        r"^\s*Stream #\d+:\d+.*?: (Video|Audio|Subtitle|Attachment|Data): ([\w]+)", text, re.M
    )
    if not streams:
        raise ConversionError(
            "Не удалось прочитать медиаданные. Файл повреждён или имеет неверное расширение.",
            code="media_read_failed",
        )
    return duration, streams


def can_copy(target, streams):
    if not any(kind == "Video" for kind, _ in streams):
        return False
    if target == "mkv":
        return all(kind in ("Video", "Audio", "Subtitle", "Attachment") for kind, _ in streams)
    allowed = COPY_CODECS.get(target)
    if allowed is None:
        return False
    by_type = dict(zip(("Video", "Audio", "Subtitle"), allowed, strict=True))
    return all(codec in by_type.get(kind, set()) for kind, codec in streams)


@lru_cache(maxsize=4)
def hardware_h264(executable):
    try:
        result = run([executable, "-hide_banner", "-encoders"], check=False, timeout=10)
    except Cancelled:
        raise
    except ConversionError:
        return None
    listing = result.stdout.decode(errors="replace")
    for encoder in ("h264_nvenc", "h264_qsv", "h264_amf"):
        if not re.search(r"\b" + encoder + r"\b", listing):
            continue
        try:
            probe = run(
                [
                    executable,
                    "-v",
                    "error",
                    "-nostdin",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=black:s=128x128:r=30",
                    "-frames:v",
                    "1",
                    "-an",
                    "-pix_fmt",
                    "nv12",
                    "-c:v",
                    encoder,
                    "-f",
                    "null",
                    "-",
                ],
                check=False,
                timeout=10,
            )
            if probe.returncode == 0:
                return encoder
        except Cancelled:
            raise
        except ConversionError:
            continue
    return None


def h264_arguments(encoder, speed, quality):
    crf = str(round(35 - quality * 0.17))
    if encoder == "h264_nvenc":
        return [
            "-c:v",
            encoder,
            "-preset",
            {"fast": "p1", "balanced": "p4", "quality": "p7"}[speed],
            "-rc",
            "vbr",
            "-cq",
            crf,
            "-b:v",
            "0",
            "-pix_fmt",
            "nv12",
        ]
    if encoder == "h264_qsv":
        return [
            "-c:v",
            encoder,
            "-preset",
            {"fast": "veryfast", "balanced": "medium", "quality": "veryslow"}[speed],
            "-global_quality",
            crf,
            "-pix_fmt",
            "nv12",
        ]
    if encoder == "h264_amf":
        return [
            "-c:v",
            encoder,
            "-quality",
            {"fast": "speed", "balanced": "balanced", "quality": "quality"}[speed],
            "-rc",
            "cqp",
            "-qp_i",
            crf,
            "-qp_p",
            crf,
            "-pix_fmt",
            "nv12",
        ]
    return [
        "-c:v",
        "libx264",
        "-preset",
        {"fast": "veryfast", "balanced": "fast", "quality": "slow"}[speed],
        "-crf",
        crf,
        "-pix_fmt",
        "yuv420p",
    ]
