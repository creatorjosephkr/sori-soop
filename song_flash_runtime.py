"""Runtime detection, option validation, and CLI/API helpers for ACE-Music-V1-Flash."""
import json
import os
import platform
import shutil
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from app_paths import ENGINE_ROOT

MODEL_ID = 'ace-music-flash'
MODE_ID = 'song-flash'
DEFAULT_SERVICE_URL = 'http://127.0.0.1:23765'
QUANTIZATION_CHOICES = ('auto', '4bit', '8bit', 'fp16')
DEFAULT_OPTIONS = {
    'durationMode': 'auto',
    'seconds': 60,
    'instrumental': False,
    'bpm': None,
    'keyscale': '',
    'abcMode': False,
    'abcScore': '',
    'abcTemperature': 0.7,
    'abcTopK': 30,
    'maxAbcTokens': 8192,
    'lowVram': False,
    'quantization': 'auto',
    'wholeSong': True,
    'deHarsh': True,
    'seed': None,
}


def default_folder():
    return ENGINE_ROOT / 'ace-music-flash'


def models_dir(folder=None):
    return (Path(folder) if folder else default_folder()) / 'models'


def system_models_dir():
    home = Path.home()
    if platform.system() == 'Windows':
        local_app = os.environ.get('LOCALAPPDATA')
        if local_app:
            return Path(local_app) / 'acemusic' / 'models'
    return home / '.local' / 'share' / 'acemusic' / 'models'


def _dir_has_real_files(path):
    if not path.is_dir():
        return False
    try:
        for item in path.iterdir():
            if item.name.startswith('.'):
                continue
            return True
    except OSError:
        return False
    return False


def has_flash_weights(path):
    """Return True when path contains the required Flash model weight directories."""
    base = Path(path)
    if not base.is_dir():
        return False
    if not _dir_has_real_files(base / 'dit') or not _dir_has_real_files(base / 'decoder'):
        return False
    try:
        for child in base.iterdir():
            if child.is_dir() and (child.name == 'lm' or child.name.startswith('lm-')) and _dir_has_real_files(child):
                return True
    except OSError:
        return False
    return False


def resolve_models_dir(folder=None):
    """Find the directory containing downloaded ACE-Music-V1-Flash weights, or None."""
    base = Path(folder) if folder else default_folder()
    candidates = [models_dir(base)]
    marker_path = base / '.sorisup-flash-runtime.json'
    if marker_path.is_file():
        try:
            marker = json.loads(marker_path.read_text(encoding='utf-8'))
            marker_models = marker.get('modelsDir')
            if isinstance(marker_models, str) and marker_models.strip():
                candidates.append(Path(marker_models.strip()))
        except (OSError, ValueError):
            pass
    candidates.append(system_models_dir())

    seen = set()
    for candidate in candidates:
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if has_flash_weights(candidate):
            return candidate
    return None


def models_ready(folder=None):
    """Return True when ACE-Music-V1-Flash model weights are downloaded."""
    return resolve_models_dir(folder) is not None


def _candidate_cli_paths(folder=None):
    base = Path(folder) if folder else default_folder()
    exe = 'acemusic.exe' if platform.system() == 'Windows' else 'acemusic'
    env_cli = os.environ.get('LOCAL_MUSIC_FLASH_CLI', '').strip()
    candidates = []
    if env_cli:
        candidates.append(Path(env_cli))
    marker_path = base / '.sorisup-flash-runtime.json'
    if marker_path.is_file():
        try:
            marker = json.loads(marker_path.read_text(encoding='utf-8'))
            cli_in_marker = marker.get('cliPath')
            if isinstance(cli_in_marker, str) and cli_in_marker.strip():
                candidates.append(Path(cli_in_marker.strip()))
        except (OSError, ValueError):
            pass
    candidates.extend([
        base / exe,
        base / 'bin' / exe,
        base / '.venv' / ('Scripts' if platform.system() == 'Windows' else 'bin') / exe,
    ])
    home = Path.home()
    if platform.system() == 'Windows':
        candidates.extend([
            home / '.acemusic' / 'bin' / exe,
            home / 'AppData' / 'Local' / 'ACE-Music' / exe,
            home / '.local' / 'bin' / exe,
        ])
    else:
        candidates.extend([
            home / '.acemusic' / 'bin' / exe,
            home / '.local' / 'bin' / exe,
            Path('/opt/homebrew/bin') / exe,
            Path('/usr/local/bin') / exe,
        ])
    found = shutil.which(exe) or shutil.which('acemusic')
    if found:
        candidates.append(Path(found))
    return candidates


def find_cli(folder=None):
    """Return Path to the acemusic CLI binary if installed, else None."""
    seen = set()
    for path in _candidate_cli_paths(folder):
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        if path.is_file() and (platform.system() == 'Windows' or os.access(path, os.X_OK)):
            return path
    return None


def service_url():
    return os.environ.get('ACEMUSIC_API_URL', DEFAULT_SERVICE_URL).rstrip('/')


def service_alive(timeout=0.4):
    """Check whether the local ACE-Music background HTTP service is reachable."""
    try:
        req = Request(f'{service_url()}/api/info', method='GET')
        with urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except (URLError, OSError, ValueError):
        return False


def ready(folder=None):
    """Return True when ACE-Music-V1-Flash CLI and model weights are both installed."""
    return find_cli(folder) is not None and models_ready(folder)


def describe(folder=None):
    cli = find_cli(folder)
    resolved_models = resolve_models_dir(folder)
    return {
        'ready': cli is not None and resolved_models is not None,
        'cliPath': str(cli) if cli else None,
        'modelsReady': resolved_models is not None,
        'modelsDir': str(resolved_models or models_dir(folder)),
        'serviceUrl': service_url(),
        'serviceAlive': False,
        'folder': str(Path(folder) if folder else default_folder()),
    }


def stop_active_song(folder=None, timeout=5):
    """Stop any stale active song in the acemusic daemon while keeping models loaded."""
    import subprocess
    cli = find_cli(folder)
    if not cli or not service_alive(timeout=0.4):
        return False
    try:
        subprocess.run(
            [str(cli), 'stop'],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return True
    except Exception:
        return False


def stop_service(folder=None, timeout=10):
    """Stop the background acemusic service if the CLI is present."""
    import subprocess
    cli = find_cli(folder)
    if not cli:
        return False
    try:
        subprocess.run(
            [str(cli), 'service', 'stop'],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return True
    except Exception:
        return False


def build_service_start_command(cli_path, models_path, options=None):
    """Build the acemusic service start command pointing at models_path."""
    opts = options or {}
    cmd = [str(cli_path), 'service', 'start', '--model', 'flash', '--models', str(models_path)]
    if opts.get('lowVram'):
        cmd.append('--staged')
    quant = opts.get('quantization', 'auto')
    bits_map = {'4bit': '4', '8bit': '8', 'fp16': '16'}
    if quant in bits_map:
        cmd.extend(['--bits', bits_map[quant]])
    return cmd


def normalize_options(raw=None):
    """Validate and normalize ACE-Music-V1-Flash generation options."""
    src = dict(DEFAULT_OPTIONS)
    if raw is not None:
        if not isinstance(raw, dict):
            raise ValueError('ACE-Music V1 Flash 옵션 형식이 올바르지 않습니다.')
        src.update(raw)

    duration_mode = src.get('durationMode', 'auto')
    if duration_mode not in ('auto', 'manual'):
        raise ValueError('길이 설정 방식은 자동 또는 수동만 선택할 수 있습니다.')

    seconds = src.get('seconds', 60)
    if duration_mode == 'manual':
        if isinstance(seconds, bool) or not isinstance(seconds, int) or not (10 <= seconds <= 600):
            raise ValueError('노래 길이는 10초에서 600초 사이의 정수로 입력하세요.')
    else:
        seconds = None

    instrumental = src.get('instrumental', False)
    if type(instrumental) is not bool:
        raise ValueError('연주곡 옵션 형식이 올바르지 않습니다.')

    bpm = src.get('bpm')
    if bpm in ('', None):
        bpm = None
    else:
        if isinstance(bpm, bool):
            raise ValueError('BPM은 30~300 사이의 정수로 입력하세요.')
        try:
            bpm = int(bpm)
        except (ValueError, TypeError) as err:
            raise ValueError('BPM은 30~300 사이의 정수로 입력하세요.') from err
        if not (30 <= bpm <= 300):
            raise ValueError('BPM은 30~300 사이의 정수로 입력하세요.')

    keyscale = src.get('keyscale', '')
    if keyscale is None:
        keyscale = ''
    if not isinstance(keyscale, str) or len(keyscale.strip()) > 24:
        raise ValueError('조성(Key) 입력은 24자 이내로 입력하세요.')
    keyscale = keyscale.strip()

    abc_mode = src.get('abcMode', False)
    if type(abc_mode) is not bool:
        raise ValueError('ABC 악보 모드 옵션 형식이 올바르지 않습니다.')

    abc_score = src.get('abcScore', '')
    if abc_score is None:
        abc_score = ''
    if not isinstance(abc_score, str) or len(abc_score) > 32000:
        raise ValueError('ABC 악보 데이터는 32,000자 이내여야 합니다.')

    try:
        abc_temp = float(src.get('abcTemperature', 0.7))
    except (ValueError, TypeError) as err:
        raise ValueError('ABC Temperature는 0.05~2.0 범위의 숫자여야 합니다.') from err
    if not (0.05 <= abc_temp <= 2.0):
        raise ValueError('ABC Temperature는 0.05~2.0 범위의 숫자여야 합니다.')

    raw_top_k = src.get('abcTopK', 30)
    if isinstance(raw_top_k, bool):
        raise ValueError('ABC Top-K는 1~200 사이의 정수여야 합니다.')
    try:
        abc_top_k = int(raw_top_k)
    except (ValueError, TypeError) as err:
        raise ValueError('ABC Top-K는 1~200 사이의 정수여야 합니다.') from err
    if not (1 <= abc_top_k <= 200):
        raise ValueError('ABC Top-K는 1~200 사이의 정수여야 합니다.')

    raw_max_tokens = src.get('maxAbcTokens', 8192)
    if isinstance(raw_max_tokens, bool):
        raise ValueError('최대 ABC 토큰은 128~8192 사이의 정수여야 합니다.')
    try:
        max_abc_tokens = int(raw_max_tokens)
    except (ValueError, TypeError) as err:
        raise ValueError('최대 ABC 토큰은 128~8192 사이의 정수여야 합니다.') from err
    if not (128 <= max_abc_tokens <= 8192):
        raise ValueError('최대 ABC 토큰은 128~8192 사이의 정수여야 합니다.')

    low_vram = src.get('lowVram', False)
    if type(low_vram) is not bool:
        raise ValueError('저VRAM 모드 옵션 형식이 올바르지 않습니다.')

    whole_song = src.get('wholeSong', True)
    if type(whole_song) is not bool:
        raise ValueError('전체 일괄 렌더링 옵션 형식이 올바르지 않습니다.')

    de_harsh = src.get('deHarsh', True)
    if type(de_harsh) is not bool:
        raise ValueError('보컬 쇳소리 완화 옵션 형식이 올바르지 않습니다.')

    quantization = src.get('quantization', 'auto')
    if quantization not in QUANTIZATION_CHOICES:
        raise ValueError('양자화 설정을 확인하세요.')

    seed = src.get('seed')
    if seed in ('', None):
        seed = None
    else:
        if isinstance(seed, bool):
            raise ValueError('시드는 0 이상의 정수로 입력하세요.')
        try:
            seed = int(seed)
        except (ValueError, TypeError) as err:
            raise ValueError('시드는 0 이상의 정수로 입력하세요.') from err
        if not (0 <= seed <= 2**31 - 1):
            raise ValueError('시드는 0에서 2147483647 사이의 정수로 입력하세요.')

    return {
        'durationMode': duration_mode,
        'seconds': seconds,
        'instrumental': instrumental,
        'bpm': bpm,
        'keyscale': keyscale,
        'abcMode': abc_mode,
        'abcScore': abc_score.strip(),
        'abcTemperature': round(abc_temp, 2),
        'abcTopK': abc_top_k,
        'maxAbcTokens': max_abc_tokens,
        'lowVram': low_vram,
        'quantization': quantization,
        'wholeSong': whole_song,
        'deHarsh': de_harsh,
        'seed': seed,
    }


def compose_prompt(prompt, options):
    """Append explicit BPM/key/instrumental hints when set in Flash options."""
    clean_prompt = ' '.join(str(prompt or '').split())
    parts = [clean_prompt]
    if options.get('bpm'):
        parts.append(f"{options['bpm']} BPM")
    if options.get('keyscale'):
        parts.append(f"key of {options['keyscale']}")
    if options.get('instrumental'):
        parts.append('instrumental, no vocals')
    return ', '.join(p for p in parts if p)


def build_cli_command(
    cli_path,
    prompt,
    options,
    out_path,
    seed,
    lyrics_file=None,
    score_file=None,
    score_output=None,
    abc_only=False,
):
    """Build the acemusic CLI command list for generation or ABC score drafting."""
    cmd = [str(cli_path), 'run', compose_prompt(prompt, options)]
    if lyrics_file and not options.get('instrumental'):
        cmd.extend(['--lyrics-file', str(lyrics_file)])
    if options.get('durationMode') == 'manual' and options.get('seconds') is not None:
        cmd.extend(['--duration', str(int(options['seconds']))])
    cmd.extend(['--seed', str(int(seed))])
    if score_file and not abc_only:
        cmd.extend(['--score', str(score_file)])
    elif abc_only or options.get('abcMode'):
        cmd.append('--abc')
    if score_output:
        cmd.extend(['--score-output', str(score_output)])
    if not abc_only and options.get('wholeSong'):
        cmd.append('--whole-song')
    if out_path:
        cmd.extend(['-o', str(out_path), '--format', 'wav'])
    return cmd
