import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

import engine
import exaone_lyrics
import installer
import model_manager
import qwen_tts_voice
import song_duration
import song_expert
import song_flash_runtime
import storage
import translation
import updates
from app_paths import background_options
from audio_processing import validate_peak_db

storage.configure_caches()

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('LOCAL_MUSIC_DATA', str(Path.home() / '.local-music-studio')))
LOCK = threading.Lock()
THEME_HOOK = None
MAXIMIZE_HOOK = None
PAYPAL_SPONSOR_URL = 'https://www.paypal.com/paypalme/tech1010?locale.x=ko_KR&country.x=KR'

def open_paypal():
    open_external(PAYPAL_SPONSOR_URL)

def open_external(url):
    """Open a server-validated URL with the OS default browser."""
    system = platform.system()
    if system == 'Windows':
        os.startfile(url)
    else:
        subprocess.run(['open' if system == 'Darwin' else 'xdg-open', url], check=True, timeout=10)


def reveal_file(path):
    path = Path(path).resolve()
    system = platform.system()
    if system == 'Darwin':
        if path.is_file():
            subprocess.Popen(['open', '-R', str(path)])
        else:
            subprocess.Popen(['open', str(path)])
    elif system == 'Windows':
        if path.is_file():
            subprocess.Popen(['explorer', f'/select,{path}'])
        else:
            os.startfile(str(path))
    else:
        subprocess.Popen(['xdg-open', str(path if path.is_dir() else path.parent)])


def open_result_folder(ident):
    if not isinstance(ident, str) or not re.fullmatch(r'[a-f0-9]{32}', ident):
        raise ValueError('잘못된 생성 결과 ID입니다.')
    record = DATA / 'jobs' / f'{ident}.json'
    title = ''
    if record.is_file():
        try:
            job = json.loads(record.read_text('utf-8'))
            title = (job.get('title') or job.get('prompt') or '').strip()
        except Exception:
            pass

    import unicodedata
    candidates = [
        Path.home() / 'Downloads',
        Path.home() / 'Music',
        Path.home() / 'Desktop',
    ]
    target_file = None
    title_nfc = unicodedata.normalize('NFC', title) if title else ''

    for folder in candidates:
        if folder.is_dir():
            for ext in ('.mp3', '.wav'):
                for p in folder.glob(f'*{ext}'):
                    p_nfc = unicodedata.normalize('NFC', p.name)
                    if (title_nfc and title_nfc in p_nfc) or (ident in p.name):
                        target_file = p
                        break
                if target_file:
                    break
        if target_file:
            break

    if target_file and target_file.is_file():
        reveal_file(target_file)
        return {'ok': True, 'path': str(target_file)}

    internal_wav = DATA / 'audio' / f'{ident}.wav'
    if internal_wav.is_file():
        reveal_file(internal_wav)
        return {'ok': True, 'path': str(internal_wav)}

    downloads = Path.home() / 'Downloads'
    reveal_file(downloads if downloads.is_dir() else Path.home())
    return {'ok': True, 'path': str(downloads if downloads.is_dir() else Path.home())}

EXIT_HOOK = None

def schedule_exit():
    if not callable(EXIT_HOOK):
        return
    def _exit():
        time.sleep(0.6)
        try:
            EXIT_HOOK()
        except Exception:
            os._exit(0)
            return
        time.sleep(2.0)
        os._exit(0)
    threading.Thread(target=_exit, daemon=True).start()

MODELS = {
    'small-music': {'name': 'Stable Audio 3 Small-Music', 'minSeconds': 10, 'maxSeconds': 120, 'vocals': False, 'mode': 'bgm'},
    'medium': {'name': 'Stable Audio 3 Medium · 고품질', 'minSeconds': 10, 'maxSeconds': 380, 'vocals': False, 'mode': 'bgm'},
    'small-sfx': {'name': 'Stable Audio 3 Small-SFX · 효과음', 'minSeconds': 1, 'maxSeconds': 60, 'vocals': False, 'mode': 'sfx'},
    'ace-step': {'name': 'ACE-Step 1.5', 'minSeconds': 10, 'maxSeconds': 600, 'vocals': True, 'mode': 'song'},
    'ace-music-flash': {'name': 'ACE-Music V1 Flash', 'minSeconds': 10, 'maxSeconds': 600, 'vocals': True, 'mode': 'song-flash'},
}

def command(args):
    try:
        return subprocess.check_output(args, timeout=5, stderr=subprocess.DEVNULL, text=True,**background_options()).strip()
    except (OSError, subprocess.SubprocessError):
        return ''

def diagnose():
    system = platform.system()
    os_name = system
    total = available = None
    chip = platform.processor() or platform.machine()
    gpu = []
    if system == 'Darwin':
        mac_ver = platform.mac_ver()[0] or command(['sw_vers', '-productVersion'])
        os_name = f'macOS {mac_ver}'.strip()
        chip = command(['sysctl', '-n', 'machdep.cpu.brand_string']) or chip
        raw = command(['sysctl', '-n', 'hw.memsize'])
        total = int(raw) if raw.isdigit() else None
        vm = command(['vm_stat'])
        try:
            import re
            page = int(re.search(r'page size of (\d+) bytes', vm)[1])
            counts = dict(re.findall(r'([^\n:]+):\s+(\d+)', vm))
            available = sum(int(counts.get(k, 0)) for k in ('Pages free', 'Pages inactive', 'Pages speculative')) * page
        except (TypeError, ValueError):
            pass
    elif system == 'Linux':
        try:
            values = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text(encoding='utf-8').splitlines())
            total = int(values['MemTotal'].split()[0]) * 1024
            available = int(values['MemAvailable'].split()[0]) * 1024
        except (OSError, KeyError, ValueError):
            pass
    elif system == 'Windows':
        rel = platform.release()
        try:
            build = int(platform.version().split('.')[2])
            if build >= 22000:
                rel = '11'
        except Exception:
            pass
        os_name = f'Windows {rel}'.strip()
        try:
            import ctypes
            class Memory(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ('total', 'available', 'pageTotal', 'pageAvailable', 'virtualTotal', 'virtualAvailable', 'extended')]
            mem = Memory()
            mem.length = ctypes.sizeof(mem)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                total, available = mem.total, mem.available
        except (AttributeError, OSError):
            pass
    raw_gpu = command(['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'])
    for line in raw_gpu.splitlines():
        try:
            name, size = line.rsplit(',', 1)
            gpu.append({'name': name.strip(), 'vramGB': round(float(size) / 1024, 1)})
        except ValueError:
            pass
    apple = system == 'Darwin' and platform.machine() == 'arm64'
    has_nvidia = any(g.get('vramGB', 0) >= 5.5 for g in gpu)
    return {'os': os_name, 'chip': chip, 'appleSilicon': apple, 'cudaEligible': has_nvidia, 'cpuCores': os.cpu_count(),
            'ramGB': round(total / 1024**3, 1) if total else None,
            'availableGB': round(available / 1024**3, 1) if available is not None else None,
            'availableNote': 'OS가 보고한 가용량의 근사치이며 실제 생성 메모리 한도와 다릅니다.',
            'gpu': gpu, 'diskFreeGB': round(shutil.disk_usage(ROOT).free / 1024**3, 1), 'checkedAt': time.time()}

def recommend(info, mode='bgm'):
    ram = info.get('ramGB') or 0
    free = info.get('availableGB')
    vram = max((g['vramGB'] for g in info.get('gpu', [])), default=0)
    has_nvidia = any(g.get('vramGB', 0) >= 5.5 for g in info.get('gpu', []))
    song = mode == 'song'
    flash = mode == 'song-flash'
    sfx = mode == 'sfx'
    model = 'ace-music-flash' if flash else ('ace-step' if song else ('small-sfx' if sfx else 'small-music'))
    limited = ram < 12 or (free is not None and free < 4)
    seconds = 3 if sfx else (60 if flash else (30 if limited or song else 60))
    warnings = []
    if song:
        warnings.append('가사를 직접 입력하세요. 짧은 노래부터 시작하고, 발음과 가사 반영 여부를 들어보세요.')
        if ram < 12 and not has_nvidia:
            warnings.append('8GB급 환경에서는 노래 모델의 안정적인 실행을 보장할 수 없습니다.')
        if not info.get('appleSilicon') and not has_nvidia:
            warnings.append('외장 GPU가 없으면 CPU 모드로 실행되어 노래 생성에 수 분이 소요될 수 있습니다.')
    if flash:
        if vram and vram <= 8.5:
            warnings.append('8GB VRAM 환경에서는 고급 옵션에서 저VRAM 모드를 켜는 것을 권장합니다.')
        elif not info.get('appleSilicon') and not has_nvidia:
            warnings.append('외장 GPU가 없으면 CPU 모드로 실행되어 생성 시간이 길어질 수 있습니다.')
    if free is not None and free < 3:
        warnings.append('현재 가용 메모리가 적습니다. 다른 앱을 종료한 뒤 다시 진단하세요.')
    backend = 'apple' if info.get('appleSilicon') else ('cuda' if (has_nvidia and (song or flash)) else 'cpu')
    basis = '사양 기반 추천' + (' · NVIDIA GPU(CUDA) 가속' if (has_nvidia and (song or flash)) else (' · Apple Silicon 가속' if info.get('appleSilicon') else ' · CPU 호환'))
    return {'model': model, 'backend': backend,
            'seconds': seconds, 'recommendedSeconds': seconds, 'batchSize': 1,
            'basis': basis, 'warnings': warnings,
            'gpuNote': 'NVIDIA GPU 감지 시 고속 CUDA 가속 모드로 구동됩니다.' if has_nvidia else 'NVIDIA 장치 발견 여부는 실행 라이브러리 호환성을 보장하지 않습니다.',
            'estimatedTime': None}

def read_settings():
    try:
        return json.loads((DATA / 'settings.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'policy': 'auto', 'mode': 'bgm'}

def validate(settings):
    settings=dict(settings)
    if settings.get('policy') not in ('auto', 'fixed', 'manual') or settings.get('mode') not in ('bgm', 'song', 'sfx', 'song-flash'):
        raise ValueError('설정 방식 또는 제작 모드를 확인하세요.')
    if type(settings.get('instrumental', False)) is not bool:
        raise ValueError('Instrumental 옵션을 확인하세요.')
    if settings.get('instrumental') and settings.get('mode') == 'song' and settings.get('durationMode') == 'auto':
        raise ValueError('연주곡은 길이를 직접 지정해 주세요.')
    duration_mode=settings.get('durationMode','manual')
    if duration_mode not in ('manual','auto') or (duration_mode=='auto' and settings['mode'] not in ('song', 'song-flash')):
        raise ValueError('자동 길이는 노래 만들기에서만 사용할 수 있습니다.')
    if settings['mode'] == 'song-flash':
        settings['songFlash'] = song_flash_runtime.normalize_options(settings.get('songFlash'))
        if settings['songFlash']['durationMode'] == 'auto':
            settings['durationMode'] = 'auto'
            settings['seconds'] = None
        else:
            settings['durationMode'] = 'manual'
            settings['seconds'] = settings['songFlash']['seconds']
        settings['instrumental'] = bool(settings['songFlash']['instrumental'])
    auto_length=song_duration.automatic(settings) or (settings['mode'] == 'song-flash' and settings.get('durationMode') == 'auto')
    if auto_length:settings['seconds']=None
    if settings['policy'] != 'auto':
        model = settings.get('model')
        if model not in MODELS:
            raise ValueError('지원하지 않는 모델입니다.')
        if settings['mode'] == 'song' and not MODELS[model]['vocals']:
            raise ValueError('이 모델은 가사 기반 노래를 지원하지 않습니다.')
        if settings['mode'] != 'song' and MODELS[model].get('mode') != settings['mode']:
            raise ValueError('제작 모드에 맞는 모델을 선택하세요.')
        seconds = settings.get('seconds')
        min_sec = MODELS[model].get('minSeconds', 10)
        if not auto_length and (type(seconds) is not int or not min_sec <= seconds <= MODELS[model]['maxSeconds']):
            raise ValueError('음악 길이가 모델 지원 범위를 벗어났습니다.')
        if settings.get('backend') not in ('cpu', 'apple', 'cuda'):
            raise ValueError('실행 방식을 확인하세요.')
    if settings['policy'] == 'auto':
        if 'model' in settings:
            if settings['model'] not in MODELS or MODELS[settings['model']].get('mode') != settings['mode']:
                raise ValueError('제작 모드에 맞는 모델을 선택하세요.')
        if 'seconds' in settings:
            default_model = 'ace-music-flash' if settings['mode'] == 'song-flash' else ('ace-step' if settings['mode'] == 'song' else ('small-sfx' if settings['mode'] == 'sfx' else 'small-music'))
            model = settings.get('model', default_model)
            seconds = settings['seconds']
            min_sec = MODELS[model].get('minSeconds', 10)
            if not auto_length and (type(seconds) is not int or not min_sec <= seconds <= MODELS[model]['maxSeconds']):
                raise ValueError('음악 길이가 모델 지원 범위를 벗어났습니다.')
    if settings.get('songQuality','light') not in ('light','quality'):raise ValueError('노래 품질 모델을 확인하세요.')
    if 'exaoneApiKey' in settings:
        key = settings['exaoneApiKey']
        if key is not None and not isinstance(key, str):
            raise ValueError('API 키 형식이 올바르지 않습니다.')
    if 'exaoneTimeout' in settings:
        t = settings['exaoneTimeout']
        if t is not None:
            try:
                t_int = int(t)
                if t_int < 0:
                    raise ValueError
                settings['exaoneTimeout'] = t_int
            except (ValueError, TypeError):
                raise ValueError('대기 시간 형식이 올바르지 않습니다.')
    validate_peak_db(settings.get('peakDb', -8))
    if 'songExpert' in settings:settings['songExpert']=song_expert.normalize(settings['songExpert'])
    return {k: settings[k] for k in ('policy', 'mode', 'model', 'seconds', 'backend', 'peakDb', 'durationMode', 'songQuality', 'songExpert', 'songFlash', 'instrumental', 'exaoneApiKey', 'exaoneTimeout') if k in settings}

def resolve_generation_settings(settings, info):
    resolved = dict(settings)
    if resolved['policy'] == 'auto':
        rec = recommend(info, resolved['mode'])
        resolved['backend'] = rec['backend']
        resolved.setdefault('model', rec['model'])
        if not song_duration.automatic(resolved):resolved.setdefault('seconds', rec['seconds'])
    return resolved


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def local_host(self):
        return self.headers.get('Host', '').split(':')[0] in ('127.0.0.1', 'localhost')

    def do_GET(self):
        if not self.local_host():
            return self.reply({'error': '로컬 주소로 접속하세요.'}, 403)
        if self.path == '/api/session' and hasattr(self.server,'studio_session'):
            return self.reply(self.server.studio_session)
        if self.path == '/api/setup':
            return self.reply(installer.status())
        if self.path == '/api/models/manage':
            try:
                return self.reply(model_manager.list_models())
            except Exception as error:
                return self.reply({'error': f'모델 목록을 확인하지 못했습니다: {error}'}, 500)
        if self.path == '/api/trash':
            try:return self.reply({'items': engine.trash_history()})
            except OSError:return self.reply({'error': '휴지통 목록을 읽을 수 없습니다.'}, 500)
        if self.path == '/api/jobs':
            return self.reply({'jobs': engine.history()})
        if self.path == '/api/tts/status':
            return self.reply(qwen_tts_voice.status())
        if self.path == '/api/tts/list':
            return self.reply({'items': qwen_tts_voice.list_previews()})
        if self.path.startswith('/tts-audio/'):
            path_only, _, query = self.path.partition('?')
            match = re.fullmatch(r'/tts-audio/([a-f0-9]{32})\.(wav|mp3)', path_only)
            if not match:
                return self.reply({'error': '잘못된 파일 경로'}, 404)
            ident, ext = match[1], match[2]
            try:
                if ext == 'mp3':
                    path, meta = qwen_tts_voice.export_mp3(ident)
                else:
                    path, meta = qwen_tts_voice.resolve_preview_path(ident)
            except (ValueError, FileNotFoundError):
                return self.reply({'error': '파일을 찾을 수 없습니다.'}, 404)
            except Exception as e:
                return self.reply({'error': f'파일 변환 실패: {e}'}, 500)
            if 'download=1' in query:
                raw = path.read_bytes()
                fname = qwen_tts_voice.download_filename(ident, meta, ext)
                ascii_fallback = f'sorisup_voice_{ident[:6]}.{ext}'
                self.send_response(200)
                self.send_header('Content-Type', 'audio/mpeg' if ext == 'mp3' else 'audio/wav')
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Content-Disposition', f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quote(fname, safe="")}')
                self.end_headers()
                self.wfile.write(raw)
                return
            return self.serve_audio(path)
        if self.path == '/api/reference-audio':
            return self.reply({'items': engine.list_reference_audios()})
        if self.path.startswith('/reference-audio/'):
            match = re.fullmatch(r'/reference-audio/([a-f0-9]{32})(\.[a-z0-9]+)', self.path)
            if not match:
                return self.reply({'error': '잘못된 파일 경로'}, 404)
            try:
                path, meta = engine.resolve_reference_audio_path(match[1])
            except (ValueError, FileNotFoundError):
                return self.reply({'error': '파일을 찾을 수 없습니다.'}, 404)
            if meta['ext'] != match[2] or not path.exists():
                return self.reply({'error': '파일을 찾을 수 없습니다.'}, 404)
            return self.serve_audio(path)
        if self.path.startswith('/audio/'):
            if not re.fullmatch(r'/audio/[a-f0-9]{32}\.(?:wav|mp3|abc)', self.path):
                return self.reply({'error': '잘못된 파일 경로'}, 404)
            ident = self.path[7:39]
            if self.path.endswith('.abc'):
                path = engine.DATA / 'audio' / f'{ident}.abc'
                if not path.exists():
                    return self.reply({'error': '악보 파일을 찾을 수 없습니다.'}, 404)
                body = path.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path.endswith('.mp3'):
                try:
                    path = engine.export_mp3(ident)
                except FileNotFoundError:
                    return self.reply({'error': '파일을 찾을 수 없습니다.'}, 404)
                except (ValueError, wave.Error) as error:
                    return self.reply({'error': str(error)}, 400)
                except Exception:
                    return self.reply({'error': 'MP3 변환에 실패했습니다. 다시 시도하거나 WAV로 다운로드해 주세요.'}, 503)
            else:
                try:
                    path = engine.prepare_wav(ident)
                except FileNotFoundError:
                    return self.reply({'error': '파일을 찾을 수 없습니다.'}, 404)
                except Exception:
                    path = engine.DATA / 'audio' / f'{ident}.wav'
            if not path.exists():
                return self.reply({'error': '파일을 찾을 수 없습니다.'}, 404)
            return self.serve_audio(path)
        if self.path == '/api/status':
            info = diagnose()
            settings = read_settings()
            return self.reply({'system': info, 'settings': settings, 'translationReady': translation.ready(), 'recommendation': recommend(info, settings.get('mode', 'bgm')), 'models': MODELS, 'engineReady': engine.ready('apple' if info['appleSilicon'] else ('cuda' if info.get('cudaEligible') else 'cpu')), 'engines': {b: engine.ready(b) for b in ('apple', 'cpu', 'cuda')}, 'sa3Models': {b: {m: engine.sa3_model_ready(b, m) for m in ('small-music', 'medium', 'small-sfx')} for b in ('apple', 'cpu', 'cuda')}, 'songEngines': {b: engine.ready(b, 'ace-step') for b in ('apple', 'cpu', 'cuda')}, 'flashEngineReady': engine.ready('apple' if info['appleSilicon'] else ('cuda' if info.get('cudaEligible') else 'cpu'), 'ace-music-flash'), 'flashRuntime': song_flash_runtime.describe(), 'songPlanners':{q:engine.planner_ready(q) for q in ('light','quality')}, 'hasExaoneApiKey': bool(settings.get('exaoneApiKey')), 'exaoneTimeout': settings.get('exaoneTimeout', exaone_lyrics.DEFAULT_REQUEST_TIMEOUT)})
        paths = {'/': 'index.html', '/style.css': 'style.css', '/abcjs-basic-min.js': 'abcjs-basic-min.js', '/app.js': 'app.js', '/generation-options.js': 'generation-options.js', '/expert-settings.js': 'expert-settings.js', '/studio-modes.js': 'studio-modes.js', '/studio-settings.js': 'studio-settings.js', '/song-workshop.js': 'song-workshop.js', '/song-flash.js': 'song-flash.js', '/tts-voice.js': 'tts-voice.js', '/presets.js': 'presets.js', '/player.js': 'player.js', '/icons.js': 'icons.js', '/setup.js': 'setup.js', '/updates.js': 'updates.js', '/fonts/NotoSansKR-Variable.ttf': 'fonts/NotoSansKR-Variable.ttf', '/fonts/Mulmaru.ttf': 'fonts/Mulmaru.ttf', '/fonts/PIDvl.ttf': 'fonts/PIDvl.ttf', '/fonts/x12y12pxMaruMinyaHangul.ttf': 'fonts/x12y12pxMaruMinyaHangul.ttf', '/icons/sorisup.svg': 'icons/sorisup.svg', '/icons/chatgpt.svg': 'icons/chatgpt.svg', '/icons/claude.ico': 'icons/claude.ico', '/icons/gemini.png': 'icons/gemini.png'}
        paths.update({'/spon/'+name: '../spon/'+name for name in ('spon.svg', 'kakaobank.png', 'paypal.png')})
        if self.path not in paths:
            return self.reply({'error': '찾을 수 없습니다.'}, 404)
        path = ROOT / 'web' / paths[self.path]
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', {'html': 'text/html; charset=utf-8', 'css': 'text/css', 'js': 'text/javascript', 'svg': 'image/svg+xml', 'ico': 'image/x-icon', 'png': 'image/png', 'ttf': 'font/ttf'}[path.suffix[1:]])
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def serve_audio(self, path):
        import re
        size=path.stat().st_size
        start,end=0,size-1
        requested=self.headers.get('Range')
        if requested:
            match=re.fullmatch(r'bytes=(\d*)-(\d*)',requested)
            if not match or not any(match.groups()):
                start=size
            elif not match[1]:
                length=int(match[2]);start=max(0,size-length)
                if length==0:start=size
            else:
                start=int(match[1]);end=min(int(match[2]),size-1) if match[2] else size-1
            if start>=size or start>end:
                self.send_response(416)
                self.send_header('Content-Range',f'bytes */{size}')
                self.send_header('Content-Length','0');self.end_headers();return
        self.send_response(206 if requested else 200)
        mime_types = {
            '.mp3': 'audio/mpeg',
            '.wav': 'audio/wav',
            '.flac': 'audio/flac',
            '.ogg': 'audio/ogg',
            '.opus': 'audio/opus',
            '.m4a': 'audio/mp4',
        }
        self.send_header('Content-Type', mime_types.get(path.suffix.lower(), 'audio/wav'))
        self.send_header('Accept-Ranges','bytes')
        if requested:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.send_header('Content-Length',str(max(0,end-start+1)))
        self.end_headers()
        with path.open('rb') as stream:
            stream.seek(start);remaining=end-start+1
            while remaining>0:
                chunk=stream.read(min(65536,remaining))
                if not chunk:break
                try:self.wfile.write(chunk)
                except (BrokenPipeError,ConnectionResetError):break
                remaining-=len(chunk)

    def do_POST(self):
        if not self.local_host():
            return self.reply({'error': '로컬 주소로 접속하세요.'}, 403)
        # Only the local app may change local settings; reject cross-origin requests.
        if self.headers.get('Origin') not in (None, 'http://' + self.headers.get('Host', '')):
            return self.reply({'error': '외부 페이지의 요청은 허용하지 않습니다.'}, 403)
        if self.path in ('/api/updates/check', '/api/updates/open/release', '/api/updates/open/download'):
            try:
                result = updates.check()
                if self.path != '/api/updates/check':
                    if not result.get('available') or not result.get('releaseUrl'):
                        raise ValueError('새 버전 정보를 확인할 수 없습니다.')
                    open_external(result['releaseUrl'])
                    if self.path.endswith('/download'):
                        schedule_exit()
                    return self.reply({'ok': True, 'closing': self.path.endswith('/download')})
                return self.reply(result)
            except Exception:
                return self.reply({'error': '업데이트 정보를 확인하거나 링크를 열지 못했습니다. 인터넷 연결을 확인한 뒤 다시 시도해 주세요.'}, 503)
        if self.path == '/api/setup':
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=1024:raise ValueError('잘못된 요청 크기입니다.')
                body=json.loads(self.rfile.read(length))
                if not isinstance(body,dict):raise ValueError('잘못된 준비 요청입니다.')
                return self.reply(installer.start(body.get('component')),202)
            except (ValueError,RuntimeError) as error:
                return self.reply({'error':str(error)},400)
        if self.path == '/api/setup/cancel':
            try:
                return self.reply(installer.cancel())
            except Exception as error:
                return self.reply({'error': f'설치 중단에 실패했습니다: {error}'}, 500)
        if self.path == '/api/models/delete':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 1024:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 삭제 요청입니다.')
                return self.reply(model_manager.delete_model(body.get('id')))
            except (ValueError, RuntimeError) as error:
                return self.reply({'error': str(error)}, 400)
            except OSError as error:
                return self.reply({'error': f'모델 파일을 삭제하지 못했습니다: {error}'}, 500)
        if self.path == '/api/settings/model-folder':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 폴더 설정 요청입니다.')
                return self.reply(model_manager.set_model_folder(body.get('path'), reset=bool(body.get('reset'))))
            except (ValueError, RuntimeError) as error:
                return self.reply({'error': str(error)}, 400)
            except OSError as error:
                return self.reply({'error': f'모델 설치 폴더를 변경하지 못했습니다: {error}'}, 500)
        if self.path == '/api/settings/model-folder/delete':
            try:
                return self.reply(model_manager.delete_model_folder())
            except (ValueError, RuntimeError) as error:
                return self.reply({'error': str(error)}, 400)
            except OSError as error:
                return self.reply({'error': f'설치 폴더를 삭제하지 못했습니다: {error}'}, 500)
        if self.path == '/api/settings/browse-folder':
            try:
                chosen = model_manager.browse_folder()
                return self.reply({'path': chosen, 'cancelled': chosen is None})
            except RuntimeError as error:
                return self.reply({'error': str(error)}, 400)
            except Exception as error:
                return self.reply({'error': f'폴더 선택 창을 열지 못했습니다: {error}'}, 500)
        if self.path == '/api/window-theme':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                body = json.loads(self.rfile.read(length)) if 0 < length <= 256 else {}
                theme = body.get('theme', 'light') if isinstance(body, dict) else 'light'
                if THEME_HOOK:
                    THEME_HOOK(theme)
                return self.reply({'ok': True})
            except Exception:
                return self.reply({'ok': False})
        if self.path == '/api/window-maximize':
            try:
                if MAXIMIZE_HOOK:
                    MAXIMIZE_HOOK()
                return self.reply({'ok': True})
            except Exception:
                return self.reply({'ok': False})
        if self.path == '/api/app-exit':
            try:
                schedule_exit()
                return self.reply({'ok': True})
            except Exception:
                return self.reply({'ok': False})
        if self.path == '/api/sponsor/paypal':
            try:
                open_paypal()
                return self.reply({'ok': True})
            except (OSError, subprocess.SubprocessError):
                return self.reply({'error': '기본 브라우저를 열지 못했습니다. 잠시 후 다시 시도해 주세요.'}, 500)
        if self.path == '/api/rename':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 제목 수정 요청입니다.')
                return self.reply(engine.rename_result(body.get('id'), body.get('title')))
            except FileNotFoundError as e:
                return self.reply({'error': str(e)}, 404)
            except (ValueError, TypeError) as e:
                return self.reply({'error': str(e)}, 400)
            except OSError:
                return self.reply({'error': '제목을 저장할 수 없습니다. 다시 시도해 주세요.'}, 500)
        if self.path == '/api/open-folder':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 요청입니다.')
                return self.reply(open_result_folder(body.get('id')))
            except ValueError as e:
                return self.reply({'error': str(e)}, 400)
            except Exception as e:
                return self.reply({'error': f'폴더를 열지 못했습니다: {e}'}, 500)
        if self.path == '/api/trash/empty':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 400000:raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):raise ValueError('잘못된 휴지통 비우기 요청입니다.')
                return self.reply(engine.empty_trash(body.get('ids')))
            except (ValueError, TypeError) as error:
                return self.reply({'error': str(error)}, 400)
            except OSError:
                return self.reply({'error': '휴지통을 비울 수 없습니다. 파일 접근 권한을 확인하세요.'}, 500)
        if self.path == '/api/delete':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 65536:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 삭제 요청입니다.')
                ids = body.get('ids')
                if ids is not None:
                    if not isinstance(ids, list) or not ids:
                        raise ValueError('삭제할 항목을 1개 이상 선택하세요.')
                    deleted_count = 0
                    errors = []
                    for ident in ids:
                        try:
                            engine.delete_result(ident)
                            deleted_count += 1
                        except (FileNotFoundError, ValueError, OSError) as item_err:
                            errors.append(f'{ident}: {item_err}')
                    if not deleted_count and errors:
                        raise ValueError('선택한 항목을 삭제하지 못했습니다: ' + '; '.join(errors[:3]))
                    return self.reply({'ok': True, 'count': deleted_count, 'errors': errors})
                engine.delete_result(body.get('id'))
                return self.reply({'ok': True, 'count': 1})
            except FileNotFoundError as e:
                return self.reply({'error': str(e)}, 404)
            except (ValueError, TypeError) as e:
                return self.reply({'error': str(e)}, 400)
            except OSError:
                return self.reply({'error': '삭제할 수 없습니다. 파일 접근 권한을 확인하세요.'}, 500)
        if self.path == '/api/exaone/check':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                body = json.loads(self.rfile.read(length)) if 0 < length <= 4096 else {}
                saved_key = read_settings().get('exaoneApiKey', '')
                api_key = ((body.get('apiKey') if isinstance(body, dict) else '') or saved_key or '').strip()
                return self.reply(exaone_lyrics.check_connection(api_key))
            except Exception as error:
                return self.reply({'ok': False, 'status': 'error', 'message': f'연결 확인에 실패했습니다: {error}'}, 500)
        if self.path == '/api/lyrics/generate':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 16384: raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict): raise ValueError('잘못된 요청 형식입니다.')
                saved_settings = read_settings()
                saved_key = saved_settings.get('exaoneApiKey', '')
                api_key = (body.get('apiKey') or saved_key or '').strip()
                timeout_val = body.get('timeout')
                if timeout_val is None:
                    timeout_val = saved_settings.get('exaoneTimeout')
                language = body.get('language', 'ko')
                if language not in ('ko', 'en'):
                    language = 'ko'
                target_engine = body.get('targetEngine', 'ace-step')
                extra_kwargs = {'target_engine': 'ace-music-flash'} if target_engine == 'ace-music-flash' else {}
                result = exaone_lyrics.generate_lyrics(
                    api_key=api_key,
                    prompt=body.get('prompt', ''),
                    genre=body.get('genre', ''),
                    mood=body.get('mood', ''),
                    voice=body.get('voice', ''),
                    tempo=body.get('tempo', ''),
                    timeout=timeout_val,
                    language=language,
                    **extra_kwargs,
                )
                return self.reply({'ok': True, 'data': result})
            except (ValueError, TypeError, KeyError) as e:
                return self.reply({'error': str(e)}, 400)
            except Exception as e:
                return self.reply({'error': f'가사 생성 중 오류가 발생했습니다: {e}'}, 500)
        if self.path == '/api/lyrics/test':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096: raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict): raise ValueError('잘못된 요청 형식입니다.')
                saved_key = read_settings().get('exaoneApiKey', '')
                api_key = (body.get('apiKey') or saved_key or '').strip()
                exaone_lyrics.test_api_key(api_key)
                return self.reply({'ok': True, 'message': 'EXAONE API 키 연결이 확인되었습니다.'})
            except (ValueError, TypeError, KeyError) as e:
                return self.reply({'error': str(e)}, 400)
            except Exception as e:
                return self.reply({'error': f'연결 확인 실패: {e}'}, 500)
        if self.path == '/api/tts/status':
            return self.reply(qwen_tts_voice.status())
        if self.path == '/api/tts/list':
            return self.reply({'items': qwen_tts_voice.list_previews()})
        if self.path.startswith('/tts-audio/'):
            path_only, _, query = self.path.partition('?')
            match = re.fullmatch(r'/tts-audio/([a-f0-9]{32})\.(wav|mp3)', path_only)
            if not match:
                return self.reply({'error': '잘못된 파일 경로'}, 404)
            ident, ext = match[1], match[2]
            try:
                if ext == 'mp3':
                    path, meta = qwen_tts_voice.export_mp3(ident)
                else:
                    path, meta = qwen_tts_voice.resolve_preview_path(ident)
            except (ValueError, FileNotFoundError):
                return self.reply({'error': '파일을 찾을 수 없습니다.'}, 404)
            except Exception as e:
                return self.reply({'error': f'파일 변환 실패: {e}'}, 500)
            if 'download=1' in query:
                raw = path.read_bytes()
                fname = qwen_tts_voice.download_filename(ident, meta, ext)
                ascii_fallback = f'sorisup_voice_{ident[:6]}.{ext}'
                self.send_response(200)
                self.send_header('Content-Type', 'audio/mpeg' if ext == 'mp3' else 'audio/wav')
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Content-Disposition', f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quote(fname, safe="")}')
                self.end_headers()
                self.wfile.write(raw)
                return
            return self.serve_audio(path)
        if self.path == '/api/reference-audio':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= engine.REFERENCE_AUDIO_MAX_BYTES:
                    raise ValueError('참조 오디오 파일은 1바이트 이상 50MB 이하만 등록할 수 있습니다.')
                raw_name = unquote(self.headers.get('X-File-Name', 'reference.wav'))
                raw = self.rfile.read(length)
                return self.reply({'item': engine.save_reference_audio(raw_name, raw)}, 201)
            except ValueError as e:
                return self.reply({'error': str(e)}, 400)
            except OSError:
                return self.reply({'error': '참조 오디오를 저장할 수 없습니다.'}, 500)
        if self.path == '/api/reference-audio/delete':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 1024:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 요청입니다.')
                engine.delete_reference_audio(body.get('id'))
                return self.reply({'ok': True})
            except (ValueError, TypeError) as e:
                return self.reply({'error': str(e)}, 400)
            except FileNotFoundError as e:
                return self.reply({'error': str(e)}, 404)
            except OSError:
                return self.reply({'error': '참조 오디오를 삭제할 수 없습니다.'}, 500)
        if self.path == '/api/tts/setup':
            voice_mode = 'custom'
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if 0 < length <= 1024:
                    body = json.loads(self.rfile.read(length))
                    if isinstance(body, dict) and body.get('voiceMode') in ('custom', 'design'):
                        voice_mode = body['voiceMode']
            except Exception:
                pass
            return self.reply(qwen_tts_voice.start_setup(voice_mode), 202)
        if self.path == '/api/tts/generate':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 16384:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 요청입니다.')
                return self.reply(qwen_tts_voice.generate(
                    body.get('text', ''),
                    body.get('speaker', 'Sohee'),
                    body.get('language', 'Korean'),
                    body.get('instruct', ''),
                    body.get('voiceMode', 'custom'),
                ), 201)
            except ValueError as e:
                return self.reply({'error': str(e)}, 400)
            except RuntimeError as e:
                return self.reply({'error': str(e)}, 503)
            except Exception as e:
                return self.reply({'error': f'음성 생성 실패: {e}'}, 500)
        if self.path == '/api/tts/register':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 2048:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 요청입니다.')
                item = qwen_tts_voice.register_as_reference(body.get('id', ''), body.get('name', ''))
                return self.reply({'item': item}, 201)
            except ValueError as e:
                return self.reply({'error': str(e)}, 400)
            except FileNotFoundError as e:
                return self.reply({'error': str(e)}, 404)
            except OSError:
                return self.reply({'error': '보컬 참조 오디오로 등록할 수 없습니다.'}, 500)
        if self.path == '/api/tts/rename':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 2048:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 요청입니다.')
                item = qwen_tts_voice.rename_preview(body.get('id', ''), body.get('title', ''))
                return self.reply({'item': item})
            except ValueError as e:
                return self.reply({'error': str(e)}, 400)
            except FileNotFoundError as e:
                return self.reply({'error': str(e)}, 404)
            except OSError:
                return self.reply({'error': '음성 이름을 변경할 수 없습니다.'}, 500)
        if self.path == '/api/tts/delete':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 1024:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 요청입니다.')
                qwen_tts_voice.delete_preview(body.get('id', ''))
                return self.reply({'ok': True})
            except ValueError as e:
                return self.reply({'error': str(e)}, 400)
            except FileNotFoundError as e:
                return self.reply({'error': str(e)}, 404)
            except OSError:
                return self.reply({'error': '생성된 음성을 삭제할 수 없습니다.'}, 500)
        if self.path == '/api/cancel':
            engine.cancel()
            return self.reply({'ok': True})
        if self.path == '/api/flash/abc':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 32768:
                    raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('잘못된 요청 형식입니다.')
                result = engine.generate_flash_abc(
                    body.get('prompt', ''),
                    lyrics=body.get('lyrics', ''),
                    options=body.get('options'),
                )
                return self.reply({'ok': True, **result})
            except ValueError as e:
                return self.reply({'error': str(e)}, 400)
            except RuntimeError as e:
                return self.reply({'error': str(e)}, 503)
            except Exception as e:
                return self.reply({'error': f'ABC 악보 생성 실패: {e}'}, 500)
        if self.path == '/api/generate':
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 32768: raise ValueError('잘못된 요청 크기입니다.')
                body = json.loads(self.rfile.read(length))
                settings = validate(body['settings'])
                info = diagnose()
                settings = resolve_generation_settings(settings, info)
                return self.reply(engine.start(settings, body.get('prompt'), info['availableGB'], body.get('lyrics', ''), body.get('language', 'ko'), body.get('title', ''), body.get('negativePrompt', ''), reference_audio_id=body.get('referenceAudioId'), reference_audio_ids=body.get('referenceAudioIds'), edit_spec=body.get('editSpec')), 202)
            except FileNotFoundError as e:
                return self.reply({'error': str(e)}, 404)
            except (ValueError, TypeError, KeyError) as e:
                return self.reply({'error': str(e)}, 400)
        if self.path != '/api/settings':
            return self.reply({'error': '찾을 수 없습니다.'}, 404)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 16384:
                raise ValueError('잘못된 요청 크기입니다.')
            settings = validate(json.loads(self.rfile.read(length)))
            with LOCK:
                DATA.mkdir(parents=True, exist_ok=True)
                tmp = DATA / 'settings.tmp'
                tmp.write_text(json.dumps(settings, ensure_ascii=False), encoding='utf-8')
                tmp.replace(DATA / 'settings.json')
            self.reply({'settings': settings})
        except (ValueError, TypeError, KeyError) as e:
            self.reply({'error': str(e)}, 400)
        except OSError:
            self.reply({'error': '설정을 저장할 수 없습니다.'}, 500)

if __name__ == '__main__':
    import signal
    from local_server import backend_session
    EXIT_HOOK = lambda: os._exit(0)
    def stop(signum,frame):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    try:
        installer.cleanup_interrupted()
        with backend_session(Handler,DATA,int(os.environ.get('PORT','8765'))) as session:
            print('소리숲: '+session.url,flush=True)
            try:
                if session.owned:threading.Event().wait()
                else:print('실행 중인 소리숲 서버를 사용합니다.',flush=True)
            finally:
                if session.owned:
                    installer.shutdown();engine.cancel()
                    deadline=time.monotonic()+5
                    while engine.ACTIVE and time.monotonic()<deadline:time.sleep(.05)
    except KeyboardInterrupt:pass
