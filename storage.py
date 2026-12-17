"""Place large runtime files beside the installed application, outside its bundle."""
import os
import tempfile
from pathlib import Path
import app_paths
from app_paths import STORAGE, ENGINE_ROOT


def _engine_inside_storage():
    try:
        return ENGINE_ROOT.resolve().is_relative_to(STORAGE.resolve())
    except (OSError, ValueError):
        return False


def cache_env():
    """Return environment variables routing HF, uv, torch, and pip caches to the active drive."""
    if _engine_inside_storage():
        defaults = {
            'LOCAL_MUSIC_STORAGE': STORAGE,
            'LOCAL_MUSIC_ENGINES': ENGINE_ROOT,
            'HF_HOME': STORAGE / 'cache' / 'huggingface',
            'HF_HUB_CACHE': STORAGE / 'cache' / 'huggingface' / 'hub',
            'UV_DATA_DIR': STORAGE / 'uv',
            'UV_CACHE_DIR': STORAGE / 'cache' / 'uv',
            'UV_PYTHON_INSTALL_DIR': STORAGE / 'python',
            'UV_TOOL_DIR': STORAGE / 'tools',
            'UV_PYTHON_BIN_DIR': STORAGE / 'bin',
            'TORCH_HOME': STORAGE / 'cache' / 'torch',
            'PIP_CACHE_DIR': STORAGE / 'cache' / 'pip',
        }
    else:
        cache_base = ENGINE_ROOT / '.cache'
        defaults = {
            'LOCAL_MUSIC_STORAGE': STORAGE,
            'LOCAL_MUSIC_ENGINES': ENGINE_ROOT,
            'HF_HOME': cache_base / 'huggingface',
            'HF_HUB_CACHE': cache_base / 'huggingface' / 'hub',
            'UV_DATA_DIR': cache_base / 'uv-data',
            'UV_CACHE_DIR': cache_base / 'uv',
            'UV_PYTHON_INSTALL_DIR': cache_base / 'python',
            'UV_TOOL_DIR': cache_base / 'tools',
            'UV_PYTHON_BIN_DIR': cache_base / 'bin',
            'TORCH_HOME': cache_base / 'torch',
            'PIP_CACHE_DIR': cache_base / 'pip',
        }
    return {key: str(value) for key, value in defaults.items()}


def configure_caches(force=False):
    for key, value in cache_env().items():
        if force:
            os.environ[key] = value
        else:
            os.environ.setdefault(key, value)


def describe():
    import shutil
    unavailable = app_paths.is_drive_unavailable(ENGINE_ROOT)
    if unavailable:
        free = None
    else:
        parent = ENGINE_ROOT
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        try:
            free = shutil.disk_usage(parent).free
        except OSError:
            free = None
    return {'root': str(STORAGE), 'engines': str(ENGINE_ROOT), 'freeBytes': free, 'driveUnavailable': unavailable}


def prepare():
    try:
        STORAGE.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.write-check-',dir=STORAGE) as folder:
            (Path(folder)/'test').write_text('ok',encoding='utf-8')
    except OSError as error:
        raise RuntimeError('앱이 설치된 드라이브에 준비 파일을 저장할 수 없습니다. '
                           '설치 파일(DMG)에서 실행 중이면 앱을 설치할 드라이브의 폴더로 먼저 복사해 주세요. '
                           '해당 폴더의 쓰기 권한과 드라이브 연결을 확인한 뒤 다시 시도해 주세요. '
                           '저장 위치: '+str(STORAGE)) from error
    if app_paths.is_drive_unavailable(ENGINE_ROOT):
        raise RuntimeError('설정한 모델 저장 경로(외장 저장장치)에 접근할 수 없습니다. '
                           '외장 저장장치가 연결되어 있는지 확인한 뒤 다시 시도해 주세요. '
                           '저장 위치: ' + str(ENGINE_ROOT))
    try:
        ENGINE_ROOT.mkdir(parents=True, exist_ok=True)
        if not _engine_inside_storage():
            with tempfile.TemporaryDirectory(prefix='.write-check-', dir=ENGINE_ROOT) as folder:
                (Path(folder) / 'test').write_text('ok', encoding='utf-8')
    except OSError as error:
        raise RuntimeError('설정한 모델 저장 경로에 파일을 저장할 수 없습니다. '
                           '해당 폴더의 쓰기 권한과 드라이브 연결을 확인한 뒤 다시 시도해 주세요. '
                           '저장 위치: ' + str(ENGINE_ROOT)) from error
    configure_caches(force=True)


def clean_session_caches(data):
    """Remove transient export caches (*.mp3, *.tmp, *-work) while preserving original audio (*.wav) and jobs."""
    try:
        data = Path(data)
        audio_dir = data / 'audio'
        if audio_dir.is_dir():
            for mp3 in audio_dir.glob('*.mp3'):
                try:
                    mp3.unlink(missing_ok=True)
                except OSError:
                    pass
            for tmp in audio_dir.glob('*.tmp'):
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
            for work in audio_dir.glob('*-work'):
                try:
                    import shutil
                    shutil.rmtree(work, ignore_errors=True)
                except OSError:
                    pass
        jobs_dir = data / 'jobs'
        if jobs_dir.is_dir():
            for tmp in jobs_dir.glob('*.tmp'):
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
    except Exception:
        pass

