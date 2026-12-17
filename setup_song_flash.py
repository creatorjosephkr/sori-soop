"""Install the optional ACE-Music-V1-Flash CLI runtime and verify readiness."""
import json
import os
import platform
import subprocess
import time
from pathlib import Path

from app_paths import ENGINE_ROOT, background_options
import song_flash_runtime

MAC_LINUX_INSTALL_URL = 'https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/latest/download/install.sh'
WINDOWS_INSTALL_URL = 'https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/latest/download/install.ps1'


def main():
    folder = ENGINE_ROOT / 'ace-music-flash'
    models_dir = song_flash_runtime.models_dir(folder)
    folder.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    env = {
        **os.environ,
        'HF_HUB_DISABLE_TELEMETRY': '1',
        'DO_NOT_TRACK': '1',
        'ACEMUSIC_HOME': str(folder),
    }

    print('1/4 · ACE-Music V1 Flash 실행 파일을 확인하고 있습니다.', flush=True)
    cli = song_flash_runtime.find_cli(folder)
    if cli:
        print(f'이미 설치된 acemusic 실행 파일을 확인했습니다: {cli}', flush=True)
    else:
        print('1/4 · ACE-Music V1 Flash 공식 설치 스크립트를 실행합니다.', flush=True)
        if platform.system() == 'Windows':
            cmd = [
                'powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command',
                f"irm '{WINDOWS_INSTALL_URL}' | iex",
            ]
        else:
            cmd = ['/bin/sh', '-c', f"curl -fsSL '{MAC_LINUX_INSTALL_URL}' | sh"]
        subprocess.run(cmd, env=env, check=True, **background_options())
        cli = song_flash_runtime.find_cli(folder)
        if not cli:
            raise RuntimeError(
                'ACE-Music V1 Flash 설치 후 acemusic 실행 파일을 찾지 못했습니다. '
                '수동으로 설치한 경우 PATH 또는 LOCAL_MUSIC_FLASH_CLI 환경 변수를 확인해 주세요.'
            )

    print('2/4 · ACE-Music V1 Flash Python 실행 환경을 준비하고 있습니다.', flush=True)
    subprocess.run(
        [str(cli), 'setup', '--model', 'flash', '--models', str(models_dir)],
        env=env,
        check=True,
        **background_options(),
    )

    print(f'3/4 · ACE-Music V1 Flash 모델 가중치를 다운로드하고 있습니다 ({models_dir}).', flush=True)
    subprocess.run(
        [str(cli), 'download', '--model', 'flash', '--models', str(models_dir)],
        env=env,
        check=True,
        **background_options(),
    )

    print('4/4 · ACE-Music V1 Flash 모델 설치 상태를 검증하고 있습니다.', flush=True)
    if not song_flash_runtime.models_ready(folder):
        raise RuntimeError(
            f'ACE-Music V1 Flash 모델 파일이 확인되지 않았습니다 ({models_dir}). '
            '네트워크 연결 또는 디스크 여유 공간을 확인한 뒤 다시 시도해 주세요.'
        )

    marker = {
        'ok': True,
        'cliPath': str(cli),
        'modelsDir': str(song_flash_runtime.resolve_models_dir(folder) or models_dir),
        'platform': platform.system(),
        'installedAt': time.time(),
    }
    marker_path = folder / '.sorisup-flash-runtime.json'
    tmp = marker_path.with_suffix('.tmp')
    tmp.write_text(json.dumps(marker, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(marker_path)
    print('ACE-Music V1 Flash 준비가 완료되었습니다.', flush=True)


if __name__ == '__main__':
    main()
