"""ACE-Music-V1-Flash isolated runner: 1-pass song/instrumental & ABC score mode."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app_paths import ENGINE_ROOT
from audio_processing import apply_vocal_deharsh_wav, apply_wav_metadata, limit_wav_peak_pcm16, write_wav
import song_flash_runtime


def update_stage(progress_path, text):
    if not progress_path:
        return
    temp = progress_path.with_suffix('.tmp')
    temp.write_text(json.dumps({'phase': text}, ensure_ascii=False), encoding='utf-8')
    temp.replace(progress_path)
    print(text, flush=True)


def normalize_output_wav(raw_wav_path, final_wav_path, peak_db, title=''):
    """Normalize loudness and apply Sori-Soop WAV metadata when soundfile/numpy are available."""
    try:
        import numpy as np
        import soundfile as sf
        data, rate = sf.read(str(raw_wav_path), dtype='float32', always_2d=True)
        if not np.isfinite(data).all() or not np.any(data):
            raise RuntimeError('유효한 음악 신호가 생성되지 않았습니다.')
        write_wav(final_wav_path, data, rate, peak_db, channels_first=False, title=title)
    except ImportError:
        limit_wav_peak_pcm16(raw_wav_path, final_wav_path, peak_db=peak_db, title=title)


def _read_service_log_tail(max_lines=12):
    log_path = Path.home() / '.config' / 'acemusic' / 'service.log'
    if not log_path.is_file():
        return ''
    try:
        lines = log_path.read_text(encoding='utf-8', errors='replace').splitlines()
        return '\n'.join(lines[-max_lines:]).strip()
    except OSError:
        return ''


def _ensure_service_started(cli, folder, models_path, options, env, progress_path):
    cfg_path = Path(folder) / '.service-config.json'
    desired = {
        'quantization': options.get('quantization', 'auto'),
        'lowVram': bool(options.get('lowVram', False)),
        'modelsPath': str(models_path),
    }
    if song_flash_runtime.service_alive():
        current = None
        if cfg_path.is_file():
            try:
                current = json.loads(cfg_path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                current = None
        if current == desired:
            return
        update_stage(progress_path, '변경된 양자화/메모리 설정을 적용하기 위해 Flash 서비스를 재시작하고 있습니다')
        song_flash_runtime.stop_service(folder)
    update_stage(progress_path, 'ACE-Music V1 Flash 모델 서비스를 시작하고 있습니다')
    start_cmd = song_flash_runtime.build_service_start_command(cli, models_path, options)
    print('[flash] service:', ' '.join(start_cmd), flush=True)
    proc = subprocess.run(start_cmd, env=env)
    if proc.returncode != 0:
        tail = _read_service_log_tail()
        if tail:
            print('[flash] service.log tail:\n' + tail, flush=True)
        raise RuntimeError(
            'ACE-Music V1 Flash 백그라운드 서비스를 시작하지 못했습니다. '
            '소리숲 설정에서 모델 설치 상태를 확인한 뒤 다시 시도해 주세요.'
        )
    try:
        cfg_path.write_text(json.dumps(desired, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--phase', choices=('all', 'abc'), default='all')
    parser.add_argument('--request', required=True)
    parser.add_argument('--out', required=False, default='')
    parser.add_argument('--score-out', required=False, default='')
    parser.add_argument('--progress', required=False, default='')
    args = parser.parse_args()

    job = json.loads(Path(args.request).read_text(encoding='utf-8'))
    progress_path = Path(args.progress) if args.progress else None
    update_stage(progress_path, 'ACE-Music V1 Flash 엔진을 준비하고 있습니다')

    folder = ENGINE_ROOT / 'ace-music-flash'
    cli = song_flash_runtime.find_cli(folder)
    if not cli:
        raise RuntimeError('ACE-Music V1 Flash 실행 파일(acemusic)을 찾을 수 없습니다. 소리숲 설정에서 먼저 설치해 주세요.')
    models_path = song_flash_runtime.resolve_models_dir(folder)
    if not models_path:
        raise RuntimeError(
            'ACE-Music V1 Flash 모델 파일이 설치되어 있지 않습니다. '
            '소리숲 설정 → 모델 설치 탭에서 ACE-Music V1 Flash를 먼저 설치해 주세요.'
        )

    settings = job.get('settings') or {}
    options = song_flash_runtime.normalize_options(settings.get('songFlash'))
    prompt = (job.get('generationPrompt') or job.get('prompt') or '').strip()
    lyrics = '' if options.get('instrumental') else (job.get('lyrics') or '').strip()
    seed = options['seed'] if options.get('seed') is not None else int(job.get('seed') or 42)

    env = {
        **os.environ,
        'HF_HUB_DISABLE_TELEMETRY': '1',
        'DO_NOT_TRACK': '1',
        'ACEMUSIC_HOME': str(folder),
    }
    if options.get('lowVram'):
        env['ACEMUSIC_AUDIO_VRAM_GIB'] = '4.5'

    _ensure_service_started(cli, folder, models_path, options, env, progress_path)
    song_flash_runtime.stop_active_song(folder)

    with tempfile.TemporaryDirectory(prefix='sorisoop-flash-') as tmp_dir:
        tmp = Path(tmp_dir)
        lyrics_file = None
        if lyrics:
            lyrics_file = tmp / 'lyrics.txt'
            lyrics_file.write_text(lyrics, encoding='utf-8')
        score_file = None
        if options.get('abcScore'):
            score_file = tmp / 'score.abc'
            score_file.write_text(options['abcScore'], encoding='utf-8')

        if args.phase == 'abc':
            update_stage(progress_path, 'ABC 악보 초안을 생성하고 있습니다')
            draft_score = tmp / 'draft.abc'
            draft_wav = tmp / 'draft.wav'
            cmd = song_flash_runtime.build_cli_command(
                cli,
                prompt,
                options,
                out_path=draft_wav,
                seed=seed,
                lyrics_file=lyrics_file,
                score_output=draft_score,
                abc_only=True,
            )
            proc = subprocess.Popen(
                cmd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding='utf-8',
                errors='replace',
            )
            out_lines = []
            song_id_box = {'id': None}

            def _drain():
                assert proc.stdout is not None
                for raw_line in proc.stdout:
                    out_lines.append(raw_line)
                    if not song_id_box['id']:
                        m = re.search(r'\bSong\s+([a-f0-9]{6,32})\b', raw_line)
                        if m:
                            song_id_box['id'] = m.group(1)

            reader = threading.Thread(target=_drain, daemon=True)
            reader.start()

            score_text = ''
            last_candidate = ''
            stable_hits = 0
            while proc.poll() is None:
                # 1) Check if draft_score file was already written
                if draft_score.is_file():
                    try:
                        file_candidate = draft_score.read_text(encoding='utf-8').strip()
                    except OSError:
                        file_candidate = ''
                    if file_candidate and ('X:' in file_candidate or 'M:' in file_candidate or 'K:' in file_candidate):
                        score_text = file_candidate
                        if song_id_box['id']:
                            subprocess.run([str(cli), 'stop', song_id_box['id']], env=env, capture_output=True, timeout=5)
                        proc.terminate()
                        try:
                            proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                        break

                sid = song_id_box['id']
                if sid:
                    # 2) Check ps --json stage AND poll show --score directly
                    abc_done = False
                    try:
                        ps_res = subprocess.run(
                            [str(cli), 'ps', '--json'],
                            env=env,
                            capture_output=True,
                            text=True,
                            timeout=5,
                        )
                        ps_text = (ps_res.stdout or '').lower()
                        abc_done = (
                            '"stage":"music"' in ps_text or '"stage": "music"' in ps_text
                            or '"stage":"audio"' in ps_text or '"stage": "audio"' in ps_text
                            or '"stage":"dit"' in ps_text or '"stage": "dit"' in ps_text
                            or '"stage":"decode"' in ps_text or '"stage": "decode"' in ps_text
                            or '"stage":"render"' in ps_text or '"stage": "render"' in ps_text
                        )
                    except Exception:
                        abc_done = False

                    try:
                        show_res = subprocess.run(
                            [str(cli), 'show', sid, '--score'],
                            env=env,
                            capture_output=True,
                            text=True,
                            timeout=10,
                        )
                        candidate = (show_res.stdout or '').strip()
                    except Exception:
                        candidate = ''
                        show_res = None

                    if show_res and show_res.returncode == 0 and candidate and ('X:' in candidate or 'M:' in candidate or 'K:' in candidate):
                        if candidate == last_candidate:
                            stable_hits += 1
                        else:
                            last_candidate = candidate
                            stable_hits = 1
                        if abc_done or ('|' in candidate and stable_hits >= 2):
                            score_text = candidate
                            subprocess.run([str(cli), 'stop', sid], env=env, capture_output=True, timeout=5)
                            proc.terminate()
                            try:
                                proc.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                            break
                time.sleep(1.5)

            reader.join(timeout=3)
            if not score_text:
                if proc.returncode != 0:
                    detail = ''.join(out_lines).strip()
                    raise RuntimeError(f'ABC 악보 생성에 실패했습니다: {detail[:400]}')
                if draft_score.is_file():
                    score_text = draft_score.read_text(encoding='utf-8').strip()
                elif song_id_box['id']:
                    show_res = subprocess.run(
                        [str(cli), 'show', song_id_box['id'], '--score'],
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=10,
                    )
                    score_text = (show_res.stdout or '').strip()
            if not score_text:
                raise RuntimeError('ABC 악보 초안을 추출하지 못했습니다. 잠시 후 다시 시도해 주세요.')
            if args.out:
                Path(args.out).write_text(score_text, encoding='utf-8')
            print(score_text, flush=True)
            return

        raw_out = tmp / 'raw_output.wav'
        stage_msg = '가사 없는 연주곡을 생성하고 있습니다' if (options.get('instrumental') or not lyrics) else 'ACE-Music V1 Flash로 노래를 생성하고 있습니다'
        update_stage(progress_path, stage_msg)

        score_out_path = Path(args.score_out) if args.score_out else None
        score_output_arg = None
        if score_out_path:
            score_out_path.parent.mkdir(parents=True, exist_ok=True)
            if score_file is not None:
                score_out_path.write_text(options['abcScore'], encoding='utf-8')
            elif options.get('abcMode'):
                score_output_arg = score_out_path

        cmd = song_flash_runtime.build_cli_command(
            cli,
            prompt,
            options,
            out_path=raw_out,
            seed=seed,
            lyrics_file=lyrics_file,
            score_file=score_file,
            score_output=score_output_arg,
            abc_only=False,
        )
        print('[flash] command:', ' '.join(cmd), flush=True)
        proc = subprocess.run(cmd, env=env)
        if proc.returncode != 0:
            raise SystemExit(proc.returncode)
        if not raw_out.is_file():
            raise RuntimeError('ACE-Music V1 Flash가 출력 오디오 파일을 생성하지 않았습니다.')

        update_stage(progress_path, '완성된 노래를 저장하고 있습니다')
        final_out = Path(args.out)
        final_out.parent.mkdir(parents=True, exist_ok=True)
        title_text = (job.get('title') or job.get('prompt') or '').strip()
        peak_db = settings.get('peakDb', -8)
        normalize_output_wav(
            raw_out,
            final_out,
            peak_db,
            title=title_text,
        )
        if options.get('deHarsh'):
            update_stage(progress_path, '보컬 고역 쇳소리를 부드럽게 다듬고 있습니다')
            apply_vocal_deharsh_wav(final_out, peak_db=peak_db, title=title_text)
        update_stage(progress_path, '노래 생성 완료')


if __name__ == '__main__':
    main()
