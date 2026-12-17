import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app
import engine
import song_flash_runtime


class SongFlashTests(unittest.TestCase):
    def test_normalize_options_defaults_and_bounds(self):
        opts = song_flash_runtime.normalize_options()
        self.assertEqual(opts['durationMode'], 'auto')
        self.assertIsNone(opts['seconds'])
        self.assertFalse(opts['instrumental'])
        self.assertEqual(opts['abcTemperature'], 0.7)
        self.assertEqual(opts['abcTopK'], 30)
        self.assertEqual(opts['maxAbcTokens'], 8192)

        manual = song_flash_runtime.normalize_options({
            'durationMode': 'manual',
            'seconds': 180,
            'bpm': 112,
            'keyscale': 'C major',
            'abcMode': True,
            'lowVram': True,
            'quantization': '4bit',
            'seed': 12345,
        })
        self.assertEqual(manual['seconds'], 180)
        self.assertEqual(manual['bpm'], 112)
        self.assertEqual(manual['keyscale'], 'C major')
        self.assertTrue(manual['abcMode'])
        self.assertTrue(manual['lowVram'])
        self.assertEqual(manual['quantization'], '4bit')
        self.assertEqual(manual['seed'], 12345)

        with self.assertRaises(ValueError):
            song_flash_runtime.normalize_options({'durationMode': 'manual', 'seconds': 5})
        with self.assertRaises(ValueError):
            song_flash_runtime.normalize_options({'bpm': 500})
        with self.assertRaises(ValueError):
            song_flash_runtime.normalize_options({'abcTemperature': 5.0})

    def test_build_cli_command(self):
        opts = song_flash_runtime.normalize_options({
            'durationMode': 'manual',
            'seconds': 90,
            'bpm': 120,
            'keyscale': 'A minor',
            'abcMode': True,
        })
        cmd = song_flash_runtime.build_cli_command(
            '/usr/local/bin/acemusic',
            'warm indie pop',
            opts,
            out_path='/tmp/out.wav',
            seed=77,
            lyrics_file='/tmp/lyrics.txt',
        )
        self.assertEqual(cmd[0], '/usr/local/bin/acemusic')
        self.assertEqual(cmd[1], 'run')
        self.assertIn('120 BPM', cmd[2])
        self.assertIn('key of A minor', cmd[2])
        self.assertIn('--lyrics-file', cmd)
        self.assertIn('--duration', cmd)
        self.assertIn('90', cmd)
        self.assertIn('--abc', cmd)
        self.assertIn('-o', cmd)

        auto_opts = song_flash_runtime.normalize_options({'durationMode': 'auto', 'instrumental': True})
        inst_cmd = song_flash_runtime.build_cli_command(
            '/usr/local/bin/acemusic',
            'calm piano',
            auto_opts,
            out_path='/tmp/inst.wav',
            seed=11,
            lyrics_file='/tmp/ignored.txt',
        )
        self.assertNotIn('--lyrics-file', inst_cmd)
        self.assertNotIn('--duration', inst_cmd)
        self.assertIn('instrumental, no vocals', inst_cmd[2])
        self.assertIn('--format', inst_cmd)

        score_cmd = song_flash_runtime.build_cli_command(
            '/usr/local/bin/acemusic',
            'warm indie pop',
            auto_opts,
            out_path='/tmp/scored.wav',
            seed=12,
            score_file='/tmp/score.abc',
        )
        self.assertIn('--score', score_cmd)
        self.assertIn('/tmp/score.abc', score_cmd)
        self.assertNotIn('--abc', score_cmd)

        svc_cmd = song_flash_runtime.build_service_start_command(
            '/usr/local/bin/acemusic',
            '/tmp/models',
            {'lowVram': True, 'quantization': '4bit'},
        )
        self.assertEqual(svc_cmd[:6], ['/usr/local/bin/acemusic', 'service', 'start', '--model', 'flash', '--models'])
        self.assertIn('--staged', svc_cmd)
        self.assertIn('--bits', svc_cmd)
        self.assertIn('4', svc_cmd)

    def test_find_cli_and_engine_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            exe = folder / ('acemusic.exe' if os.name == 'nt' else 'acemusic')
            exe.write_text('#!/bin/sh\necho ok\n', encoding='utf-8')
            if os.name != 'nt':
                exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
            self.assertEqual(song_flash_runtime.find_cli(folder), exe)
            with mock.patch('song_flash_runtime.system_models_dir', return_value=folder / 'no-sys-models'):
                # CLI alone without weights is NOT ready
                self.assertFalse(song_flash_runtime.models_ready(folder))
                self.assertFalse(song_flash_runtime.ready(folder))

                # Create required weight subdirectories
                models = folder / 'models'
                for sub in ('lm-mlx-4bit', 'dit', 'decoder'):
                    (models / sub).mkdir(parents=True, exist_ok=True)
                    (models / sub / 'model.safetensors').write_bytes(b'weights')

                self.assertTrue(song_flash_runtime.models_ready(folder))
                self.assertTrue(song_flash_runtime.ready(folder))
                with mock.patch.object(engine, 'ENGINE_ROOT', folder.parent):
                    with mock.patch.object(engine, 'song_flash_paths', return_value=(folder, Path('/usr/bin/python3'), engine.ROOT / 'runners' / 'song_flash.py')):
                        self.assertTrue(engine.ready('apple', 'ace-music-flash'))

    def test_app_validate_and_recommend_flash_mode(self):
        validated = app.validate({
            'policy': 'manual',
            'mode': 'song-flash',
            'model': 'ace-music-flash',
            'backend': 'apple',
            'durationMode': 'auto',
            'songFlash': {'durationMode': 'auto', 'bpm': 100},
        })
        self.assertEqual(validated['mode'], 'song-flash')
        self.assertEqual(validated['model'], 'ace-music-flash')
        self.assertIsNone(validated['seconds'])
        self.assertEqual(validated['songFlash']['bpm'], 100)

        rec = app.recommend({'appleSilicon': True, 'ramGB': 16, 'availableGB': 8, 'gpu': []}, mode='song-flash')
        self.assertEqual(rec['model'], 'ace-music-flash')
        self.assertEqual(rec['backend'], 'apple')

    def test_flash_ui_markup_and_script_registered(self):
        html = (Path(app.ROOT) / 'web' / 'index.html').read_text(encoding='utf-8')
        for token in (
            'id="song-engine-switcher"',
            'id="song-engine-acestep"',
            'id="song-engine-flash"',
            'id="flash-composer"',
            'id="flash-abc-score"',
            'id="flash-generate"',
            'id="open-flash-lyric-generator"',
            'id="open-flash-chatgpt-lyrics"',
            'id="flash-abc-preview"',
            'id="flash-abc-download"',
            'id="flash-abc-download-svg"',
            'id="flash-whole-song"',
            'id="flash-deharsh"',
            'src="/abcjs-basic-min.js"',
            'src="/song-flash.js"',
        ):
            self.assertIn(token, html)
        self.assertTrue((Path(app.ROOT) / 'web' / 'abcjs-basic-min.js').is_file())
        app_js = (Path(app.ROOT) / 'web' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("open-flash-lyric-generator", app_js)
        self.assertIn("lyricGenTarget==='song-flash'", app_js)
        self.assertIn("saved-abc-score", app_js)
        modes_js = (Path(app.ROOT) / 'web' / 'studio-modes.js').read_text(encoding='utf-8')
        self.assertIn("open-flash-chatgpt-lyrics", modes_js)

    def test_song_flash_command_handles_source_and_frozen_bundles(self):
        script = Path('/tmp/runners/song_flash.py')
        extra = ['--request', 'req.json']
        with mock.patch.object(engine.sys, 'frozen', False, create=True):
            cmd = engine.song_flash_command(script, extra)
            self.assertEqual(cmd, [str(engine.sys.executable), '-u', str(script), *extra])
        with mock.patch.object(engine.sys, 'frozen', True, create=True), \
                mock.patch('engine.bootstrap_python', return_value='C:/SoriSoop/runtime-python/python.exe'):
            cmd = engine.song_flash_command(script, extra)
            self.assertEqual(cmd, ['C:/SoriSoop/runtime-python/python.exe', '-u', str(script), *extra])
        with mock.patch.object(engine.sys, 'frozen', True, create=True), \
                mock.patch('engine.bootstrap_python', return_value=None), \
                mock.patch('engine.uv_path', return_value='/Applications/SoriSoop.app/Contents/Frameworks/tools/uv'):
            cmd = engine.song_flash_command(script, extra)
            self.assertEqual(
                cmd,
                ['/Applications/SoriSoop.app/Contents/Frameworks/tools/uv', 'run', '--no-project', '--python', '3.11', str(script), *extra],
            )

    def test_flash_auto_duration_and_stdlib_peak_limiter(self):
        import array
        import wave
        import audio_processing
        import song_duration

        self.assertTrue(song_duration.automatic({'mode': 'song-flash', 'durationMode': 'auto'}))
        self.assertFalse(song_duration.automatic({'mode': 'song-flash', 'durationMode': 'manual'}))

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'raw.wav'
            dst = Path(tmp) / 'limited.wav'
            samples = array.array('h', [32000, -32000] * 100)
            with wave.open(str(src), 'wb') as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(44100)
                writer.writeframes(samples.tobytes())
            audio_processing.limit_wav_peak_pcm16(src, dst, peak_db=-8, title='Flash Test')
            peak = audio_processing.wav_peak_db(dst)
            self.assertIsNotNone(peak)
            self.assertLessEqual(peak, -8.0 + 0.01)

            # 24-bit PCM WAV (actual format emitted by acemusic Flash)
            src24 = Path(tmp) / 'raw24.wav'
            dst24 = Path(tmp) / 'limited24.wav'
            raw24 = b''.join(int(v).to_bytes(3, 'little', signed=True) for v in ([8000000, -8000000] * 100))
            with wave.open(str(src24), 'wb') as writer:
                writer.setnchannels(2)
                writer.setsampwidth(3)
                writer.setframerate(48000)
                writer.writeframes(raw24)
            audio_processing.limit_wav_peak_pcm16(src24, dst24, peak_db=-8, title='Flash 24-bit')
            with wave.open(str(dst24), 'rb') as reader:
                self.assertEqual(reader.getsampwidth(), 2)
                self.assertEqual(reader.getframerate(), 48000)
                self.assertEqual(reader.getnchannels(), 2)
            peak24 = audio_processing.wav_peak_db(dst24)
            self.assertIsNotNone(peak24)
            self.assertLessEqual(peak24, -8.0 + 0.01)

            # Vocal de-harsh high-shelf filter attenuates 8kHz metallic band while preserving 440Hz body
            import math
            rate = 48000
            hi_wav = Path(tmp) / 'hi8k.wav'
            lo_wav = Path(tmp) / 'lo440.wav'
            for path, freq in ((hi_wav, 8000.0), (lo_wav, 440.0)):
                tone = array.array('h', [int(10000 * math.sin(2 * math.pi * freq * i / rate)) for i in range(4800)])
                with wave.open(str(path), 'wb') as writer:
                    writer.setnchannels(1)
                    writer.setsampwidth(2)
                    writer.setframerate(rate)
                    writer.writeframes(tone.tobytes())
            audio_processing.apply_vocal_deharsh_wav(hi_wav, peak_db=-8)
            audio_processing.apply_vocal_deharsh_wav(lo_wav, peak_db=-8)
            hi_peak = audio_processing.wav_peak_db(hi_wav)
            lo_peak = audio_processing.wav_peak_db(lo_wav)
            self.assertLess(hi_peak, lo_peak - 1.5)
            self.assertLessEqual(lo_peak, -8.0 + 0.01)

        opts = song_flash_runtime.normalize_options({'wholeSong': True, 'deHarsh': True})
        self.assertTrue(opts['wholeSong'])
        self.assertTrue(opts['deHarsh'])
        cmd = song_flash_runtime.build_cli_command('/usr/local/bin/acemusic', 'warm ballad', opts, '/tmp/out.wav', 42)
        self.assertIn('--whole-song', cmd)


if __name__ == '__main__':
    unittest.main()
