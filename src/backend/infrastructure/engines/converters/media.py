from pathlib import Path

from domain.errors import ConversionError
from domain.formats import AUDIO
from domain.models import Options

from infrastructure.engines.capabilities import ffmpeg
from infrastructure.engines.converters.media_probe import can_copy, h264_arguments, hardware_h264, inspect
from infrastructure.engines.media_progress import MediaEstimate
from infrastructure.processes.execution import report, warn
from infrastructure.processes.runner import run
from infrastructure.processes.timeouts import MEDIA_TIMEOUT, ProgressWatchdog

AUDIO_CODECS = {
    "mp3": ["-c:a", "libmp3lame", "-b:a", "192k"],
    "wav": ["-c:a", "pcm_s16le"],
    "flac": ["-c:a", "flac"],
    "aac": ["-c:a", "aac", "-b:a", "192k"],
    "ogg": ["-c:a", "libvorbis", "-q:a", "5"],
    "m4a": ["-c:a", "aac", "-b:a", "192k"],
    "opus": ["-c:a", "libopus", "-b:a", "128k"],
    "aiff": ["-c:a", "pcm_s16be"],
    "wma": ["-c:a", "wmav2", "-b:a", "192k"],
}


def audio_arguments(target, options):
    codec = AUDIO_CODECS[target]
    if target in ("wav", "flac", "aiff"):
        return codec
    return codec[:2] + ["-b:a", f"{options.audio_bitrate}k"]


def video_filter(options):
    height = f"min(ih\\,{options.video_max_height})" if options.video_max_height else "ih"
    filters = [f"scale=-2:trunc({height}/2)*2"]
    if options.video_fps:
        filters.append(f"fps={options.video_fps}")
    return ",".join(filters)


def convert(source: Path, output: Path, target: str, options: Options, *, video_bitrate=None) -> list[Path]:
    executable = ffmpeg()
    if not executable:
        from infrastructure.installation import component_hint, component_hint_info

        info = component_hint_info("media")
        raise ConversionError(
            component_hint("Аудио и видео — FFmpeg"), code=info["code"], parameters=info["parameters"]
        )
    report(None, "Читаем длительность медиа", code="progress_media_duration")
    duration, streams = inspect(executable, source)
    progress_file = output.parent / "ffmpeg-progress.txt"
    watchdog = ProgressWatchdog()
    estimate = MediaEstimate()
    base = [
        executable,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-y",
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        str(source),
    ]

    def update_progress():
        try:
            values = dict(
                line.split("=", 1) for line in progress_file.read_text().splitlines() if "=" in line
            )
            elapsed = max(0, int(values.get("out_time_us", "0"))) / 1_000_000
            watchdog.observe(0, elapsed)
            detail = f"Обработано {elapsed:.1f} из {duration:.1f} с" if duration else "Обрабатываем медиа"
            eta = estimate.observe(elapsed, duration)
            report(
                min(0.99, elapsed / duration) if duration else None,
                detail,
                media_elapsed=min(elapsed, duration) if duration else elapsed,
                media_duration=duration,
                eta_seconds=eta,
                code="progress_media_processed" if duration else "progress_media_processing",
                parameters={"elapsed": f"{elapsed:.1f}", "duration": f"{duration:.1f}"} if duration else {},
            )
        except (OSError, ValueError):
            pass
        watchdog.check()

    def execute(arguments, check=True):
        nonlocal watchdog, estimate
        watchdog = ProgressWatchdog()
        estimate = MediaEstimate()
        report(None, "Запускаем обработку медиа", code="progress_media_start")
        progress_file.unlink(missing_ok=True)
        return run(
            [*arguments, "-progress", str(progress_file), "-nostats", str(output)],
            check=check,
            timeout=MEDIA_TIMEOUT,
            on_poll=update_progress,
        )

    video = target not in (*AUDIO, "gif")
    transforms = bool(
        options.video_max_height or options.video_fps or options.quality != 90 or options.audio_bitrate != 192
    )
    if video and options.video_mode != "encode" and not (options.video_mode == "auto" and transforms):
        compatible = can_copy(target, streams)
        if compatible:
            report(None, "Копируем потоки без перекодирования", code="progress_media_copy")
            copy = [*base, "-map", "0", "-map_metadata", "0", "-map_chapters", "0", "-c", "copy"]
            if target in ("mp4", "mov", "m4v"):
                copy += ["-movflags", "+faststart"]
            result = execute(copy, check=False)
            if result.returncode == 0 and output.is_file() and output.stat().st_size:
                report(1, "Готово без перекодирования и потери качества", code="progress_media_copied")
                return [output]
            output.unlink(missing_ok=True)
        if options.video_mode == "copy":
            raise ConversionError(
                "Кодеки или дополнительные потоки несовместимы с контейнером. "
                "Выберите автоматический режим, перекодирование или другой формат.",
                code="media_copy_incompatible",
            )
        if compatible:
            warn(
                "Контейнер не принял исходные потоки. Видео перекодировано вместо прямого копирования.",
                code="warning_container_fallback",
            )
    args = [*base, "-threads", "2"]
    encoder = None
    if target in AUDIO:
        args += ["-map", "0:a:0", "-vn", *audio_arguments(target, options)]
    elif target == "gif":
        height = options.video_max_height
        scale = f"scale=-2:min(ih\\,{height}):flags=lanczos" if height else "scale=640:-1:flags=lanczos"
        args += ["-an", "-vf", f"fps={options.video_fps or 12},{scale}", "-loop", "0"]
    else:
        args += [
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-map_metadata",
            "0",
            "-map_chapters",
            "0",
            "-vf",
            video_filter(options),
        ]
        if any(kind in ("Subtitle", "Attachment", "Data") for kind, _ in streams):
            warn(
                "При перекодировании сохраняются видео и звуковые дорожки. "
                "Субтитры, вложения и служебные потоки в этот результат не перенесены. "
                "Для полного сохранения попробуйте MKV без перекодирования.",
                code="warning_media_streams",
            )
        if sum(kind == "Video" for kind, _ in streams) > 1:
            warn("При перекодировании сохранена первая видеодорожка.", code="warning_first_video")
        if target == "webm":
            args += [
                "-c:v",
                "libvpx-vp9",
                "-crf",
                str(round(45 - options.quality * 0.30)),
                "-b:v",
                "0",
                "-row-mt",
                "1",
                "-cpu-used",
                {"fast": "6", "balanced": "4", "quality": "1"}[options.video_speed],
                "-c:a",
                "libopus",
            ]
        elif target in ("avi", "wmv", "mpeg", "mpg", "3gp"):
            codec = "wmv2" if target == "wmv" else "mpeg2video" if target in ("mpeg", "mpg") else "mpeg4"
            args += [
                "-c:v",
                codec,
                "-q:v",
                str(round(12 - options.quality * 0.10)),
                "-c:a",
                "wmav2" if target == "wmv" else "aac",
            ]
            if target in ("mpeg", "mpg"):
                args[-1] = "mp2"
            args += [
                "-mbd",
                {"fast": "simple", "balanced": "bits", "quality": "rd"}[options.video_speed],
                "-trellis",
                "1" if options.video_speed == "quality" else "0",
            ]
        else:
            if options.video_encoder == "auto":
                report(None, "Проверяем аппаратный кодировщик", code="progress_encoder_check")
                encoder = hardware_h264(executable)
                if not encoder:
                    warn(
                        "Аппаратный кодировщик недоступен. Видео обработано процессором.",
                        code="warning_hardware_unavailable",
                    )
            args += [
                *h264_arguments(encoder, options.video_speed, options.quality),
                "-c:a",
                "aac",
                "-b:a",
                f"{options.audio_bitrate}k",
            ]
            if target in ("mp4", "mov", "m4v"):
                args += ["-movflags", "+faststart"]

        if target in ("webm", "avi", "wmv", "mpeg", "mpg", "3gp"):
            args += ["-b:a", f"{options.audio_bitrate}k"]

    if video_bitrate:
        # A quality-based CRF would override the bitrate budget. Use ABR with a bounded buffer.
        for flag in ("-crf", "-cq", "-global_quality"):
            while flag in args:
                index = args.index(flag)
                del args[index : index + 2]
        if "-b:v" in args:
            args[args.index("-b:v") + 1] = str(video_bitrate)
        else:
            args += ["-b:v", str(video_bitrate)]
        args += ["-maxrate", str(video_bitrate), "-bufsize", str(video_bitrate * 2)]

    report(
        None,
        f"Кодируем видео · {encoder or 'CPU'}" if video else "Кодируем медиа",
        code="progress_video_encode" if video else "progress_media_encode",
        parameters={"encoder": encoder or "CPU"} if video else {},
    )
    result = execute(args, check=not encoder)
    if encoder and result.returncode:
        warn(
            "Аппаратное кодирование не удалось для этого файла. Видео повторно обработано процессором.",
            code="warning_hardware_failed",
        )
        output.unlink(missing_ok=True)
        hardware = h264_arguments(encoder, options.video_speed, options.quality)
        position = args.index("-c:v")
        args[position : position + len(hardware)] = h264_arguments(None, options.video_speed, options.quality)
        report(None, "Повторяем кодирование · CPU", code="progress_cpu_retry")
        execute(args)
    report(1, "Медиа преобразовано", code="progress_media_done")
    return [output]
