"""Model inventory, disk usage inspection, deletion, and install-folder management."""
import platform
import shutil
import subprocess
from pathlib import Path

import app_paths
import engine
import installer
import qwen_tts_voice
import song_flash_runtime
import song_runtime
import translation
import updates


def _dir_size(path):
    path = Path(path)
    if not path.exists() or path.is_symlink():
        return 0
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    for item in path.rglob('*'):
        if item.is_symlink() or not item.is_file():
            continue
        try:
            total += item.stat().st_size
        except OSError:
            continue
    return total


def _paths_size(paths):
    seen = set()
    total = 0
    for p in paths:
        rp = str(Path(p))
        if rp in seen:
            continue
        seen.add(rp)
        total += _dir_size(p)
    return total


def _active_backend():
    if platform.system() == 'Darwin' and platform.machine().lower() in ('arm64', 'aarch64'):
        return 'apple'
    return 'cpu'


def _song_backend():
    backend = _active_backend()
    if platform.system() == 'Windows':
        gpu = song_runtime.detect_nvidia_gpu()
        if gpu and gpu.get('vramGB', 0) >= 5.5:
            return 'cuda'
    return backend


def _sa3_model_paths(backend, model):
    root = app_paths.ENGINE_ROOT / 'stable-audio-3' / 'optimized' / ('mlx' if backend == 'apple' else 'tflite')
    rel_files = installer.SA3_FILES.get('apple' if backend == 'apple' else 'cpu', {}).get(model, [])
    return [root / rel for rel in rel_files]


def _tts_model_path(voice_mode='custom'):
    return qwen_tts_voice.tts_model_dir(voice_mode)


def _sa3_own_paths(backend, model):
    paths = _sa3_model_paths(backend, model)
    if model == 'medium':
        return [p for p in paths if 't5gemma' not in str(p)] + [
            app_paths.ENGINE_ROOT / 'stable-audio-3' / 'optimized' / 'tflite' / 'models' / 'tflite' / 'sa3-m'
        ]
    if model == 'small-sfx':
        return [p for p in paths if 't5gemma' not in str(p) and 'same_s_decoder' not in str(p) and 'same-s' not in str(p)] + [
            app_paths.ENGINE_ROOT / 'stable-audio-3' / 'optimized' / 'tflite' / 'models' / 'tflite' / 'sa3-sm-sfx'
        ]
    return paths


def _remove_flash_system_weights():
    """Remove Flash model weight subdirectories and lock files from the default acemusic system folder if present."""
    sys_models = song_flash_runtime.system_models_dir()
    if not sys_models.is_dir() or sys_models.is_symlink():
        return
    base = sys_models.resolve()
    for child in list(sys_models.iterdir()):
        if child.is_symlink():
            continue
        name = child.name
        if child.is_dir() and (name in ('dit', 'decoder', 'drafter', 'lm') or name.startswith('lm-')):
            resolved = child.resolve()
            if base in resolved.parents:
                shutil.rmtree(resolved, ignore_errors=True)
        elif child.is_file() and name.startswith('.acemusic-') and name.endswith('.lock'):
            try:
                child.unlink(missing_ok=True)
            except OSError:
                pass


def cleanup_component_files(model_id):
    """Remove local weights/runtime files for a specific model ID without taking engine.GUARD."""
    backend = _active_backend()
    eng_root = app_paths.ENGINE_ROOT

    if model_id == 'bgm':
        _safe_remove(eng_root / 'stable-audio-3')
    elif model_id == 'bgm-medium':
        for path in _sa3_own_paths(backend, 'medium'):
            _safe_remove(path)
    elif model_id == 'sfx':
        for path in _sa3_own_paths(backend, 'small-sfx'):
            _safe_remove(path)
    elif model_id == 'translation':
        _safe_remove(eng_root / 'translation')
    elif model_id == 'song':
        _safe_remove(eng_root / 'ace-step')
    elif model_id == 'song-quality':
        _safe_remove(eng_root / 'ace-step' / 'checkpoints' / 'acestep-5Hz-lm-1.7B')
    elif model_id == 'song-flash':
        song_flash_runtime.stop_service(eng_root / 'ace-music-flash')
        _safe_remove(eng_root / 'ace-music-flash')
        _remove_flash_system_weights()
    elif model_id == 'tts-custom':
        _safe_remove(_tts_model_path('custom'))
        if not _tts_model_path('custom').exists() and not _tts_model_path('design').exists():
            _safe_remove(qwen_tts_voice.tts_root())
    elif model_id == 'tts-design':
        _safe_remove(_tts_model_path('design'))
        if not _tts_model_path('custom').exists() and not _tts_model_path('design').exists():
            _safe_remove(qwen_tts_voice.tts_root())
    else:
        raise ValueError('알 수 없는 모델 ID입니다.')


def _safe_remove(target):
    """Remove a file or directory strictly inside ENGINE_ROOT without following symlinks."""
    root = app_paths.ENGINE_ROOT.resolve()
    target = Path(target)
    if not target.exists() and not target.is_symlink():
        return
    if target.is_symlink():
        raise ValueError('심볼릭 링크 경로는 안전상 삭제할 수 없습니다.')
    resolved = target.resolve()
    if resolved == root or root not in resolved.parents:
        raise ValueError('모델 설치 폴더 외부의 경로는 삭제할 수 없습니다.')
    if resolved.is_dir():
        shutil.rmtree(resolved)
    else:
        resolved.unlink(missing_ok=True)


def list_models():
    """Return all Sori-Soop models with installation status, disk size, and folder info."""
    if not installer.active():
        installer.cleanup_interrupted()
    backend = _active_backend()
    s_backend = _song_backend()
    eng_root = app_paths.ENGINE_ROOT
    tts_status = qwen_tts_voice.status()

    bgm_ready = engine.ready(backend) and installer.bgm_weights_ready(backend, 'small-music')
    bgm_med_ready = installer.bgm_weights_ready(backend, 'medium')
    sfx_ready = installer.bgm_weights_ready(backend, 'small-sfx')
    trans_ready = translation.ready()
    song_ready = engine.ready(s_backend, 'ace-step')
    song_q_ready = engine.planner_ready('quality')
    flash_ready = engine.ready(s_backend, 'ace-music-flash')
    tts_custom_ready = bool(tts_status.get('ready'))
    tts_design_ready = bool(tts_status.get('designReady'))

    sa3_root = eng_root / 'stable-audio-3'
    ace_root = eng_root / 'ace-step'
    ace_q_dir = ace_root / 'checkpoints' / 'acestep-5Hz-lm-1.7B'
    flash_dir = eng_root / 'ace-music-flash'
    flash_models_path = song_flash_runtime.resolve_models_dir(flash_dir) or song_flash_runtime.models_dir(flash_dir)
    trans_dir = eng_root / 'translation'
    tts_custom_dir = _tts_model_path('custom')
    tts_design_dir = _tts_model_path('design')

    bgm_size = _dir_size(sa3_root) if sa3_root.exists() else 0
    bgm_med_size = _paths_size(_sa3_model_paths(backend, 'medium')) if bgm_med_ready else _paths_size(_sa3_own_paths(backend, 'medium'))
    sfx_size = _paths_size(_sa3_model_paths(backend, 'small-sfx')) if sfx_ready else _paths_size(_sa3_own_paths(backend, 'small-sfx'))
    trans_size = _dir_size(trans_dir)
    song_size = _dir_size(ace_root)
    song_q_size = _dir_size(ace_q_dir)
    flash_size = _paths_size([flash_dir, flash_models_path])
    tts_custom_size = _dir_size(tts_custom_dir)
    tts_design_size = _dir_size(tts_design_dir)

    items = [
        {
            'id': 'bgm',
            'name': 'Stable Audio 3 Small-Music',
            'category': '배경음악',
            'description': '기본 배경음악 생성 엔진 및 모델 (최대 120초)',
            'sizeHint': '약 3GB',
            'installed': bgm_ready,
            'partial': (not bgm_ready) and bgm_size > 0,
            'sizeBytes': bgm_size,
            'path': str(sa3_root),
            'installerType': 'setup',
            'requires': None,
        },
        {
            'id': 'bgm-medium',
            'name': 'Stable Audio 3 Medium · 고품질',
            'category': '배경음악',
            'description': '고품질 배경음악 추가 모델 (최대 380초)',
            'sizeHint': '약 7GB',
            'installed': bgm_med_ready,
            'partial': (not bgm_med_ready) and bgm_med_size > 0,
            'sizeBytes': bgm_med_size,
            'path': str(sa3_root / 'optimized'),
            'installerType': 'setup',
            'requires': 'bgm',
        },
        {
            'id': 'sfx',
            'name': 'Stable Audio 3 Small-SFX',
            'category': '효과음',
            'description': '효과음·환경음 전용 모델 (1~60초)',
            'sizeHint': '약 3GB',
            'installed': sfx_ready,
            'partial': (not sfx_ready) and sfx_size > 0,
            'sizeBytes': sfx_size,
            'path': str(sa3_root / 'optimized'),
            'installerType': 'setup',
            'requires': 'bgm',
        },
        {
            'id': 'translation',
            'name': '로컬 한영 번역 (Opus MT)',
            'category': '번역',
            'description': '한글 음악 설명을 오프라인으로 영문 프롬프트로 변환',
            'sizeHint': '약 1GB',
            'installed': trans_ready,
            'partial': (not trans_ready) and trans_size > 0,
            'sizeBytes': trans_size,
            'path': str(trans_dir),
            'installerType': 'setup',
            'requires': None,
        },
        {
            'id': 'song',
            'name': 'ACE-Step 1.5 (기본 0.6B)',
            'category': '노래',
            'description': '노래 스튜디오 · 보컬 음성 · 구간 다듬기 기본 엔진',
            'sizeHint': '약 8~16GB',
            'installed': song_ready,
            'partial': (not song_ready) and song_size > 0,
            'sizeBytes': song_size,
            'path': str(ace_root),
            'installerType': 'setup',
            'requires': None,
        },
        {
            'id': 'song-quality',
            'name': 'ACE-Step 1.5 품질 모델 (1.7B)',
            'category': '노래',
            'description': '노래 곡 구성 품질 향상용 선택 플래너 모델',
            'sizeHint': '약 3.7GB',
            'installed': song_q_ready,
            'partial': (not song_q_ready) and song_q_size > 0,
            'sizeBytes': song_q_size,
            'path': str(ace_q_dir),
            'installerType': 'setup',
            'requires': 'song',
        },
        {
            'id': 'song-flash',
            'name': 'ACE-Music V1 Flash',
            'category': '노래',
            'description': '초고속 로컬 노래 생성 · ABC 악보 · 최대 10분',
            'sizeHint': '약 10GB',
            'installed': flash_ready,
            'partial': (not flash_ready) and flash_size > 0,
            'sizeBytes': flash_size,
            'path': str(flash_models_path),
            'installerType': 'setup',
            'requires': None,
        },
        {
            'id': 'tts-custom',
            'name': 'Qwen3-TTS 기본 성우 (0.6B)',
            'category': '보컬 음성',
            'description': '내장 성우 음성으로 보컬 참조 샘플 생성',
            'sizeHint': '약 1.5GB',
            'installed': tts_custom_ready,
            'partial': (not tts_custom_ready) and tts_custom_size > 0,
            'sizeBytes': tts_custom_size,
            'path': str(tts_custom_dir),
            'installerType': 'tts',
            'ttsMode': 'custom',
            'requires': None,
        },
        {
            'id': 'tts-design',
            'name': 'Qwen3-TTS 새 음색 디자인 (1.7B)',
            'category': '보컬 음성',
            'description': '텍스트 지시로 새로운 보컬 음색 샘플 생성',
            'sizeHint': '약 3.5GB',
            'installed': tts_design_ready,
            'partial': (not tts_design_ready) and tts_design_size > 0,
            'sizeBytes': tts_design_size,
            'path': str(tts_design_dir),
            'installerType': 'tts',
            'ttsMode': 'design',
            'requires': None,
        },
    ]

    drive_unavailable = app_paths.is_drive_unavailable(eng_root)
    if drive_unavailable:
        free_bytes = None
    else:
        parent = eng_root
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        try:
            free_bytes = shutil.disk_usage(parent).free
        except OSError:
            free_bytes = None

    return {
        'engineRoot': str(eng_root),
        'defaultEngineRoot': str(app_paths.DEFAULT_ENGINE_ROOT),
        'isCustomEngineRoot': eng_root.resolve() != app_paths.DEFAULT_ENGINE_ROOT.resolve(),
        'freeBytes': free_bytes,
        'driveUnavailable': drive_unavailable,
        'busy': bool(engine.ACTIVE or installer.active() or tts_status.get('installing')),
        'currentVersion': updates.CURRENT,
        'models': items,
    }


def delete_model(model_id):
    """Delete an installed model's local weights/runtime files safely."""
    valid_ids = {
        'bgm', 'bgm-medium', 'sfx', 'translation',
        'song', 'song-quality', 'song-flash',
        'tts-custom', 'tts-design',
    }
    if model_id not in valid_ids:
        raise ValueError('알 수 없는 모델 ID입니다.')

    with engine.GUARD:
        if engine.ACTIVE or installer.active() or qwen_tts_voice.status().get('installing'):
            raise ValueError('생성 또는 모델 설치가 진행 중일 때는 삭제할 수 없습니다.')
        cleanup_component_files(model_id)

    return list_models()


def set_model_folder(path=None, reset=False):
    """Change or reset the model installation root directory."""
    with engine.GUARD:
        if engine.ACTIVE or installer.active() or qwen_tts_voice.status().get('installing'):
            raise ValueError('생성 또는 모델 설치가 진행 중일 때는 모델 폴더를 변경할 수 없습니다.')
        app_paths.set_engine_root(None if reset else path)
    return list_models()


def delete_model_folder():
    """Safely delete the entire model installation folder and its contents."""
    with engine.GUARD:
        if engine.ACTIVE or installer.active() or qwen_tts_voice.status().get('installing'):
            raise ValueError('생성 또는 모델 설치가 진행 중일 때는 설치 폴더를 삭제할 수 없습니다.')
        target = app_paths.ENGINE_ROOT
        if not target.exists():
            return list_models()
        if target.is_symlink():
            raise ValueError('심볼릭 링크 폴더는 안전상 삭제할 수 없습니다.')
        resolved = target.resolve()
        forbidden = {Path('/').resolve(), Path.home().resolve(), app_paths.ROOT.resolve(), app_paths.DATA.resolve()}
        if resolved in forbidden or resolved == resolved.parent:
            raise ValueError('시스템 또는 앱 핵심 경로는 삭제할 수 없습니다. 다른 모델 폴더를 지정해 주세요.')
        if (resolved / 'ace-music-flash').exists():
            song_flash_runtime.stop_service(resolved / 'ace-music-flash')
        shutil.rmtree(resolved)
    return list_models()


def browse_folder():
    """Open a native OS folder picker dialog and return the chosen folder path or None."""
    system = platform.system()
    if system == 'Darwin':
        proc = subprocess.run(
            ['osascript', '-e', 'POSIX path of (choose folder with prompt "모델을 설치할 폴더를 선택하세요")'],
            capture_output=True, text=True, timeout=120,
        )
        if proc.returncode != 0:
            return None
        chosen = proc.stdout.strip().rstrip('/')
        return chosen or None
    if system == 'Windows':
        script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
            "$d.Description = '모델을 설치할 폴더를 선택하세요';"
            "if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }"
        )
        proc = subprocess.run(
            ['powershell', '-NoProfile', '-STA', '-Command', script],
            capture_output=True, text=True, timeout=120,
        )
        if proc.returncode != 0:
            return None
        chosen = proc.stdout.strip()
        return chosen or None
    raise RuntimeError('이 운영체제에서는 기본 폴더 선택 창을 지원하지 않습니다. 경로를 직접 입력해 주세요.')
