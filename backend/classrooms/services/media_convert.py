"""FFmpeg media conversion helpers for Telegram audio (.mp3) and video (.mp4) delivery."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

VALID_MODES = ('audio', 'video', 'both', 'auto')
TELEGRAM_MEDIA_MAX_BYTES = 49 * 1024 * 1024


class MediaConversionUnavailable(RuntimeError):
    """Raised when ffmpeg is not installed or accessible in the runtime environment."""


class MediaConversionError(RuntimeError):
    """Raised when ffmpeg fails to transcode a recording."""


class MediaTooLargeError(RuntimeError):
    """Raised when a converted file exceeds Telegram Bot API upload limits."""


def has_ffmpeg():
    return shutil.which('ffmpeg') is not None


def _run_command(cmd, timeout):
    try:
        return subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaConversionError('Faylni qayta ishlash vaqti tugadi.') from exc
    except OSError as exc:
        raise MediaConversionUnavailable('Serverda FFmpeg ishga tushmadi.') from exc


def probe_media(source_path):
    """Inspect basic stream metadata using ffprobe when available."""
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        return {'has_video': None, 'has_audio': None, 'duration': None, 'width': None, 'height': None}
    proc = _run_command(
        [
            ffprobe,
            '-v', 'error',
            '-show_entries', 'stream=codec_type,width,height:format=duration',
            '-of', 'json',
            str(source_path),
        ],
        timeout=30,
    )
    if proc.returncode != 0:
        return {'has_video': None, 'has_audio': None, 'duration': None, 'width': None, 'height': None}
    try:
        data = json.loads(proc.stdout.decode('utf-8', errors='replace') or '{}')
    except ValueError:
        return {'has_video': None, 'has_audio': None, 'duration': None, 'width': None, 'height': None}
    streams = data.get('streams') or []
    video = next((s for s in streams if s.get('codec_type') == 'video'), None)
    audio = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    duration = None
    raw_duration = (data.get('format') or {}).get('duration')
    if raw_duration is not None:
        try:
            parsed = float(raw_duration)
            if parsed > 0:
                duration = int(round(parsed))
        except (TypeError, ValueError):
            duration = None
    return {
        'has_video': bool(video),
        'has_audio': bool(audio),
        'duration': duration,
        'width': int(video['width']) if video and video.get('width') else None,
        'height': int(video['height']) if video and video.get('height') else None,
    }


def _check_size(path, label):
    size = os.path.getsize(path)
    if size <= 0:
        raise MediaConversionError(f'{label} fayli bo‘sh chiqdi.')
    if size > TELEGRAM_MEDIA_MAX_BYTES:
        raise MediaTooLargeError(f'{label} hajmi Telegram chegarasidan (50 MB) oshib ketdi.')
    return size


def _base_stem(filename):
    stem = Path(filename or 'lesson').stem.strip()
    clean = ''.join(ch for ch in stem if ch.isalnum() or ch in ('-', '_'))[:96]
    return clean or 'lesson'


def convert_to_mp3(source_path, target_path, timeout=180):
    if not has_ffmpeg():
        raise MediaConversionUnavailable('Serverda FFmpeg o‘rnatilmagan. Audio MP3 formatga o‘girilmaydi.')
    cmd = [
        'ffmpeg', '-y', '-nostdin', '-v', 'error',
        '-i', str(source_path),
        '-vn',
        '-ac', '1',
        '-ar', '44100',
        '-codec:a', 'libmp3lame',
        '-b:a', '96k',
        '-threads', '1',
        str(target_path),
    ]
    proc = _run_command(cmd, timeout=timeout)
    if proc.returncode != 0 or not Path(target_path).exists():
        raise MediaConversionError('Audio faylni MP3 formatga o‘girib bo‘lmadi.')
    return _check_size(target_path, 'MP3 audio')


def convert_to_mp4(source_path, target_path, timeout=300):
    if not has_ffmpeg():
        raise MediaConversionUnavailable('Serverda FFmpeg o‘rnatilmagan. Video MP4 formatga o‘girilmaydi.')
    # Ensure even dimensions for H.264 yuv420p and faststart for inline Telegram streaming.
    vf = "scale='min(1280,iw)':'min(720,ih)':force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2"
    cmd = [
        'ffmpeg', '-y', '-nostdin', '-v', 'error',
        '-i', str(source_path),
        '-map', '0:v:0',
        '-map', '0:a:0?',
        '-vf', vf,
        '-c:v', 'libx264',
        '-preset', 'veryfast',
        '-crf', '28',
        '-pix_fmt', 'yuv420p',
        '-c:a', 'aac',
        '-b:a', '96k',
        '-ac', '1',
        '-movflags', '+faststart',
        '-threads', '1',
        str(target_path),
    ]
    proc = _run_command(cmd, timeout=timeout)
    if proc.returncode != 0 or not Path(target_path).exists():
        raise MediaConversionError('Video faylni MP4 formatga o‘girib bo‘lmadi.')
    return _check_size(target_path, 'MP4 video')


def resolve_mode(mode, probe):
    normalized = (mode or 'auto').strip().lower()
    if normalized == 'auto':
        if probe.get('has_video'):
            return 'video'
        return 'audio'
    return normalized


def build_telegram_media(source_path, filename, mode='auto', out_dir=None, fallback_duration=None):
    """Convert one uploaded recording into Telegram-ready MP3 and/or MP4 artifacts."""
    if not has_ffmpeg():
        raise MediaConversionUnavailable('Serverda FFmpeg o‘rnatilmagan. MP3/MP4 konvertatsiyasi ishlamaydi.')
    source_meta = probe_media(source_path)
    effective_mode = resolve_mode(mode, source_meta)
    stem = _base_stem(filename)
    work_dir = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix='lesson-media-'))
    items = []
    if effective_mode in ('audio', 'both'):
        mp3_path = work_dir / f'{stem}.mp3'
        size = convert_to_mp3(source_path, mp3_path)
        mp3_meta = probe_media(mp3_path)
        items.append({
            'kind': 'audio',
            'path': str(mp3_path),
            'filename': f'{stem}.mp3',
            'size': size,
            'duration': mp3_meta.get('duration') or source_meta.get('duration') or fallback_duration,
            'width': None,
            'height': None,
        })
    if effective_mode in ('video', 'both'):
        mp4_path = work_dir / f'{stem}.mp4'
        size = convert_to_mp4(source_path, mp4_path)
        mp4_meta = probe_media(mp4_path)
        items.append({
            'kind': 'video',
            'path': str(mp4_path),
            'filename': f'{stem}.mp4',
            'size': size,
            'duration': mp4_meta.get('duration') or source_meta.get('duration') or fallback_duration,
            'width': mp4_meta.get('width') or source_meta.get('width'),
            'height': mp4_meta.get('height') or source_meta.get('height'),
        })
    return effective_mode, items
