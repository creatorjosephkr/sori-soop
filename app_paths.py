"""Separate immutable app resources from writable per-user engines and data."""
import os
import shutil
import sys
from pathlib import Path

ROOT=Path(os.environ.get('LOCAL_MUSIC_RESOURCES',Path(__file__).resolve().parent))
DATA=Path(os.environ.get('LOCAL_MUSIC_DATA',Path.home()/'.local-music-studio'))
def installed_storage(executable=None, system=None):
    executable=Path(executable or sys.executable).resolve()
    if (system or sys.platform)=='darwin':
        bundle=next((parent for parent in executable.parents if parent.suffix=='.app'),None)
        if bundle:return bundle.parent/'SoriSoop Data'
    return executable.parent/'SoriSoop Data'

STORAGE=Path(os.environ.get('LOCAL_MUSIC_STORAGE',installed_storage() if getattr(sys,'frozen',False) else DATA))
DEFAULT_ENGINE_ROOT=STORAGE/'engines' if getattr(sys,'frozen',False) else ROOT/'engines'

def _saved_engine_root():
    if os.environ.get('LOCAL_MUSIC_ENGINES'):
        return Path(os.environ['LOCAL_MUSIC_ENGINES'])
    try:
        import json
        cfg=json.loads((DATA/'storage-config.json').read_text(encoding='utf-8'))
        custom=cfg.get('engineRoot')
        if isinstance(custom,str) and custom.strip():
            return Path(custom.strip())
    except (OSError,ValueError,AttributeError):
        pass
    return DEFAULT_ENGINE_ROOT

ENGINE_ROOT=_saved_engine_root()

def is_drive_unavailable(path):
    """Return True when path targets an unmounted external volume (macOS) or missing drive (Windows)."""
    if path is None:
        return False
    p = Path(path).expanduser()
    if sys.platform == 'darwin':
        parts = p.parts
        if len(parts) >= 3 and parts[0] in ('/', '\\') and parts[1] == 'Volumes':
            return not (Path('/Volumes') / parts[2]).exists()
    elif sys.platform == 'win32':
        if p.drive:
            return not Path(p.drive + '\\').exists()
    return False


def set_engine_root(new_path=None):
    """Persist and hot-reload the model installation folder (None resets to default)."""
    import json, tempfile
    global ENGINE_ROOT
    cfg_path=DATA/'storage-config.json'
    if new_path is None or str(new_path).strip()=='':
        target=DEFAULT_ENGINE_ROOT
        try:
            cfg_path.unlink(missing_ok=True)
        except OSError:
            pass
    else:
        raw=str(new_path).strip()
        target=Path(raw).expanduser()
        if not target.is_absolute():
            raise ValueError('모델 설치 폴더는 전체 경로(절대 경로)로 입력해 주세요.')
        if is_drive_unavailable(target):
            raise ValueError(f'외장 저장장치 또는 드라이브가 연결되어 있지 않습니다: {target}')
        if target.exists() and not target.is_dir():
            raise ValueError('선택한 경로가 폴더가 아닙니다. 다른 경로를 지정해 주세요.')
        try:
            target.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.sorisoop-write-',dir=target) as probe:
                (Path(probe)/'ok').write_text('ok',encoding='utf-8')
        except OSError as error:
            raise ValueError(f'선택한 폴더에 쓰기 권한이 없습니다: {target}') from error
        DATA.mkdir(parents=True,exist_ok=True)
        tmp=cfg_path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'engineRoot':str(target)},ensure_ascii=False,indent=2),encoding='utf-8')
        tmp.replace(cfg_path)
    ENGINE_ROOT=target
    os.environ['LOCAL_MUSIC_ENGINES']=str(target)
    _sync_engine_root_modules(target)
    import storage
    storage.ENGINE_ROOT=target
    storage.configure_caches(force=True)
    return target

def _sync_engine_root_modules(target):
    import sys as _sys
    for mod_name in ('storage','engine','installer','translation','qwen_tts_voice','song_flash_runtime'):
        mod=_sys.modules.get(mod_name)
        if mod is None:
            continue
        if hasattr(mod,'ENGINE_ROOT'):
            mod.ENGINE_ROOT=target
        if mod_name=='engine':
            mod.BASE=target/'stable-audio-3'/'optimized'
        elif mod_name=='translation':
            mod.FOLDER=target/'translation'

def uv_path():
    bundled=ROOT/'tools'/('uv.exe' if sys.platform=='win32' else 'uv')
    executable=os.environ.get('LOCAL_MUSIC_UV') or (str(bundled) if bundled.is_file() else shutil.which('uv'))
    if not executable:raise RuntimeError('설치 도구를 찾을 수 없습니다. 앱을 다시 설치하거나 uv를 설치해 주세요.')
    return executable


def bootstrap_python():
    """Use an ordinary bundled Windows interpreter, never a uv minor-version junction."""
    explicit=os.environ.get('LOCAL_MUSIC_BOOTSTRAP_PYTHON')
    candidate=Path(explicit) if explicit else ROOT/'runtime-python'/'python.exe'
    if candidate.is_file():return str(candidate)
    if sys.platform=='win32' and getattr(sys,'frozen',False):
        raise RuntimeError('앱에 포함된 Python 실행 환경을 찾지 못했습니다. 최신 설치 파일로 다시 설치해 주세요.')
    return None


def create_venv(folder):
    import subprocess
    folder=Path(folder)
    python=bootstrap_python()
    if python:
        # Re-running this refreshes redirects after upgrades, preserving site-packages.
        subprocess.run([python,'-m','venv','--without-pip','--copies',str(folder)],check=True,**background_options())
    else:
        executable=folder/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
        if not executable.exists():subprocess.run([uv_path(),'venv','--python','3.11',str(folder)],check=True,**background_options())


def background_options(group=False):
    """Run console tools without a Windows console, keeping process cancellation available."""
    import subprocess
    if sys.platform=='win32':
        return {'creationflags':subprocess.CREATE_NO_WINDOW | (subprocess.CREATE_NEW_PROCESS_GROUP if group else 0)}
    return {'start_new_session':True} if group else {}
