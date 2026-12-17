import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app
import app_paths
import model_manager


class ModelManagerTests(unittest.TestCase):
    def setUp(self):
        import storage
        self._orig_data = app_paths.DATA
        self._orig_engine = app_paths.ENGINE_ROOT
        self._orig_storage_engine = storage.ENGINE_ROOT
        self._orig_env = os.environ.get('LOCAL_MUSIC_ENGINES')
        self._orig_cache_env = {k: os.environ.get(k) for k in storage.cache_env()}

    def tearDown(self):
        import installer
        import storage
        app_paths.DATA = self._orig_data
        installer.DATA = self._orig_data
        app_paths.ENGINE_ROOT = self._orig_engine
        storage.ENGINE_ROOT = self._orig_storage_engine
        app_paths._sync_engine_root_modules(self._orig_engine)
        if self._orig_env is None:
            os.environ.pop('LOCAL_MUSIC_ENGINES', None)
        else:
            os.environ['LOCAL_MUSIC_ENGINES'] = self._orig_env
        for k, v in self._orig_cache_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_list_and_delete_models_in_custom_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / 'data'
            eng_dir = root / 'custom-engines'
            app_paths.DATA = data_dir

            result = model_manager.set_model_folder(str(eng_dir))
            self.assertEqual(Path(result['engineRoot']), eng_dir)
            self.assertTrue((data_dir / 'storage-config.json').is_file())
            ids = {m['id'] for m in result['models']}
            self.assertTrue({'bgm', 'bgm-medium', 'sfx', 'translation', 'song', 'song-quality', 'song-flash', 'tts-custom', 'tts-design'}.issubset(ids))

            # Create fake installed song-flash CLI + weights and translation folder, then delete them.
            flash_dir = eng_dir / 'ace-music-flash'
            flash_dir.mkdir(parents=True, exist_ok=True)
            cli = flash_dir / ('acemusic.exe' if os.name == 'nt' else 'acemusic')
            cli.write_text('#!/bin/sh\necho ok\n', encoding='utf-8')
            if os.name != 'nt':
                cli.chmod(cli.stat().st_mode | stat.S_IXUSR)
            for sub in ('lm-mlx-4bit', 'dit', 'decoder'):
                (flash_dir / 'models' / sub).mkdir(parents=True, exist_ok=True)
                (flash_dir / 'models' / sub / 'model.safetensors').write_bytes(b'123456')

            trans_dir = eng_dir / 'translation'
            trans_dir.mkdir(parents=True, exist_ok=True)
            (trans_dir / 'dummy.bin').write_bytes(b'123456')

            with mock.patch('song_flash_runtime.shutil.which', return_value=None), \
                    mock.patch('song_flash_runtime.Path.home', return_value=root / 'empty-home'), \
                    mock.patch('song_flash_runtime.stop_service', return_value=True):
                listed = model_manager.list_models()
                flash_item = next(m for m in listed['models'] if m['id'] == 'song-flash')
                self.assertTrue(flash_item['installed'])
                self.assertGreater(flash_item['sizeBytes'], 0)

                after_del = model_manager.delete_model('song-flash')
                self.assertFalse(flash_dir.exists())
                flash_after = next(m for m in after_del['models'] if m['id'] == 'song-flash')
                self.assertFalse(flash_after['installed'])

            model_manager.delete_model('translation')
            self.assertFalse(trans_dir.exists())

            # Reject relative path and unknown model id.
            with self.assertRaises(ValueError):
                model_manager.set_model_folder('relative/path')
            with self.assertRaises(ValueError):
                model_manager.delete_model('unknown-model')

            # Delete the entire custom install folder safely.
            (eng_dir / 'leftover.txt').write_text('bye', encoding='utf-8')
            after_folder_del = model_manager.delete_model_folder()
            self.assertFalse(eng_dir.exists())
            self.assertEqual(Path(after_folder_del['engineRoot']), eng_dir)

            # Reset to default folder removes storage-config.json.
            reset_res = model_manager.set_model_folder(reset=True)
            self.assertFalse((data_dir / 'storage-config.json').exists())
            self.assertEqual(Path(reset_res['engineRoot']), app_paths.DEFAULT_ENGINE_ROOT)

    def test_partial_install_detection_and_cancel_cleanup(self):
        import installer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / 'data'
            eng_dir = root / 'engines'
            app_paths.DATA = data_dir
            installer.DATA = data_dir
            model_manager.set_model_folder(str(eng_dir))

            # 1. Partial leftover files (not installed, sizeBytes > 0) are detected as partial=True
            flash_dir = eng_dir / 'ace-music-flash'
            (flash_dir / 'models' / 'dit').mkdir(parents=True, exist_ok=True)
            (flash_dir / 'models' / 'dit' / 'partial.bin').write_bytes(b'partial-data')
            with mock.patch('song_flash_runtime.Path.home', return_value=root / 'empty-home'), \
                    mock.patch('song_flash_runtime.stop_service', return_value=True):
                listed = model_manager.list_models()
                flash_item = next(m for m in listed['models'] if m['id'] == 'song-flash')
                self.assertFalse(flash_item['installed'])
                self.assertTrue(flash_item['partial'])
                self.assertGreater(flash_item['sizeBytes'], 0)

                # 2. Simulated interrupted install marker is cleaned automatically by cleanup_interrupted()
                installer._mark_in_progress('song-flash')
                cleaned = installer.cleanup_interrupted()
                self.assertEqual(cleaned, 'song-flash')
                self.assertFalse(flash_dir.exists())
                self.assertFalse(installer._in_progress_path().exists())

                # 3. Active install cancelled by user cleans up partial files immediately
                (flash_dir / 'models' / 'dit').mkdir(parents=True, exist_ok=True)
                (flash_dir / 'models' / 'dit' / 'downloading.bin').write_bytes(b'in-progress')
                installer._mark_in_progress('song-flash')
                with installer.LOCK:
                    installer.STATE.update(active=True, component='song-flash', state='installing', error=None)
                try:
                    installer.cancel()
                    self.assertFalse(flash_dir.exists())
                    self.assertFalse(installer._in_progress_path().exists())
                finally:
                    with installer.LOCK:
                        installer.STATE.update(active=False, component=None, state='idle', error=None)

    def test_settings_dialog_markup_and_script(self):
        html = (Path(app.ROOT) / 'web' / 'index.html').read_text(encoding='utf-8')
        for token in (
            'id="open-app-settings"',
            'id="app-settings-dialog"',
            'id="settings-model-folder-input"',
            'id="settings-browse-folder"',
            'id="settings-delete-folder"',
            'id="settings-cancel-setup"',
            'id="setup-cancel"',
            'id="settings-model-list"',
            'id="settings-check-updates"',
            'src="/studio-settings.js"',
        ):
            self.assertIn(token, html)
        js = (Path(app.ROOT) / 'web' / 'studio-settings.js').read_text(encoding='utf-8')
        self.assertIn('data-model-action="reinstall"', js)

    def test_set_model_folder_updates_cache_env_and_rejects_missing_volume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app_paths.DATA = root / 'data'
            eng_dir = root / 'ext' / 'engines'
            model_manager.set_model_folder(str(eng_dir))
            self.assertEqual(Path(os.environ['HF_HOME']).resolve(), (eng_dir / '.cache' / 'huggingface').resolve())
            self.assertEqual(Path(os.environ['UV_CACHE_DIR']).resolve(), (eng_dir / '.cache' / 'uv').resolve())

            if sys.platform == 'win32':
                missing_vol = 'Q:\\MissingExternalSSD-99999\\SoriSoopModels'
                self.assertTrue(app_paths.is_drive_unavailable(missing_vol))
                with self.assertRaises(ValueError):
                    model_manager.set_model_folder(missing_vol)
                app_paths.ENGINE_ROOT = Path(missing_vol)
                listed = model_manager.list_models()
                self.assertTrue(listed['driveUnavailable'])
                self.assertIsNone(listed['freeBytes'])
            else:
                with mock.patch('app_paths.sys.platform', 'darwin'):
                    missing_vol = '/Volumes/MissingExternalSSD-99999/SoriSoopModels'
                    self.assertTrue(app_paths.is_drive_unavailable(missing_vol))
                    with self.assertRaises(ValueError):
                        model_manager.set_model_folder(missing_vol)

                    app_paths.ENGINE_ROOT = Path(missing_vol)
                    listed = model_manager.list_models()
                    self.assertTrue(listed['driveUnavailable'])
                    self.assertIsNone(listed['freeBytes'])

    def test_delete_tts_cleans_venv_only_when_both_models_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app_paths.DATA = root / 'data'
            eng_dir = root / 'engines'
            model_manager.set_model_folder(str(eng_dir))

            tts_root = eng_dir / 'qwen-tts'
            (tts_root / '.venv').mkdir(parents=True, exist_ok=True)
            (tts_root / '.runtime-ready').write_text('ok\n', encoding='utf-8')
            for sub in ('model', 'model-voice-design'):
                (tts_root / sub).mkdir(parents=True, exist_ok=True)
                (tts_root / sub / 'config.json').write_text('{}', encoding='utf-8')
                (tts_root / sub / '.model-ready').write_text('ok\n', encoding='utf-8')

            model_manager.delete_model('tts-custom')
            self.assertFalse((tts_root / 'model').exists())
            self.assertTrue((tts_root / '.venv').exists())

            model_manager.delete_model('tts-design')
            self.assertFalse((tts_root / 'model-voice-design').exists())
            self.assertFalse(tts_root.exists())


if __name__ == '__main__':
    unittest.main()
