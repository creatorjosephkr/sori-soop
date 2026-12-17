"""Output sample-peak control and RIFF INFO metadata shared by both local music engines."""
import math
import wave
from array import array
from pathlib import Path
import sys

DEFAULT_PEAK_DB = -8
APP_NAME = '소리숲 (Sori Soop)'
APP_AUTHOR = '크리에이터 요셉 (CREATOR JOSEPH)'
APP_URL = 'https://blog.naver.com/josephk1010'


def get_app_version():
    try:
        from app_paths import ROOT
        v_file = ROOT / 'VERSION'
        if v_file.is_file():
            return v_file.read_text(encoding='utf-8').strip()
    except Exception:
        pass
    try:
        v_file = Path(__file__).resolve().parent / 'VERSION'
        if v_file.is_file():
            return v_file.read_text(encoding='utf-8').strip()
    except Exception:
        pass
    return '1.3.9'


def validate_peak_db(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not -24 <= value <= 0:
        raise ValueError('최대 게인은 -24~0dB 범위의 숫자로 설정하세요.')
    return value


def limit_peak(audio, peak_db=DEFAULT_PEAK_DB):
    import numpy as np
    validate_peak_db(peak_db)
    audio = np.asarray(audio, dtype=np.float32)
    if audio.size == 0 or not np.isfinite(audio).all():
        raise ValueError('오디오에 비어 있거나 유효하지 않은 값이 있습니다.')
    peak = float(np.max(np.abs(audio)))
    # Reserve one PCM16 quantization step so rounding cannot exceed the ceiling.
    ceiling = max(0, 10 ** (peak_db / 20) - 1 / 32768)
    scale = min(1.0, ceiling / peak) if peak else 1.0
    return audio * scale


def write_wav(path, audio, rate, peak_db=DEFAULT_PEAK_DB, channels_first=True, title=None):
    import soundfile as sf
    limited = limit_peak(audio, peak_db)
    if channels_first and limited.ndim == 2:
        limited = limited.T
    sf.write(str(path), limited, rate, subtype='PCM_16')
    apply_wav_metadata(path, title=title)


def apply_wav_metadata(path, title=None, artist=APP_NAME, software=None, comment=f'소리숲 제작: {APP_AUTHOR} | 앱 제공 URL: {APP_URL}'):
    from audio_export import build_id3v2
    path = Path(path)
    if not path.is_file():
        return
    software = software or f'{APP_NAME} v{get_app_version()}'
    raw = path.read_bytes()
    if len(raw) < 12 or raw[:4] != b'RIFF' or raw[8:12] != b'WAVE':
        return
    pos = 12
    chunks = []
    while pos < len(raw):
        if pos + 8 > len(raw):
            break
        cid = raw[pos:pos+4]
        csize = int.from_bytes(raw[pos+4:pos+8], 'little')
        total_size = 8 + csize + (csize % 2)
        cdata = raw[pos:pos+total_size]
        if (cid == b'LIST' and raw[pos+8:pos+12] == b'INFO') or cid in (b'id3 ', b'ID3 '):
            pos += total_size
            continue
        chunks.append(cdata)
        pos += total_size

    # 1) ID3v2 chunk in RIFF (UTF-16 with BOM for macOS Finder / modern DAWs)
    id3_data = build_id3v2(title=title)
    id3_chunk = b'id3 ' + len(id3_data).to_bytes(4, 'little') + id3_data
    if len(id3_data) % 2 == 1:
        id3_chunk += b'\x00'
    chunks.append(id3_chunk)

    # 2) Standard RIFF LIST INFO chunk (Windows Explorer decodes LIST/INFO as CP949 on Korean Windows)
    subchunks = []
    meta = {'INAM': title, 'IART': artist, 'ISFT': software, 'ICMT': comment}
    for key, val in meta.items():
        if not val:
            continue
        encoded = str(val).encode('cp949', errors='replace') + b'\x00'
        chunk = key.encode('ascii') + len(encoded).to_bytes(4, 'little') + encoded
        if len(encoded) % 2 == 1:
            chunk += b'\x00'
        subchunks.append(chunk)
    body = b'INFO' + b''.join(subchunks)
    info_chunk = b'LIST' + len(body).to_bytes(4, 'little') + body
    chunks.append(info_chunk)

    new_riff_body = b'WAVE' + b''.join(chunks)
    new_raw = b'RIFF' + len(new_riff_body).to_bytes(4, 'little') + new_riff_body
    path.write_bytes(new_raw)


def wav_peak_db(path):
    peak = 0
    with wave.open(str(path), 'rb') as stream:
        if stream.getsampwidth() != 2:
            raise ValueError('최대 피크 검증에는 PCM16 WAV가 필요합니다.')
        while raw := stream.readframes(65536):
            values = array('h', raw)
            if sys.byteorder != 'little':
                values.byteswap()
            peak = max(peak, abs(min(values, default=0)), abs(max(values, default=0)))
    return 20 * math.log10(peak / 32768) if peak else None


def _parse_wav_chunks(raw):
    import struct
    if len(raw) < 12 or raw[:4] != b'RIFF' or raw[8:12] != b'WAVE':
        raise ValueError('유효한 WAV 파일이 아닙니다.')
    pos = 12
    fmt_info = None
    data_bytes = None
    while pos + 8 <= len(raw):
        cid = raw[pos:pos+4]
        csize = int.from_bytes(raw[pos+4:pos+8], 'little')
        body = raw[pos+8:pos+8+csize]
        if cid == b'fmt ' and len(body) >= 16:
            audio_fmt, channels, sample_rate, _, _, bits_per_sample = struct.unpack_from('<HHIIHH', body, 0)
            if audio_fmt == 0xFFFE and len(body) >= 26:
                audio_fmt = struct.unpack_from('<H', body, 24)[0]
            fmt_info = (audio_fmt, channels, sample_rate, bits_per_sample)
        elif cid == b'data':
            data_bytes = body
        pos += 8 + csize + (csize % 2)
    if fmt_info is None or data_bytes is None:
        raise ValueError('WAV 헤더(fmt/data)를 읽지 못했습니다.')
    return fmt_info, data_bytes


def limit_wav_peak_pcm16(src_path, dst_path, peak_db=DEFAULT_PEAK_DB, title=None):
    """Pure-stdlib WAV-to-PCM16 converter and sample-peak limiter (16/24/32-bit PCM & 32/64-bit float)."""
    validate_peak_db(peak_db)
    src = Path(src_path)
    dst = Path(dst_path)
    (audio_fmt, channels, sample_rate, bps), raw = _parse_wav_chunks(src.read_bytes())
    ceiling_norm = max(0.0, 10 ** (peak_db / 20) - 1.0 / 32768.0)

    pcm16_bytes = None
    if audio_fmt == 1 and bps in (16, 24, 32):
        sampwidth = bps // 8
        try:
            import audioop
            full_scale = float(1 << (bps - 1))
            peak = audioop.max(raw, sampwidth)
            scale = min(1.0, (ceiling_norm * full_scale) / peak) if peak else 1.0
            if sampwidth == 2:
                pcm16_bytes = audioop.mul(raw, 2, scale) if scale < 1.0 else raw
            else:
                scaled = audioop.mul(raw, sampwidth, scale) if scale < 1.0 else raw
                pcm16_bytes = audioop.lin2lin(scaled, sampwidth, 2)
        except ImportError:
            if bps == 16:
                samples = array('h', raw)
                if sys.byteorder != 'little':
                    samples.byteswap()
                peak = max(abs(min(samples, default=0)), abs(max(samples, default=0)))
                ceiling = ceiling_norm * 32768.0
                if peak and peak > ceiling:
                    scale = ceiling / peak
                    samples = array('h', (max(-32768, min(32767, int(round(v * scale)))) for v in samples))
            elif bps == 24:
                n = len(raw) // 3
                mv = memoryview(raw)
                ints = [int.from_bytes(mv[i*3:(i+1)*3], 'little', signed=True) for i in range(n)]
                peak = max((abs(v) for v in ints), default=0)
                scale = min(1.0, (ceiling_norm * 8388608.0) / peak) if peak else 1.0
                factor = scale / 256.0
                samples = array('h', (max(-32768, min(32767, int(round(v * factor)))) for v in ints))
            else:  # 32-bit PCM
                ints = array('i', raw)
                if sys.byteorder != 'little':
                    ints.byteswap()
                peak = max(abs(min(ints, default=0)), abs(max(ints, default=0)))
                scale = min(1.0, (ceiling_norm * 2147483648.0) / peak) if peak else 1.0
                factor = scale / 65536.0
                samples = array('h', (max(-32768, min(32767, int(round(v * factor)))) for v in ints))
            if sys.byteorder != 'little':
                samples.byteswap()
            pcm16_bytes = samples.tobytes()
    elif audio_fmt == 3 and bps in (32, 64):
        floats = array('f' if bps == 32 else 'd', raw)
        if sys.byteorder != 'little':
            floats.byteswap()
        peak = max((abs(v) for v in floats if math.isfinite(v)), default=0.0)
        scale = min(1.0, ceiling_norm / peak) if peak else 1.0
        factor = scale * 32767.0
        samples = array('h', (max(-32768, min(32767, int(round((v if math.isfinite(v) else 0.0) * factor)))) for v in floats))
        if sys.byteorder != 'little':
            samples.byteswap()
        pcm16_bytes = samples.tobytes()
    else:
        raise ValueError(f'지원하지 않는 WAV 형식입니다 (format={audio_fmt}, bits={bps}).')

    with wave.open(str(dst), 'wb') as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(pcm16_bytes)
    apply_wav_metadata(dst, title=title)


def apply_vocal_deharsh_wav(wav_path, peak_db=DEFAULT_PEAK_DB, title=None, cutoff_hz=5500.0, gain_db=-3.8):
    """Apply a gentle studio high-shelf filter (RBJ biquad) to tame metallic vocal harshness."""
    validate_peak_db(peak_db)
    path = Path(wav_path)
    with wave.open(str(path), 'rb') as reader:
        channels = reader.getnchannels()
        sampwidth = reader.getsampwidth()
        rate = reader.getframerate()
        nframes = reader.getnframes()
        if sampwidth != 2 or rate <= 12000 or nframes == 0:
            return
        raw = reader.readframes(nframes)

    samples = array('h', raw)
    if sys.byteorder != 'little':
        samples.byteswap()

    # RBJ Audio EQ Cookbook high-shelf biquad (Q = 0.7071)
    a_amp = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * cutoff_hz / rate
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * 0.7071067811865476)
    two_sqrt_a_alpha = 2.0 * math.sqrt(a_amp) * alpha

    b0 = a_amp * ((a_amp + 1.0) + (a_amp - 1.0) * cos_w0 + two_sqrt_a_alpha)
    b1 = -2.0 * a_amp * ((a_amp - 1.0) + (a_amp + 1.0) * cos_w0)
    b2 = a_amp * ((a_amp + 1.0) + (a_amp - 1.0) * cos_w0 - two_sqrt_a_alpha)
    a0 = (a_amp + 1.0) - (a_amp - 1.0) * cos_w0 + two_sqrt_a_alpha
    a1 = 2.0 * ((a_amp - 1.0) - (a_amp + 1.0) * cos_w0)
    a2 = (a_amp + 1.0) - (a_amp - 1.0) * cos_w0 - two_sqrt_a_alpha

    b0 /= a0
    b1 /= a0
    b2 /= a0
    a1 /= a0
    a2 /= a0

    filtered = [0.0] * len(samples)
    peak = 0.0
    for ch in range(channels):
        x1 = x2 = y1 = y2 = 0.0
        for idx in range(ch, len(samples), channels):
            x0 = float(samples[idx])
            y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2 = x1
            x1 = x0
            y2 = y1
            y1 = y0
            filtered[idx] = y0
            ay = y0 if y0 >= 0.0 else -y0
            if ay > peak:
                peak = ay

    ceiling = max(0.0, (10.0 ** (peak_db / 20.0)) * 32768.0 - 1.0)
    scale = min(1.0, ceiling / peak) if peak > 0.0 else 1.0
    out_samples = array('h', (max(-32768, min(32767, int(round(v * scale)))) for v in filtered))
    if sys.byteorder != 'little':
        out_samples.byteswap()
    with wave.open(str(path), 'wb') as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(out_samples.tobytes())
    apply_wav_metadata(path, title=title)
