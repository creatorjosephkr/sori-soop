/* UI mode (beginner / expert) and color theme (light / dark / system) controller. */
(()=>{
    const $=id=>document.getElementById(id);
    const THEME_KEY='sorisoop-theme';
    const MODE_KEY='sorisoop-ui-mode';
    const TIP_KEY='sorisoop-tip-dismissed';
    const THEMES=['light','dark','system'];
    const MODES=['beginner','expert'];
    const darkMedia=window.matchMedia?window.matchMedia('(prefers-color-scheme: dark)'):null;

    function normalizeThemePreference(raw){
        if(THEMES.includes(raw))return raw;
        if(raw==='dark-gray')return 'dark';
        if(raw==='white'||raw==='light-gray')return 'light';
        return 'system';
    }
    function resolveTheme(pref){
        if(pref==='dark')return 'dark';
        if(pref==='light')return 'light';
        return darkMedia&&darkMedia.matches?'dark':'light';
    }
    function currentTheme(){
        return normalizeThemePreference(localStorage.getItem(THEME_KEY));
    }
    function currentMode(){
        const saved=localStorage.getItem(MODE_KEY);
        return MODES.includes(saved)?saved:'beginner';
    }

    function applyTheme(theme){
        const pref=normalizeThemePreference(theme);
        const resolved=resolveTheme(pref);
        document.documentElement.dataset.themeMode=pref;
        document.documentElement.dataset.theme=resolved;
        try{localStorage.setItem(THEME_KEY,pref);}catch(e){}
        for(const btn of document.querySelectorAll('[data-theme-btn]')){
            const active=btn.dataset.themeBtn===pref;
            btn.classList.toggle('is-active',active);
            btn.setAttribute('aria-pressed',String(active));
        }
        fetch('/api/window-theme',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({theme:resolved})}).catch(()=>{});
        window.dispatchEvent(new CustomEvent('sorisoop:themechange',{detail:{theme:resolved,mode:pref}}));
    }

    function applyUiMode(uiMode){
        if(!MODES.includes(uiMode))uiMode='beginner';
        document.documentElement.dataset.uiMode=uiMode;
        try{localStorage.setItem(MODE_KEY,uiMode);}catch(e){}
        for(const btn of document.querySelectorAll('[data-ui-mode-btn]')){
            const active=btn.dataset.uiModeBtn===uiMode;
            btn.classList.toggle('is-active',active);
            btn.setAttribute('aria-pressed',String(active));
        }
        syncBeginnerView();
        window.dispatchEvent(new CustomEvent('sorisoop:uimodechange',{detail:{uiMode}}));
    }

    function setDurationSeconds(nextSeconds){
        const secSlider=$('seconds');
        const secNum=$('seconds-number');
        const begNum=$('beginner-seconds-number');
        if(!secSlider||!secNum)return;
        const minSec=Number(secSlider.min||1);
        const maxSec=Number(secSlider.max||380);
        const clamped=Math.max(minSec,Math.min(maxSec,Math.round(Number(nextSeconds)||minSec)));
        secSlider.value=String(clamped);
        secNum.value=String(clamped);
        if(begNum)begNum.value=String(clamped);
        secSlider.dispatchEvent(new Event('input',{bubbles:true}));
        syncBeginnerView();
    }

    function stepDuration(delta){
        const secSlider=$('seconds');
        if(!secSlider)return;
        setDurationSeconds(Number(secSlider.value||0)+delta);
    }

    function syncBeginnerView(){
        const wrap=$('beginner-duration-wrap');
        if(!wrap)return;
        const activeTab=document.querySelector('.composer > .tabs button.selected')?.id||document.querySelector('.composer .tabs button.selected')?.id||'bgm';
        const isVocalSong=activeTab==='song'&&$('song-type-vocal')?.getAttribute('aria-pressed')==='true';
        const isSfx=activeTab==='sfx';
        const refCard=$('expert-reference-card');
        if(refCard)refCard.hidden=activeTab!=='song';
        const aceCard=$('expert-acestep-card');
        if(aceCard)aceCard.hidden=activeTab!=='song';
        const buttonsEl=$('beginner-duration-buttons');
        const customRow=$('beginner-duration-custom-row');
        const noteEl=$('beginner-duration-note');
        const hintEl=$('beginner-duration-range-hint');
        const secSlider=$('seconds');
        const begNum=$('beginner-seconds-number');
        const minSec=Number(secSlider?.min||(isSfx?1:10));
        const maxSec=Number(secSlider?.max||(isSfx?60:120));
        const curSec=Number(secSlider?.value||(isSfx?3:30));

        if(isVocalSong){
            wrap.hidden=true;
            if(buttonsEl)buttonsEl.hidden=true;
            if(customRow)customRow.hidden=true;
            if(noteEl)noteEl.hidden=true;
        }else{
            wrap.hidden=false;
            if(noteEl)noteEl.hidden=true;
            if(customRow)customRow.hidden=false;
            if(begNum){
                begNum.min=String(minSec);
                begNum.max=String(maxSec);
                if(document.activeElement!==begNum)begNum.value=String(curSec);
            }
            if(hintEl)hintEl.textContent=`${minSec}~${maxSec}초`;

            const downBtn=$('beginner-sec-down'),upBtn=$('beginner-sec-up');
            if(downBtn)downBtn.disabled=curSec<=minSec;
            if(upBtn)upBtn.disabled=curSec>=maxSec;

            if(buttonsEl){
                if(isSfx){
                    buttonsEl.hidden=true;
                    buttonsEl.replaceChildren();
                }else{
                    buttonsEl.hidden=false;
                    const presets=[{label:'짧게 15초',seconds:15},{label:'보통 30초',seconds:30},{label:'길게 60초',seconds:60}];
                    buttonsEl.replaceChildren();
                    for(const p of presets){
                        if(p.seconds<minSec||p.seconds>maxSec)continue;
                        const btn=document.createElement('button');
                        btn.type='button';
                        btn.className='beginner-duration-btn';
                        btn.setAttribute('aria-pressed',String(curSec===p.seconds));
                        btn.textContent=p.label;
                        btn.onclick=()=>setDurationSeconds(p.seconds);
                        buttonsEl.append(btn);
                    }
                }
            }
        }

        const expDown=$('expert-sec-down'),expUp=$('expert-sec-up');
        if(expDown)expDown.disabled=curSec<=minSec;
        if(expUp)expUp.disabled=curSec>=maxSec;

        const summaryText=$('beginner-summary-text');
        if(summaryText){
            const policy=$('policy')?.value||'auto';
            const quality=$('song-quality')?.value||'light';
            const hasRef=Boolean($('reference-audio-select')?.value||$('reference-audio-select-2')?.value);
            const customBpm=Boolean($('music-bpm')?.value);
            const isCustomized=policy!=='auto'||(activeTab==='song'&&quality==='quality')||hasRef||customBpm;
            summaryText.textContent=isCustomized
                ?'고급 · Advanced 모드에서 설정한 세부 값이 유지되고 있습니다.'
                :'내 컴퓨터 사양에 맞춘 자동 추천 설정이 적용 중입니다.';
        }
    }

    function isOutsideDialog(dialog,e){
        if(e.target!==dialog||(e.clientX===0&&e.clientY===0))return false;
        const box=dialog.getBoundingClientRect();
        return e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom;
    }

    function bindBackdropClose(dialog){
        let downOnBackdrop=false;
        dialog.addEventListener('mousedown',e=>{downOnBackdrop=isOutsideDialog(dialog,e);});
        dialog.addEventListener('click',e=>{
            if(downOnBackdrop&&isOutsideDialog(dialog,e))dialog.close();
            downOnBackdrop=false;
        });
    }

    function initDraggableDialogs(){
        for(const dialog of document.querySelectorAll('dialog')){
            const handle=dialog.querySelector('.sponsor-heading, .privacy-topline')||dialog.querySelector('h2');
            if(!handle||handle.dataset.dragBound==='1')continue;
            handle.dataset.dragBound='1';
            handle.classList.add('dialog-drag-handle');
            let drag=null;
            let offsetX=0,offsetY=0;

            handle.addEventListener('mousedown',e=>{
                if(e.button!==0)return;
                if(e.target.closest('button, a, input, select, textarea, [role="button"]'))return;
                const rect=dialog.getBoundingClientRect();
                drag={startX:e.clientX,startY:e.clientY,baseX:offsetX,baseY:offsetY,rect};
                handle.classList.add('is-dragging');
                e.preventDefault();
            });

            window.addEventListener('mousemove',e=>{
                if(!drag)return;
                const dx=e.clientX-drag.startX;
                const dy=e.clientY-drag.startY;
                const minDx=-(drag.rect.right-80);
                const maxDx=(window.innerWidth-80)-drag.rect.left;
                const minDy=-drag.rect.top;
                const maxDy=(window.innerHeight-60)-drag.rect.top;
                const clampedDx=Math.max(minDx,Math.min(maxDx,dx));
                const clampedDy=Math.max(minDy,Math.min(maxDy,dy));
                offsetX=drag.baseX+clampedDx;
                offsetY=drag.baseY+clampedDy;
                dialog.style.transform=`translate(${Math.round(offsetX)}px, ${Math.round(offsetY)}px)`;
            });

            window.addEventListener('mouseup',()=>{
                if(!drag)return;
                drag=null;
                handle.classList.remove('is-dragging');
            });

            dialog.addEventListener('close',()=>{
                drag=null;
                offsetX=0;offsetY=0;
                dialog.style.transform='';
                handle.classList.remove('is-dragging');
            });
        }
    }

    function initDialogs(){
        const sysDialog=$('system-dialog');
        const openSys=$('open-system');
        const closeSys=$('close-system');
        const confirmSys=$('confirm-system');
        if(sysDialog&&openSys){
            openSys.onclick=()=>sysDialog.showModal();
            if(closeSys)closeSys.onclick=()=>sysDialog.close();
            if(confirmSys)confirmSys.onclick=()=>sysDialog.close();
            bindBackdropClose(sysDialog);
        }

        const gptDialog=$('chatgpt-lyrics-dialog');
        const openGpt=$('open-chatgpt-lyrics');
        const openFlashGpt=$('open-flash-chatgpt-lyrics');
        const closeGpt=$('close-chatgpt-lyrics');
        const confirmGpt=$('confirm-chatgpt-lyrics');
        if(gptDialog&&(openGpt||openFlashGpt)){
            let gptOpener=openGpt||openFlashGpt;
            const openGptDialog=(opener,targetEngine)=>{
                gptOpener=opener;
                gptDialog.dataset.targetEngine=targetEngine||'ace-step';
                const helpEl=gptDialog.querySelector('.duration-help');
                if(helpEl){
                    helpEl.textContent=targetEngine==='ace-music-flash'
                        ?'ACE-Music V1 Flash 형식에 맞춘 작사 요청문을 복사한 뒤 ChatGPT에 붙여넣어 가사를 만들어 보세요.'
                        :'ACE-Step 형식에 맞춘 작사 요청문을 복사한 뒤 ChatGPT에 붙여넣어 가사를 만들어 보세요.';
                }
                const statusEl=$('lyric-tools-status');
                if(statusEl)statusEl.textContent='';
                const fallbackEl=$('lyric-request-fallback');
                if(fallbackEl)fallbackEl.hidden=true;
                gptDialog.showModal();
            };
            if(openGpt)openGpt.onclick=()=>openGptDialog(openGpt,'ace-step');
            if(openFlashGpt)openFlashGpt.onclick=()=>openGptDialog(openFlashGpt,'ace-music-flash');
            if(closeGpt)closeGpt.onclick=()=>gptDialog.close();
            if(confirmGpt)confirmGpt.onclick=()=>gptDialog.close();
            gptDialog.addEventListener('close',()=>gptOpener?.focus({preventScroll:true}));
            bindBackdropClose(gptDialog);
        }

        const tipBanner=$('beginner-tip-banner');
        const dismissTip=$('dismiss-beginner-tip');
        if(tipBanner){
            try{if(localStorage.getItem(TIP_KEY)==='1')tipBanner.hidden=true;}catch(e){}
            if(dismissTip)dismissTip.onclick=()=>{
                tipBanner.hidden=true;
                try{localStorage.setItem(TIP_KEY,'1');}catch(e){}
            };
        }
    }

    function init(){
        applyTheme(currentTheme());
        applyUiMode(currentMode());

        for(const btn of document.querySelectorAll('[data-theme-btn]')){
            btn.onclick=()=>applyTheme(btn.dataset.themeBtn);
        }
        if(darkMedia){
            const onSystemThemeChange=()=>{if(currentTheme()==='system')applyTheme('system');};
            if(darkMedia.addEventListener)darkMedia.addEventListener('change',onSystemThemeChange);
            else if(darkMedia.addListener)darkMedia.addListener(onSystemThemeChange);
        }
        const topbar=document.querySelector('header.topbar');
        if(topbar){
            topbar.addEventListener('dblclick',event=>{
                if(event.target.closest('button,a,input,select,textarea,label,[role="button"]'))return;
                fetch('/api/window-maximize',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).catch(()=>{});
            });
        }
        $('quit-app-btn')?.addEventListener('click',()=>{
            if(!window.confirm('소리숲 앱을 종료할까요?'))return;
            fetch('/api/app-exit',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).catch(()=>{});
        });
        for(const btn of document.querySelectorAll('[data-ui-mode-btn]')){
            btn.onclick=()=>applyUiMode(btn.dataset.uiModeBtn);
        }
        const toExpert=$('beginner-to-expert');
        if(toExpert)toExpert.onclick=()=>applyUiMode('expert');

        const begNum=$('beginner-seconds-number');
        if(begNum){
            begNum.addEventListener('input',()=>{
                if(begNum.value==='')return;
                const val=Number(begNum.value);
                if(!Number.isFinite(val))return;
                const minSec=Number($('seconds')?.min||1);
                const maxSec=Number($('seconds')?.max||380);
                if(val>=minSec&&val<=maxSec)setDurationSeconds(val);
            });
            begNum.addEventListener('blur',()=>{
                const minSec=Number($('seconds')?.min||1);
                const maxSec=Number($('seconds')?.max||380);
                const val=Number(begNum.value);
                if(!Number.isFinite(val)||begNum.value==='')begNum.value=$('seconds')?.value||String(minSec);
                else if(val<minSec||val>maxSec)setDurationSeconds(val);
            });
        }

        $('beginner-sec-down')?.addEventListener('click',()=>stepDuration(-1));
        $('beginner-sec-up')?.addEventListener('click',()=>stepDuration(1));
        $('expert-sec-down')?.addEventListener('click',()=>stepDuration(-1));
        $('expert-sec-up')?.addEventListener('click',()=>stepDuration(1));

        // Keep beginner summary & quick duration in sync whenever underlying controls change.
        const watchIds=['seconds','seconds-number','policy','song-quality','music-bpm','reference-audio-select','reference-audio-select-2'];
        for(const id of watchIds){
            const el=$(id);
            if(el){
                el.addEventListener('input',syncBeginnerView);
                el.addEventListener('change',syncBeginnerView);
            }
        }
        for(const id of ['bgm','song','sfx','song-type-vocal','song-type-instrumental']){
            const el=$(id);
            if(el)el.addEventListener('click',()=>setTimeout(syncBeginnerView,0));
        }

        initDialogs();
        initDraggableDialogs();
        const eb=$('expert-body');
        if(eb){eb.hidden=false;$('expert-toggle')?.setAttribute('aria-expanded','true');}
        syncBeginnerView();
    }

    window.StudioModes={
        applyTheme,
        applyUiMode,
        syncBeginnerView,
        bindBackdropClose,
        getTheme:currentTheme,
        getMode:currentMode
    };

    if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);
    else init();
})();
