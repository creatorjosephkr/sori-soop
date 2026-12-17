/* Independent UI controller for ACE-Music V1 Flash mode inside the Song tab. */
(()=>{
    const $=id=>document.getElementById(id);
    const STORAGE_KEY='sorisoop-song-engine-mode';
    let subMode=(()=>{try{return localStorage.getItem(STORAGE_KEY)==='flash'?'flash':'acestep';}catch(e){return 'acestep';}})();
    let lastState=null;
    let lastMainMode='bgm';
    let lastActiveJob=false;
    let abcBusy=false;
    let abcTimerId=null;
    let abcStartedAt=0;
    let submitBusy=false;

    const EXAMPLE_PROMPT='warm indie pop ballad, clear Korean female vocal, acoustic guitar and soft Rhodes piano, subtle live drums, intimate studio mix';
    const EXAMPLE_LYRICS=`[Intro - Soft Acoustic Guitar]

[Verse 1 - Intimate Vocal, Warm Piano]
창가에 번지는 저녁 노을 아래
하루의 숨결을 조용히 내려놔

[Chorus - Full Band, Stacked Harmonies]
천천히 걸어도 괜찮아 오늘 밤은
우리의 노래가 별빛처럼 번져가

[Bridge - Stripped Back, Strings Swell]
지나온 시간은 모두 선율이 되어

[Outro - Gentle Fade Out]
내일의 아침을 다시 불러줘`;

    function composerCard(){return document.querySelector('.composer.card');}
    function isFlashActive(){return lastMainMode==='song'&&subMode==='flash';}

    function applySubMode(){
        const card=composerCard();
        const switcher=$('song-engine-switcher');
        const flashPanel=$('flash-composer');
        const inSong=lastMainMode==='song';
        const showFlash=inSong&&subMode==='flash';

        if(switcher)switcher.hidden=!inSong;
        if(flashPanel)flashPanel.hidden=!showFlash;
        if(card)card.classList.toggle('is-flash-mode',showFlash);

        const btnAce=$('song-engine-acestep');
        const btnFlash=$('song-engine-flash');
        if(btnAce){
            btnAce.classList.toggle('is-active',subMode==='acestep');
            btnAce.setAttribute('aria-pressed',String(subMode==='acestep'));
        }
        if(btnFlash){
            btnFlash.classList.toggle('is-active',subMode==='flash');
            btnFlash.setAttribute('aria-pressed',String(subMode==='flash'));
        }
        const instWrap=$('song-instrumental-wrap');
        if(instWrap&&inSong)instWrap.hidden=showFlash;

        syncControls();
    }

    function setSubMode(next){
        if(next!=='acestep'&&next!=='flash')return;
        subMode=next;
        try{localStorage.setItem(STORAGE_KEY,next);}catch(e){}
        applySubMode();
    }

    function updatePromptCount(){
        const el=$('flash-prompt');
        const count=$('flash-prompt-count');
        if(el&&count)count.textContent=`${el.value.length.toLocaleString('ko-KR')} / 2,000자`;
    }

    function updateDurationUI(){
        const autoChecked=Boolean($('flash-duration-auto')?.checked);
        const manualWrap=$('flash-duration-manual');
        if(manualWrap)manualWrap.hidden=autoChecked;
        const val=Number($('flash-seconds')?.value||60);
        if($('flash-seconds-number')&&document.activeElement!==$('flash-seconds-number')){
            $('flash-seconds-number').value=String(val);
        }
        for(const btn of document.querySelectorAll('[data-flash-duration]')){
            const target=Number(btn.dataset.flashDuration);
            btn.setAttribute('aria-pressed',String(!autoChecked&&val===target));
        }
    }

    function updateInstrumentalUI(){
        const isInst=Boolean($('flash-instrumental')?.checked);
        const lyricsSection=$('flash-lyrics-section');
        if(lyricsSection)lyricsSection.hidden=isInst;
        const btnLabel=$('flash-generate-label');
        if(btnLabel){
            btnLabel.textContent=abcBusy
                ?'ABC 악보 초안 생성 중…'
                :(isInst?'ACE-Music V1 Flash로 연주곡 만들기':'ACE-Music V1 Flash로 노래 만들기');
        }
    }

    function syncControls(){
        const ready=Boolean(lastState?.flashEngineReady);
        const setupActive=Boolean(window.StudioSetup?.active);
        const notice=$('flash-install-notice');
        if(notice)notice.hidden=ready;

        const prepareBtn=$('prepare-song-flash');
        if(prepareBtn){
            prepareBtn.disabled=setupActive||lastActiveJob||abcBusy;
            prepareBtn.textContent=setupActive?'모델 준비 진행 중…':'ACE-Music V1 Flash 엔진 설치 · 약 14GB';
        }

        const promptOk=Boolean($('flash-prompt')?.value.trim());
        const genBtn=$('flash-generate');
        if(genBtn){
            genBtn.disabled=!ready||!promptOk||lastActiveJob||setupActive||submitBusy||abcBusy;
            genBtn.classList.toggle('is-abc-busy',abcBusy);
            genBtn.setAttribute('aria-busy',String(abcBusy||submitBusy));
        }
        const abcBtn=$('flash-generate-abc');
        if(abcBtn){
            abcBtn.disabled=!ready||!promptOk||lastActiveJob||setupActive||submitBusy||abcBusy;
            abcBtn.textContent=abcBusy?'악보 초안 생성 중…':'1단계: ABC 악보 초안 만들기';
        }
        const abcScoreEl=$('flash-abc-score');
        if(abcScoreEl)abcScoreEl.readOnly=abcBusy;
        const abcDetails=$('flash-abc-details');
        if(abcDetails)abcDetails.classList.toggle('is-abc-loading',abcBusy);
        const resetBtn=$('flash-reset');
        if(resetBtn)resetBtn.disabled=abcBusy||submitBusy;
        const exBtn=$('flash-example');
        if(exBtn)exBtn.disabled=abcBusy||submitBusy;
        updatePromptCount();
        updateDurationUI();
        updateInstrumentalUI();
    }

    function collectOptions(){
        const autoDuration=Boolean($('flash-duration-auto')?.checked);
        const seconds=Math.max(10,Math.min(600,Math.round(Number($('flash-seconds')?.value||60))));
        const bpmRaw=$('flash-bpm')?.value?.trim();
        const seedRaw=$('flash-seed')?.value?.trim();
        const abcTemp=Number($('flash-abc-temp')?.value||0.7);
        const abcTopK=Number($('flash-abc-topk')?.value||30);
        const maxAbcTokens=Number($('flash-abc-tokens')?.value||8192);
        return {
            durationMode:autoDuration?'auto':'manual',
            seconds:autoDuration?null:seconds,
            instrumental:Boolean($('flash-instrumental')?.checked),
            bpm:bpmRaw?Number(bpmRaw):null,
            keyscale:($('flash-keyscale')?.value||'').trim(),
            abcMode:Boolean($('flash-abc-mode')?.checked),
            abcScore:($('flash-abc-score')?.value||'').trim(),
            abcTemperature:Number.isFinite(abcTemp)?abcTemp:0.7,
            abcTopK:Number.isFinite(abcTopK)?abcTopK:30,
            maxAbcTokens:Number.isFinite(maxAbcTokens)?maxAbcTokens:8192,
            lowVram:Boolean($('flash-low-vram')?.checked),
            wholeSong:$('flash-whole-song')?Boolean($('flash-whole-song').checked):true,
            deHarsh:$('flash-deharsh')?Boolean($('flash-deharsh').checked):true,
            quantization:$('flash-quantization')?.value||'auto',
            seed:seedRaw!==''&&Number.isFinite(Number(seedRaw))?Number(seedRaw):null,
        };
    }

    function insertTagAtCursor(tag){
        const el=$('flash-lyrics');
        if(!el)return;
        const start=el.selectionStart??el.value.length;
        const end=el.selectionEnd??el.value.length;
        const before=el.value.slice(0,start);
        const after=el.value.slice(end);
        const prefix=before&&!before.endsWith('\n')?'\n\n':'';
        const suffix=after&&!after.startsWith('\n')?'\n':'\n';
        el.value=before+prefix+tag+suffix+after;
        const caret=before.length+prefix.length+tag.length+1;
        el.focus();
        el.setSelectionRange(caret,caret);
    }

    function formatElapsedClock(sec){
        const total=Math.max(0,Math.floor(sec));
        const m=Math.floor(total/60);
        const s=total%60;
        return `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
    }

    function startAbcProgress(){
        abcStartedAt=Date.now();
        const box=$('flash-abc-progress');
        const timer=$('flash-abc-timer');
        const sub=$('flash-abc-progress-sub');
        const details=$('flash-abc-details');
        if(details)details.open=true;
        if(box)box.hidden=false;
        const tick=()=>{
            const elapsed=(Date.now()-abcStartedAt)/1000;
            if(timer)timer.textContent=formatElapsedClock(elapsed);
            if(sub){
                if(elapsed<20){
                    sub.textContent='프롬프트와 가사를 분석해 멜로디와 코드를 구성하고 있습니다.';
                }else if(elapsed<120){
                    sub.textContent='첫 실행 시 모델 워밍업이 포함되어 2~3분 이상 소요될 수 있습니다.';
                }else{
                    sub.textContent='모델 워밍업 후 ABC 악보 초안을 추출하고 있습니다. 완료될 때까지 잠시만 기다려 주세요.';
                }
            }
        };
        tick();
        if(abcTimerId)clearInterval(abcTimerId);
        abcTimerId=setInterval(tick,500);
    }

    function stopAbcProgress(){
        if(abcTimerId){
            clearInterval(abcTimerId);
            abcTimerId=null;
        }
        const box=$('flash-abc-progress');
        if(box)box.hidden=true;
    }

    async function handleGenerateAbc(){
        const msg=$('flash-abc-status');
        const prompt=($('flash-prompt')?.value||'').trim();
        if(!prompt){
            if(msg)msg.textContent='먼저 스타일 프롬프트를 입력해 주세요.';
            return;
        }
        abcBusy=true;
        startAbcProgress();
        syncControls();
        if(msg)msg.textContent='ABC 악보 초안을 생성 중입니다. 완료되기 전까지 노래 생성 버튼이 비활성화됩니다.';
        try{
            const res=await fetch('/api/flash/abc',{
                method:'POST',
                headers:{'Content-Type':'application/json'},
                body:JSON.stringify({
                    prompt,
                    lyrics:($('flash-lyrics')?.value||'').trim(),
                    options:collectOptions(),
                }),
            });
            const data=await res.json();
            if(!res.ok)throw new Error(data.error||'ABC 악보 생성에 실패했습니다.');
            const elapsedSec=Math.max(1,Math.round((Date.now()-abcStartedAt)/1000));
            if($('flash-abc-score'))$('flash-abc-score').value=data.abcScore||'';
            if($('flash-abc-mode'))$('flash-abc-mode').checked=true;
            if(data.seed!==undefined&&$('flash-seed'))$('flash-seed').value=String(data.seed);
            renderComposerAbcPreview();
            if(msg)msg.textContent=`ABC 악보 초안을 불러왔습니다 (${formatElapsedClock(elapsedSec)} 소요). 필요 시 코드를 수정한 뒤 노래를 생성하세요.`;
        }catch(error){
            if(msg)msg.textContent=error.message;
        }finally{
            stopAbcProgress();
            abcBusy=false;
            syncControls();
        }
    }

    async function handleGenerateSong(){
        const msg=$('flash-message');
        if(abcBusy){
            if(msg)msg.textContent='ABC 악보 초안 생성이 끝난 뒤 노래를 생성할 수 있습니다.';
            return;
        }
        const prompt=($('flash-prompt')?.value||'').trim();
        if(!prompt){
            if(msg)msg.textContent='음악 스타일 프롬프트를 입력해 주세요.';
            $('flash-prompt')?.focus();
            return;
        }
        const options=collectOptions();
        const rawLyrics=options.instrumental?'':($('flash-lyrics')?.value||'').trim();
        if(!rawLyrics)options.instrumental=true;
        const sys=lastState?.system||{};
        const hasNvidia=Boolean(sys.gpu&&sys.gpu.some(g=>g.vramGB>=5.5));
        const backend=sys.appleSilicon?'apple':(hasNvidia?'cuda':'cpu');
        const peakDb=Number($('peak-db')?.value??-8);
        const payload={
            title:($('flash-title')?.value||'').trim(),
            prompt,
            lyrics:rawLyrics,
            language:$('flash-language')?.value||'ko',
            settings:{
                policy:'manual',
                mode:'song-flash',
                model:'ace-music-flash',
                backend,
                peakDb:Number.isFinite(peakDb)?peakDb:-8,
                durationMode:options.durationMode,
                seconds:options.seconds,
                instrumental:options.instrumental,
                songFlash:options,
            },
        };
        submitBusy=true;
        syncControls();
        if(msg)msg.textContent='ACE-Music V1 Flash 생성 작업을 시작하고 있습니다…';
        try{
            const res=await fetch('/api/generate',{
                method:'POST',
                headers:{'Content-Type':'application/json'},
                body:JSON.stringify(payload),
            });
            const data=await res.json();
            if(!res.ok)throw new Error(data.error||'노래 생성을 시작하지 못했습니다.');
            if(msg)msg.textContent='ACE-Music V1 Flash 노래 생성을 시작했습니다. 오른쪽 노래 목록에서 진행 상황을 확인하세요.';
            if(typeof selectResultTab==='function'){
                selectResultTab('song',options.instrumental?'instrumental':'vocal');
            }
            if(typeof jobs==='function')await jobs();
        }catch(error){
            if(msg)msg.textContent=error.message;
        }finally{
            submitBusy=false;
            syncControls();
        }
    }

    function resetForm(){
        if($('flash-title'))$('flash-title').value='';
        if($('flash-prompt'))$('flash-prompt').value='';
        if($('flash-lyrics'))$('flash-lyrics').value='';
        if($('flash-instrumental'))$('flash-instrumental').checked=false;
        if($('flash-duration-auto'))$('flash-duration-auto').checked=true;
        if($('flash-seconds'))$('flash-seconds').value='60';
        if($('flash-seconds-number'))$('flash-seconds-number').value='60';
        if($('flash-bpm'))$('flash-bpm').value='';
        if($('flash-keyscale'))$('flash-keyscale').value='';
        if($('flash-seed'))$('flash-seed').value='';
        if($('flash-abc-mode'))$('flash-abc-mode').checked=false;
        if($('flash-abc-score'))$('flash-abc-score').value='';
        if($('flash-whole-song'))$('flash-whole-song').checked=true;
        if($('flash-deharsh'))$('flash-deharsh').checked=true;
        renderComposerAbcPreview();
        if($('flash-abc-status'))$('flash-abc-status').textContent='';
        if($('flash-message'))$('flash-message').textContent='새 ACE-Music V1 Flash 노래를 만들 준비가 되었습니다.';
        syncControls();
        $('flash-title')?.focus();
    }

    function sanitizeScoreFileBase(name){
        const cleaned=String(name||'SoriSoop_score').trim().replace(/[\\/:*?"<>|\x00-\x1f]+/g,'_').replace(/\s+/g,' ').slice(0,80);
        return cleaned||'SoriSoop_score';
    }

    function renderAbcInto(container,abcText){
        if(!container)return false;
        const text=String(abcText||'').trim();
        if(!text){
            container.innerHTML='';
            return false;
        }
        if(window.ABCJS&&typeof window.ABCJS.renderAbc==='function'){
            container.innerHTML='';
            container.removeAttribute('style');
            const inner=document.createElement('div');
            inner.className='abc-sheet-inner';
            container.append(inner);
            try{
                window.ABCJS.renderAbc(inner,text,{responsive:'resize',add_classes:true});
                return Boolean(inner.querySelector('svg'));
            }catch(e){
                container.textContent='악보를 그리는 중 오류가 발생했습니다. ABC 원문을 확인해 주세요.';
                return false;
            }
        }
        container.textContent=text;
        return false;
    }

    function triggerBlobDownload(blob,filename){
        const url=URL.createObjectURL(blob);
        const link=document.createElement('a');
        link.href=url;
        link.download=filename;
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(()=>URL.revokeObjectURL(url),4000);
    }

    function downloadAbcText(abcText,baseName){
        const text=String(abcText||'').trim();
        if(!text)return false;
        const fname=sanitizeScoreFileBase(baseName)+'.abc';
        triggerBlobDownload(new Blob([text+'\n'],{type:'text/plain;charset=utf-8'}),fname);
        return true;
    }

    function downloadAbcSvg(container,baseName){
        const svg=container?.querySelector('svg');
        if(!svg)return false;
        const clone=svg.cloneNode(true);
        clone.setAttribute('xmlns','http://www.w3.org/2000/svg');
        const vb=clone.getAttribute('viewBox');
        let bgW='100%',bgH='100%';
        if(vb){
            const parts=vb.trim().split(/[\s,]+/);
            if(parts.length===4){bgW=parts[2];bgH=parts[3];}
        }
        const bg=document.createElementNS('http://www.w3.org/2000/svg','rect');
        bg.setAttribute('x','0');bg.setAttribute('y','0');
        bg.setAttribute('width',bgW);bg.setAttribute('height',bgH);
        bg.setAttribute('fill','#ffffff');
        clone.insertBefore(bg,clone.firstChild);
        const serialized='<?xml version="1.0" encoding="UTF-8"?>\n'+new XMLSerializer().serializeToString(clone);
        const fname=sanitizeScoreFileBase(baseName)+'_score.svg';
        triggerBlobDownload(new Blob([serialized],{type:'image/svg+xml;charset=utf-8'}),fname);
        return true;
    }

    function renderComposerAbcPreview(){
        const wrap=$('flash-abc-preview-wrap');
        const canvas=$('flash-abc-preview');
        const text=($('flash-abc-score')?.value||'').trim();
        if(!wrap||!canvas)return;
        if(!text){
            wrap.hidden=true;
            canvas.innerHTML='';
            return;
        }
        wrap.hidden=false;
        renderAbcInto(canvas,text);
    }

    window.StudioScore={
        renderAbc:renderAbcInto,
        downloadAbc:downloadAbcText,
        downloadSvg:downloadAbcSvg,
    };

    function init(){
        $('song-engine-acestep')?.addEventListener('click',()=>setSubMode('acestep'));
        $('song-engine-flash')?.addEventListener('click',()=>setSubMode('flash'));

        $('flash-prompt')?.addEventListener('input',syncControls);
        $('flash-instrumental')?.addEventListener('change',syncControls);
        $('flash-duration-auto')?.addEventListener('change',syncControls);

        $('flash-seconds')?.addEventListener('input',()=>{
            if($('flash-seconds-number'))$('flash-seconds-number').value=$('flash-seconds').value;
            updateDurationUI();
        });
        $('flash-seconds-number')?.addEventListener('input',()=>{
            const val=Number($('flash-seconds-number').value);
            if(Number.isFinite(val)&&val>=10&&val<=600&&$('flash-seconds')){
                $('flash-seconds').value=String(Math.round(val));
                updateDurationUI();
            }
        });
        for(const btn of document.querySelectorAll('[data-flash-duration]')){
            btn.addEventListener('click',()=>{
                if($('flash-duration-auto'))$('flash-duration-auto').checked=false;
                if($('flash-seconds'))$('flash-seconds').value=btn.dataset.flashDuration;
                if($('flash-seconds-number'))$('flash-seconds-number').value=btn.dataset.flashDuration;
                updateDurationUI();
            });
        }
        for(const btn of document.querySelectorAll('[data-flash-tag]')){
            btn.addEventListener('click',()=>insertTagAtCursor(btn.dataset.flashTag));
        }
        $('flash-example')?.addEventListener('click',()=>{
            if($('flash-prompt'))$('flash-prompt').value=EXAMPLE_PROMPT;
            if($('flash-lyrics'))$('flash-lyrics').value=EXAMPLE_LYRICS;
            if($('flash-instrumental'))$('flash-instrumental').checked=false;
            syncControls();
        });
        $('flash-seed-random')?.addEventListener('click',()=>{
            const rand=Math.floor(Math.random()*2147483647);
            if($('flash-seed'))$('flash-seed').value=String(rand);
        });
        $('prepare-song-flash')?.addEventListener('click',()=>{
            window.StudioSetup?.prepareComponent('song-flash');
        });
        $('flash-generate-abc')?.addEventListener('click',handleGenerateAbc);
        $('flash-abc-score')?.addEventListener('input',renderComposerAbcPreview);
        $('flash-abc-download')?.addEventListener('click',()=>{
            const title=($('flash-title')?.value||'').trim()||'SoriSoop_Flash';
            downloadAbcText($('flash-abc-score')?.value||'',title);
        });
        $('flash-abc-download-svg')?.addEventListener('click',()=>{
            const title=($('flash-title')?.value||'').trim()||'SoriSoop_Flash';
            downloadAbcSvg($('flash-abc-preview'),title);
        });
        const flashPreview=$('flash-abc-preview');
        if(flashPreview){
            const togglePreview=()=>{
                const isThumb=flashPreview.classList.toggle('is-thumb');
                flashPreview.setAttribute('aria-expanded',String(!isThumb));
                flashPreview.setAttribute('aria-label',isThumb?'악보 펼쳐서 보기':'악보 접기');
            };
            flashPreview.addEventListener('click',togglePreview);
            flashPreview.addEventListener('keydown',event=>{
                if(event.key==='Enter'||event.key===' '){event.preventDefault();togglePreview();}
            });
        }
        $('flash-generate')?.addEventListener('click',handleGenerateSong);
        $('flash-reset')?.addEventListener('click',resetForm);

        renderComposerAbcPreview();
        applySubMode();
    }

    window.SongFlash={
        sync(nextState,nextMode,nextActiveJob){
            lastState=nextState||lastState;
            if(nextMode)lastMainMode=nextMode;
            lastActiveJob=Boolean(nextActiveJob);
            applySubMode();
        },
        getSubMode(){return subMode;},
        setSubMode,
        isActive:isFlashActive,
    };

    if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);
    else init();
})();
