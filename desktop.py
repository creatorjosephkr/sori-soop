"""Native desktop launcher; runtime files share the application drive."""
import argparse
import contextlib
import json
import os
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from pathlib import Path


def configure(testing=False):
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.kernel32.SetErrorMode(0x0001|0x0002|0x8000)
    root=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
    os.environ.setdefault('LOCAL_MUSIC_RESOURCES',str(root))
    if testing:
        os.environ['LOCAL_MUSIC_AUTO_SETUP']='0'
        os.environ['LOCAL_MUSIC_DATA']=tempfile.mkdtemp(prefix='sorisup-check-')
        os.environ['LOCAL_MUSIC_ENGINES']=str(Path(os.environ['LOCAL_MUSIC_DATA'])/'engines')
        os.environ['LOCAL_MUSIC_STORAGE']=os.environ['LOCAL_MUSIC_DATA']
    if getattr(sys,'frozen',False) or testing:
        from storage import configure_caches
        configure_caches()
    import certifi
    os.environ.setdefault('SSL_CERT_FILE',certifi.where())
    os.environ.setdefault('REQUESTS_CA_BUNDLE',certifi.where())
    os.environ.setdefault('PYTHONUTF8','1')
    os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY','1')
    os.environ.setdefault('DO_NOT_TRACK','1')
    from app_paths import DATA
    DATA.mkdir(parents=True,exist_ok=True)
    if not testing:
        from storage import clean_session_caches
        clean_session_caches(DATA)
    if getattr(sys,'frozen',False) and not testing:
        sys.stdout=(DATA/'desktop.log').open('a',encoding='utf-8',buffering=1)
        sys.stderr=sys.stdout
    if sys.stdout is None:sys.stdout=(DATA/'desktop.log').open('a',encoding='utf-8',buffering=1)
    if sys.stderr is None:sys.stderr=sys.stdout
    return root,DATA

@contextlib.contextmanager
def instance_lock(data):
    file=(data/'desktop.lock').open('a+b')
    try:
        if os.name=='nt':
            import msvcrt
            if file.seek(0,2)==0:file.write(b'0');file.flush()
            file.seek(0)
            msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(file.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        file.close();raise RuntimeError('소리숲이 이미 실행 중입니다. 열려 있는 소리숲 창을 확인해 주세요.')
    try:yield
    finally:file.close()

def notify_error(message):
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,str(message),'소리숲',0x10)
    elif sys.platform=='darwin':
        import subprocess
        # AppleScript string literals must be escaped, never interpolated as shell code.
        escaped=str(message).replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')
        subprocess.run(['osascript','-e','display alert "소리숲" message "'+escaped+'" as critical'],check=False)

def window_geometry(screens):
    width,height=1720,980
    if screens:
        screen=screens[0];frame=screen.frame
        available_width=int(getattr(frame,'Width',screen.width))
        available_height=int(getattr(frame,'Height',screen.height))
        width=min(width,max(640,available_width-32))
        height=min(height,max(480,available_height-48))
    return width,height,(min(1180,width),min(720,height))


def apply_native_window_theme(theme):
    is_dark_theme = theme in ('dark', 'dark-gray')
    is_light_gray = theme == 'light-gray'
    if sys.platform == 'darwin':
        try:
            from webview.platforms import cocoa
            from AppKit import NSAppearance, NSColor
            from PyObjCTools import AppHelper
            def _update():
                try:
                    if is_dark_theme:
                        r, g, b = 0x1F / 255.0, 0x21 / 255.0, 0x26 / 255.0
                        app_name = 'NSAppearanceNameDarkAqua'
                    elif is_light_gray:
                        r, g, b = 0xF4 / 255.0, 0xF5 / 255.0, 0xF7 / 255.0
                        app_name = 'NSAppearanceNameAqua'
                    else:
                        r, g, b = 1.0, 1.0, 1.0
                        app_name = 'NSAppearanceNameAqua'
                    ns_color = NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, 1.0)
                    appearance = NSAppearance.appearanceNamed_(app_name)
                    for inst in list(cocoa.BrowserView.instances.values()):
                        win = getattr(inst, 'window', None)
                        if win is not None:
                            win.setTitlebarAppearsTransparent_(True)
                            win.setBackgroundColor_(ns_color)
                            if appearance is not None:
                                win.setAppearance_(appearance)
                except Exception:
                    pass
            AppHelper.callAfter(_update)
        except Exception:
            pass
    elif sys.platform == 'win32':
        try:
            import ctypes
            from ctypes import byref, c_int, sizeof
            is_dark = c_int(1 if is_dark_theme else 0)
            colorref = c_int(0x0026211F if is_dark_theme else (0x00F7F5F4 if is_light_gray else 0x00FFFFFF))
            hwnd = ctypes.windll.user32.FindWindowW(None, '소리숲')
            if hwnd:
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, byref(is_dark), sizeof(is_dark))
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, byref(colorref), sizeof(colorref))
        except Exception:
            pass


def toggle_native_window_maximize(window=None):
    """Toggle native window maximize/zoom state when the user double-clicks the top header."""
    if sys.platform == 'darwin':
        try:
            from webview.platforms import cocoa
            from PyObjCTools import AppHelper
            def _zoom():
                try:
                    for inst in list(cocoa.BrowserView.instances.values()):
                        win = getattr(inst, 'window', None)
                        if win is not None:
                            win.zoom_(None)
                            return
                except Exception:
                    pass
            AppHelper.callAfter(_zoom)
            return
        except Exception:
            pass
    elif sys.platform == 'win32':
        try:
            import ctypes
            hwnd = ctypes.windll.user32.FindWindowW(None, '소리숲')
            if hwnd:
                is_zoomed = bool(ctypes.windll.user32.IsZoomed(hwnd))
                ctypes.windll.user32.ShowWindow(hwnd, 9 if is_zoomed else 3)
                return
        except Exception:
            pass
    if window is not None:
        try:
            window.maximize()
        except Exception:
            pass


def configure_webview_platform():
    try:
        from webview.platforms import cocoa
        from Foundation import YES
        # Terminate application when the last window is closed on macOS
        cocoa.BrowserView.AppDelegate.applicationShouldTerminateAfterLastWindowClosed_ = lambda self, app: YES

        orig_windowWillClose_ = cocoa.BrowserView.WindowDelegate.windowWillClose_
        def patched_windowWillClose_(self, notification):
            orig_windowWillClose_(self, notification)
            if cocoa.BrowserView.instances == {}:
                try:
                    cocoa.BrowserView.app.terminate_(self)
                except Exception:
                    pass
        cocoa.BrowserView.WindowDelegate.windowWillClose_ = patched_windowWillClose_

        def patched_willOpenMenu(self, menu, event):
            if cocoa._state.get('debug'):
                return
            # Allow native text editing & clipboard items (Cut, Copy, Paste, Select All, Undo, etc.)
            # Remove developer inspection and browser navigation items
            blocked_actions = {'_inspectElement:', 'inspectElement:', 'reload:', 'goBack:', 'goForward:'}
            for item in list(menu.itemArray()):
                action = str(item.action() or '')
                if any(blocked in action for blocked in blocked_actions):
                    menu.removeItem_(item)
        cocoa.BrowserView.WebKitHost.willOpenMenu_withEvent_ = patched_willOpenMenu
    except Exception:
        pass

    try:
        from webview.platforms import edgechromium
        orig_on_webview_ready = edgechromium.EdgeChrome.on_webview_ready
        def patched_on_webview_ready(self, sender, args):
            res = orig_on_webview_ready(self, sender, args)
            try:
                sender.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True
            except Exception:
                pass
            return res
        edgechromium.EdgeChrome.on_webview_ready = patched_on_webview_ready
    except Exception:
        pass


def run(args,root,data):
    import app,engine,installer
    installer.cleanup_interrupted()
    from local_server import backend_session
    preferred=int(os.environ.get('PORT','8765'))
    # Test the real collision path too, rather than always hiding it with port 0.
    reserved=None
    if args.self_test or args.smoke_ui or args.bootstrap_test or args.generation_test:
        import socket
        reserved=socket.socket();reserved.bind(('127.0.0.1',0));reserved.listen(1)
        preferred=reserved.getsockname()[1]
    session_context=backend_session(app.Handler,data,preferred)
    session=session_context.__enter__()
    url=session.url
    result={'ok':False}
    try:
        if args.self_test:
            from app_paths import ROOT,uv_path,ENGINE_ROOT,background_options
            import subprocess
            for endpoint in ['/','/style.css','/app.js','/generation-options.js','/expert-settings.js','/setup.js','/icons/sorisup.svg','/fonts/NotoSansKR-Variable.ttf','/spon/spon.svg']:
                with urllib.request.urlopen(url+endpoint) as response:assert response.status==200
            assert (ROOT/'setup_song_quality.py').is_file()
            status=json.load(urllib.request.urlopen(url+'/api/setup'))
            assert not any(status['ready'].values())
            assert ENGINE_ROOT==data/'engines'
            subprocess.run([uv_path(),'--version'],check=True,**background_options())
            assert int(url.rsplit(':',1)[1])!=preferred
            # Exercise the bundled native MP3 encoder through the real download route.
            import wave
            ident='0'*32
            engine.save({'id':ident,'status':'completed','createdAt':time.time()})
            audio=data/'audio';audio.mkdir(exist_ok=True)
            with wave.open(str(audio/(ident+'.wav')),'wb') as sample:
                sample.setnchannels(2);sample.setsampwidth(2);sample.setframerate(48000)
                sample.writeframes(bytes(4800*4))
            with urllib.request.urlopen(url+'/audio/'+ident+'.mp3') as response:
                assert response.headers['Content-Type']=='audio/mpeg'
                encoded=response.read()
                assert len(encoded)>100 and (encoded.startswith(b'ID3') or (encoded[0]==255 and encoded[1]&224==224))
            engine.delete_result(ident)
            result={'ok':True,'mode':'packaged-server','resources':True,'mp3Export':True,'firstRunReady':True,'uv':True,'portCollisionHandled':int(url.rsplit(':',1)[1])!=preferred}
        elif args.generation_test:
            from generation_console_check import check
            result=check(data)
        elif args.bootstrap_test:
            installer.SCRIPTS['bootstrap-check']='setup_bootstrap_check.py'
            installer.run('bootstrap-check')
            result={'ok':True,'mode':'first-run-bootstrap','bundledPython':True,'copyBasedVenv':True,'offlinePackageInstall':True,'noManagedLinks':True,'noConsoleWindow':True}
        else:
            configure_webview_platform()
            import webview
            webview.settings['ALLOW_DOWNLOADS']=True
            webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER']=True
            width,height,minimum=window_geometry(webview.screens)
            window=webview.create_window('소리숲',url,width=width,height=height,min_size=minimum,hidden=args.smoke_ui,maximized=False,background_color='#f4f5f7',text_select=True)
            app.EXIT_HOOK=lambda:window.destroy()
            app.THEME_HOOK=apply_native_window_theme
            app.MAXIMIZE_HOOK=lambda:toggle_native_window_maximize(window)
            def sync_initial_theme():
                try:
                    t = window.evaluate_js("document.documentElement.dataset.theme || 'light'")
                    apply_native_window_theme(t)
                except Exception:
                    pass
            window.events.loaded += sync_initial_theme

            def on_closed():
                from storage import clean_session_caches
                clean_session_caches(data)
                if not args.smoke_ui:
                    def watchdog():
                        time.sleep(1.0)
                        os._exit(0)
                    threading.Thread(target=watchdog, daemon=True).start()

            window.events.closed += on_closed
            if args.smoke_ui:
                def check():
                    try:
                        for _ in range(120):
                            if window.evaluate_js("!!document.getElementById('prompt') && typeof state !== 'undefined' && !!state && !!document.getElementById('setup-retry') && !!document.getElementById('setup-steps') && !!window.GenerationOptions && typeof window.GenerationOptions.render === 'function' && document.querySelectorAll('#negative-options input[type=checkbox]').length > 0"):
                                result.update(ok=True,mode='native-webview',version=window.evaluate_js("document.querySelector('.app-version').textContent"),portCollisionHandled=int(url.rsplit(':',1)[1])!=preferred);break
                            time.sleep(.5)
                    except Exception as error:result.update(error=str(error))
                    finally:window.destroy()
                window.events.loaded+=lambda:threading.Thread(target=check,daemon=True).start()
            webview.start(private_mode=False,storage_path=str(data/'webview'),debug=False)
            if not args.smoke_ui:result.update(ok=True,mode='native-webview')
        return result
    finally:
        app.EXIT_HOOK=None
        app.THEME_HOOK=None
        app.MAXIMIZE_HOOK=None
        if session.owned:
            installer.shutdown();engine.cancel()
            deadline=time.monotonic()+5
            while engine.ACTIVE and time.monotonic()<deadline:time.sleep(.05)
        session_context.__exit__(None,None,None)
        if reserved:reserved.close()
        from storage import clean_session_caches
        clean_session_caches(data)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--generation-test',action='store_true');parser.add_argument('--bootstrap-test',action='store_true');parser.add_argument('--self-test',action='store_true');parser.add_argument('--smoke-ui',action='store_true');parser.add_argument('--report')
    args=parser.parse_args();testing=args.self_test or args.smoke_ui or args.bootstrap_test or args.generation_test
    root,data=configure(testing)
    try:
        with contextlib.nullcontext() if testing else instance_lock(data):result=run(args,root,data)
        if testing and not result['ok']:raise RuntimeError('앱 화면을 확인하지 못했습니다.')
        if args.report:Path(args.report).write_text(json.dumps(result,ensure_ascii=False,indent=2), encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except Exception as error:
        traceback.print_exc()
        if args.report:Path(args.report).write_text(json.dumps({'ok':False,'error':str(error)},ensure_ascii=False), encoding='utf-8')
        if not testing:notify_error(str(error)+'\n\n진단 로그: '+str(data/'desktop.log'))
        return 1
    finally:
        from storage import clean_session_caches
        clean_session_caches(data)
        if testing:
            import shutil
            shutil.rmtree(data,ignore_errors=True)

if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    code = main()
    testing = any(arg in sys.argv for arg in ('--self-test', '--smoke-ui', '--bootstrap-test', '--generation-test'))
    if not testing:
        os._exit(code)
    raise SystemExit(code)
