let cancelling=false;
let qualityInstallRequest=false,qualityInstallError='';
let sa3InstallRequest=false,sa3InstallError='';
let state, mode='bgm', bgmModelChoice='small-music', dirty=false;
let jobHistory=[];
const durationOverrides={};
let durationDraft=false;
const promptDrafts={};
let instrumentalSelected=false;
function composerDraftKey(){return mode==='song'?(instrumentalSelected?'song-instrumental':'song-vocal'):mode;}
function switchComposerMode(next,nextInstrumental=instrumentalSelected){
    if(next===mode&&(next!=='song'||nextInstrumental===instrumentalSelected))return;
    promptDrafts[composerDraftKey()]={title:$('track-title').value,text:$('prompt').value,presets:window.MusicPresets?.snapshot()};
    mode=next;instrumentalSelected=nextInstrumental;
    const saved=promptDrafts[composerDraftKey()];
    $('track-title').value=saved?.title||'';
    $('prompt').value=saved?.text||'';
    window.MusicPresets?.restore(saved?.presets,songInstrumental()?'bgm':mode);
    if(mode==='sfx'){const d=document.querySelector('.prompt-presets');if(d)d.open=true;}
    updatePromptCount();
}
function songInstrumental(){return mode==='song'&&instrumentalSelected;}
function renderSongType(){
    $('song-type-vocal').setAttribute('aria-pressed',String(!instrumentalSelected));
    $('song-type-instrumental').setAttribute('aria-pressed',String(instrumentalSelected));
}
function songAutoDuration(){return mode==='song'&&!songInstrumental();}
function renderDurationInput(){
    const input=$('seconds-number'),slider=$('seconds');
    if(input.min!==slider.min||input.max!==slider.max||input.dataset.mode!==mode)durationDraft=false;
    input.min=slider.min;input.max=slider.max;input.dataset.mode=mode;
    if(!durationDraft)input.value=slider.value;
    const minVal=Number(slider.min||0),maxVal=Number(slider.max||100),curVal=Number(slider.value||minVal);
    const pct=maxVal>minVal?Math.min(100,Math.max(0,(curVal-minVal)/(maxVal-minVal)*100)):0;
    slider.style.setProperty('--range-pct',pct.toFixed(2)+'%');
    const valid=input.value!==''&&input.validity.valid;
    input.setAttribute('aria-invalid',String(!valid));
    $('duration-error').textContent=valid?'':`길이를 ${input.min}~${input.max}초 사이의 정수로 입력하세요.`;
}

function updatePromptCount(){const count=Array.from($('prompt').value).length;setText('prompt-character-count',count.toLocaleString('ko-KR')+' / 2,000자 · 공백·줄바꿈 포함');$('prompt-character-count').classList.toggle('over-limit',count>2000);}
function setText(id,text){if($(id)&&$(id).textContent!==text)$(id).textContent=text;}
const $=id=>document.getElementById(id);
const escapeHTML=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(url,body){const r=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const data=await r.json();if(!r.ok)throw Error(data.error||'요청에 실패했습니다.');return data;}
function recommendation(){const s=state.system;const hasNvidia=Boolean(s.gpu&&s.gpu.some(g=>g.vramGB>=5.5));const low=(s.ramGB||0)<12||(s.availableGB!==null&&s.availableGB<4);const recBackend=s.appleSilicon?'apple':((hasNvidia&&mode==='song')?'cuda':'cpu');return {model:mode==='song'?'ace-step':(mode==='sfx'?'small-sfx':bgmModelChoice),backend:recBackend,seconds:mode==='sfx'?3:((low||mode==='song')?30:60)};}
function applyRecommendation(){const r=recommendation();for(const k of ['model','backend'])$(k).value=r[k];const m=state.models[r.model];$('seconds').min=m.minSeconds??10;$('seconds').max=m.maxSeconds;$('seconds').value=durationOverrides[mode]??r.seconds;}
function render(){if(!state)return;const auto=$('policy').value==='auto';$('backend').disabled=auto;for(const opt of $('backend').options){if(opt.value==='apple')opt.hidden=!state.system.appleSilicon;else if(opt.value==='cuda')opt.hidden=!state.system.gpu?.some(g=>g.vramGB>=5.5);}$('model').disabled=auto&&mode!=='bgm';for(const opt of $('model').options){const match=state.models[opt.value]?.mode===mode;opt.hidden=auto&&!match;opt.disabled=auto&&!match;}$('seconds').disabled=false;$('bgm').classList.toggle('selected',mode==='bgm');$('song').classList.toggle('selected',mode==='song');$('sfx').classList.toggle('selected',mode==='sfx');$('bgm-instrumental-help').hidden=mode!=='bgm';renderSongType();$('song-instrumental-wrap').hidden=mode!=='song';$('lyrics-wrap').hidden=mode!=='song'||songInstrumental();if($('song-lyric-tools-wrap'))$('song-lyric-tools-wrap').hidden=mode!=='song'||songInstrumental();if($('song-reference-wrap'))$('song-reference-wrap').hidden=mode!=='song';window.MusicPresets?.setMode(songInstrumental()?'bgm':mode);const m=state.models[$('model').value]||state.models['small-music'];const minSec=m.minSeconds??10;$('seconds').min=minSec;$('seconds').max=m.maxSeconds;if(+$('seconds').value<minSec)$('seconds').value=minSec;if(+$('seconds').value>m.maxSeconds)$('seconds').value=m.maxSeconds;renderDurationInput();if($('min'))$('min').textContent=minSec+'초';$('max').textContent='모델 최대 '+m.maxSeconds+'초';const r=recommendation();$('basis').textContent=r.basis||'사양 기반 · 실측 전';const warnings=[];if(!songAutoDuration()&&+$('seconds').value>r.seconds)warnings.push('초기 권장 길이를 초과했습니다. 메모리 부족이나 처리 지연 가능성을 실기기에서 확인해야 합니다.');if(mode==='song'&&!songInstrumental()&&!songAutoDuration())warnings.push('가사를 직접 입력하고 짧은 노래부터 시작하세요. '+(state.system.ramGB<12?'8GB급 환경에서는 안정적인 실행을 보장할 수 없습니다.':'30~60초부터 실제 실행 검증이 필요합니다.'));if(mode==='song'&&!songInstrumental()&&!songAutoDuration()&&$('lyrics').value.replace(/\[[^\]]*\]/g,'').replace(/\s/g,'').length>+$('seconds').value*4)warnings.push('현재 길이에 비해 가사가 많습니다. 일부 가사가 생략될 수 있으니 자동 길이를 선택하거나 길이를 늘려 주세요.');if(mode==='song'&&!m.vocals)warnings.push('선택한 모델은 가사 기반 노래를 지원하지 않습니다. ACE-Step을 선택하세요.');if(mode!=='song'&&m.mode!==mode)warnings.push(mode==='sfx'?'효과음 만들기에는 Small-SFX 모델을 선택하세요.':'배경음악 만들기에는 Small-Music 또는 Medium 모델을 선택하세요.');if($('backend').value==='apple'&&!state.system.appleSilicon)warnings.push('Apple Silicon이 감지되지 않았습니다. CPU 실행 방식을 선택하세요.');if($('backend').value==='cuda'&&!state.system.gpu?.some(g=>g.vramGB>=5.5))warnings.push('NVIDIA GPU 가속(CUDA)에 필요한 외장 그래픽이 감지되지 않았습니다. CPU를 선택하세요.');if(state.system.availableGB!==null&&state.system.availableGB<3)warnings.push('가용 메모리가 적습니다. 다른 앱을 종료하고 다시 진단하세요.');const warningHTML=warnings.map(w=>`<div class="warning">${escapeHTML(w)}</div>`).join('');if($('warnings').innerHTML!==warningHTML)$('warnings').innerHTML=warningHTML;$('save').disabled=false;window.SongFlash?.sync(state,mode,activeJob);}
async function refresh(initial=false){try{$('refresh').disabled=true;const next=await api('/api/status');state=next;if(initial){mode=['bgm','song','sfx'].includes(next.settings.mode)?next.settings.mode:'bgm';if(next.settings.model==='medium')bgmModelChoice='medium';instrumentalSelected=next.settings.instrumental===true;$('song-quality').value=next.settings.songQuality==='quality'?'quality':'light';$('peak-db').value=next.settings.peakDb??-8;if(next.settings.songExpert)window.ExpertSettings.load(next.settings.songExpert);if(Number.isInteger(next.settings.seconds))durationOverrides[mode]=next.settings.seconds;if(next.settings.exaoneApiKey)$('exaone-api-key').value=next.settings.exaoneApiKey;if(next.settings.exaoneTimeout!==undefined&&$('lyric-gen-timeout'))$('lyric-gen-timeout').value=String(next.settings.exaoneTimeout);$('policy').value=next.settings.policy;if(next.settings.policy==='auto')applyRecommendation();else for(const k of ['model','backend','seconds']){if(k==='seconds'){const m=next.models[$('model').value]||next.models['small-music'];$('seconds').min=m.minSeconds??10;$('seconds').max=m.maxSeconds;}if(next.settings[k]!==undefined)$(k).value=next.settings[k];}selectResultTab(mode,songInstrumental()?'instrumental':'vocal');}else if($('policy').value==='auto')applyRecommendation();const s=state.system;const accelSupport=s.appleSilicon?'Apple Silicon (MPS) 가속 지원':(s.gpu?.some(g=>g.vramGB>=5.5)?'NVIDIA CUDA 가속 지원':'CPU 기본 실행 (GPU 가속 미지원)');const rows=[['시스템',s.os==='Darwin'?'macOS':s.os],['프로세서',s.chip],['가속 지원',accelSupport],['전체 메모리',s.ramGB===null?'확인 불가':s.ramGB+' GB'],['현재 가용량 ≈',s.availableGB===null?'확인 불가':s.availableGB+' GB'],['그래픽',s.appleSilicon?'Apple 통합 그래픽':s.gpu.map(g=>g.name+' / '+g.vramGB+' GB').join(', ')||'NVIDIA 미감지 · 기타 GPU 미확인'],['여유 저장 공간',s.diskFreeGB+' GB']];$('system').innerHTML=rows.map(([k,v])=>`<div class="metric"><span>${escapeHTML(k)}</span><b>${escapeHTML(v).replace(/(\d+(?:\.\d+)?) GB/g,'$1&nbsp;GB')}</b></div>`).join('');render();if(!initial)$('message').textContent='진단을 갱신했습니다. 직접 설정과 고정값은 유지됩니다.';}catch(e){$('message').textContent=e.message;}finally{$('refresh').disabled=false;}}
for(const id of ['bgm','song','sfx'])$(id).onclick=()=>{if(!state)return;switchComposerMode(id);dirty=true;sa3InstallError='';if($('policy').value!=='manual')applyRecommendation();selectResultTab(id,songInstrumental()?'instrumental':'vocal');render();jobs();};
$('policy').onchange=()=>{if(!state)return;if($('policy').value!=='manual')applyRecommendation();dirty=true;render();};
$('song-quality').onchange=()=>{dirty=true;qualityInstallError='';render();};
$('prepare-song-quality').onclick=async()=>{
    if(window.StudioSetup?.active&&window.StudioSetup.status?.component==='song-quality'){window.StudioSetup.open();return;}
    if(qualityInstallRequest)return;
    qualityInstallRequest=true;qualityInstallError='';render();
    try{await window.StudioSetup.prepareQuality();}
    catch(e){qualityInstallError=e.message;$('message').textContent=e.message;}
    finally{qualityInstallRequest=false;render();}
};
$('prepare-sa3-model').onclick=async()=>{
    const comp=$('model').value==='medium'?'bgm-medium':'sfx';
    if(window.StudioSetup?.active&&window.StudioSetup.status?.component===comp){window.StudioSetup.open();return;}
    if(sa3InstallRequest)return;
    sa3InstallRequest=true;sa3InstallError='';render();
    try{await window.StudioSetup.prepareComponent(comp);}
    catch(e){sa3InstallError=e.message;$('message').textContent=e.message;}
    finally{sa3InstallRequest=false;render();}
};
$('model').oninput=()=>{if(mode==='bgm'&&['small-music','medium'].includes($('model').value))bgmModelChoice=$('model').value;sa3InstallError='';dirty=true;render();};
$('backend').oninput=()=>{dirty=true;render();};
$('seconds').oninput=()=>{durationDraft=false;durationOverrides[mode]=+$('seconds').value;dirty=true;render();};
$('seconds-number').oninput=()=>{
    const input=$('seconds-number');durationDraft=true;dirty=true;
    if(input.value!==''&&input.validity.valid){$('seconds').value=input.value;durationOverrides[mode]=+$('seconds').value;}
    render();
};
$('refresh').onclick=()=>refresh();
$('save').onclick=async()=>{if(!state)return;try{await api('/api/settings',selectedSettings());dirty=false;$('message').textContent='설정을 저장했습니다. 다음 실행에도 유지됩니다.';}catch(e){$('message').textContent=e.message;}};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
refresh(true);

function selectedSettings(){const duration=$('seconds-number');if(!songAutoDuration()&&(duration.value===''||!duration.checkValidity())){duration.focus();duration.reportValidity();throw Error(`음악 길이를 ${duration.min}~${duration.max}초 사이의 정수로 입력하세요.`);}if($('peak-db').value.trim()===''||!$('peak-db').checkValidity())throw Error('최대 게인은 -24~0dB 범위로 설정하세요.');return {peakDb:Number($('peak-db').value),policy:$('policy').value,mode,model:$('model').value,backend:$('backend').value,seconds:songAutoDuration()?null:+$('seconds').value,...(mode==='song'?{instrumental:songInstrumental(),durationMode:songInstrumental()?'manual':'auto',songQuality:$('song-quality').value,songExpert:window.ExpertSettings.value()}:{})};}
const generateButton=document.querySelector('.generate');
let submitting=false, activeJob=false, autoPlayPendingId=null, autoPlayEnabled=localStorage.getItem('music-autoplay-completed')==='true';
$('lyrics').addEventListener('input',()=>render());
$('prompt').addEventListener('input',updatePromptCount);
updatePromptCount();
$('peak-db').oninput=()=>{dirty=true;};
function renderSongQuality(){
    const quality=$('song-quality').value==='quality',qualityReady=state.songPlanners?.quality===true;
    const setup=window.StudioSetup,installing=!!setup?.active&&setup.status?.component==='song-quality';
    const busy=installing||qualityInstallRequest,baseReady=!!state.songEngines?.[$('backend').value];
    const error=qualityInstallError||(!qualityReady&&setup?.status?.component==='song-quality'&&setup.status.state==='failed'?setup.status.error:'');
    const notice=$('quality-install-notice'),button=$('prepare-song-quality');
    notice.hidden=mode!=='song'||!quality;
    $('song-quality').setAttribute('aria-describedby',quality?'quality-install-title quality-install-message song-quality-help':'song-quality-help');
    notice.classList.toggle('is-ready',qualityReady);notice.classList.toggle('is-installing',busy&&!qualityReady);notice.classList.toggle('is-error',!!error&&!qualityReady);
    setText('quality-install-title',qualityReady?'1.7B 품질 모델이 설치되어 있습니다.':busy?'1.7B 품질 모델을 설치하고 있습니다.':error?'품질 모델 설치를 완료하지 못했습니다.':'1.7B 품질 모델이 아직 설치되어 있지 않습니다.');
    const blocked=!baseReady?'먼저 상단 [준비 상태]에서 기본 실행 준비를 완료해 주세요.':activeJob?'현재 음악 생성이 끝나면 설치할 수 있습니다.':setup?.active&&!installing?'다른 모델 준비가 끝나면 설치할 수 있습니다.':'';
    setText('quality-install-message',qualityReady?(setup?.active?'모델 설치를 마쳤습니다. 진행 중인 준비가 끝나면 사용할 수 있습니다.':'설치가 완료되어 노래 생성에 사용할 수 있습니다.'):busy?'다운로드와 설치가 진행 중입니다. 진행 상황 창에서 처리 내용을 확인할 수 있습니다.':(error?error+' ':'')+'처음 한 번 약 3.7GB를 다운로드하면 이 컴퓨터에서 사용할 수 있습니다. 아래 설치 버튼을 눌러 주세요.'+(blocked?' '+blocked:''));
    button.hidden=mode!=='song'||!quality||qualityReady;
    button.disabled=qualityInstallRequest||(!installing&&(activeJob||submitting||!!setup?.active||!baseReady));
    setText('prepare-song-quality',installing?'설치 진행 상황 보기':qualityInstallRequest?'설치를 시작하고 있습니다…':error?'1.7B 품질 모델 설치 다시 시도':'1.7B 품질 모델 설치 · 약 3.7GB');
    setText('song-quality-help',quality?'RAM 16GB 이상을 권장합니다. CPU에서는 느릴 수 있으며 Windows의 품질 모델 성능은 추가 검증이 필요합니다. 가사·발음의 완벽한 일치는 보장하지 않습니다.':'적은 메모리와 빠른 준비를 위한 모델입니다. 긴 노래에서는 가사 누락·오발음이 생길 수 있습니다.');
    return {quality,qualityReady};
}
function renderSa3Model(){
    const selected=$('model').value;
    const isExtra=mode!=='song'&&(selected==='medium'||selected==='small-sfx');
    const comp=selected==='medium'?'bgm-medium':'sfx';
    const label=selected==='medium'?'Stable Audio 3 Medium 고품질 배경음악':'Stable Audio 3 Small-SFX 효과음';
    const sizeText=selected==='medium'?($('backend').value==='apple'?'약 5.5GB':'약 1.8GB'):($('backend').value==='apple'?'약 1.1GB':'약 0.6GB');
    const ready=state.sa3Models?.[$('backend').value]?.[selected]===true;
    const setup=window.StudioSetup,installing=!!setup?.active&&setup.status?.component===comp;
    const busy=installing||sa3InstallRequest,baseReady=!!state.engines?.[$('backend').value];
    const error=sa3InstallError||(!ready&&setup?.status?.component===comp&&setup.status.state==='failed'?setup.status.error:'');
    const notice=$('sa3-install-notice'),button=$('prepare-sa3-model');
    notice.hidden=!isExtra;
    notice.classList.toggle('is-ready',ready);notice.classList.toggle('is-installing',busy&&!ready);notice.classList.toggle('is-error',!!error&&!ready);
    setText('sa3-install-title',ready?`${label} 모델이 설치되어 있습니다.`:busy?`${label} 모델을 설치하고 있습니다.`:error?`${label} 모델 설치를 완료하지 못했습니다.`:`${label} 모델이 아직 설치되어 있지 않습니다.`);
    const blocked=!baseReady?'먼저 상단 [준비 상태]에서 기본 실행 준비를 완료해 주세요.':activeJob?'현재 작업이 끝나면 설치할 수 있습니다.':setup?.active&&!installing?'다른 모델 준비가 끝나면 설치할 수 있습니다.':'';
    setText('sa3-install-message',ready?(setup?.active?'모델 설치를 마쳤습니다. 진행 중인 준비가 끝나면 사용할 수 있습니다.':(selected==='medium'?'설치가 완료되어 최대 380초 고품질 배경음악 생성에 사용할 수 있습니다.':'설치가 완료되어 효과음 생성에 사용할 수 있습니다.')):busy?'다운로드와 설치가 진행 중입니다. 진행 상황 창에서 처리 내용을 확인할 수 있습니다.':(error?error+' ':'')+`처음 한 번 ${sizeText}를 다운로드하면 이 컴퓨터에서 사용할 수 있습니다. 아래 설치 버튼을 눌러 주세요.`+(blocked?' '+blocked:''));
    button.hidden=!isExtra||ready;
    button.disabled=sa3InstallRequest||(!installing&&(activeJob||submitting||!!setup?.active||!baseReady));
    setText('prepare-sa3-model',installing?'설치 진행 상황 보기':sa3InstallRequest?'설치를 시작하고 있습니다…':error?`${label} 모델 설치 다시 시도`:`${label} 모델 설치 · ${sizeText}`);
    return {ready};
}
const originalRender=render;
render=function(){originalRender();window.GenerationOptions.render(mode,songInstrumental());window.ExpertSettings.render(mode);window.StudioModes?.syncBeginnerView();updatePromptCount();generateButton.classList.toggle('is-generating',submitting||activeJob);$('manual-duration-controls').hidden=songAutoDuration();$('auto-duration-help').hidden=!songAutoDuration();$('seconds').hidden=mode==='sfx';const rl=document.querySelector('#manual-duration-controls .range-labels');if(rl)rl.hidden=mode==='sfx';$('seconds').disabled=songAutoDuration();$('seconds-number').disabled=songAutoDuration();$('generation-status').classList.toggle('is-generating',submitting||activeJob);$('cancel-generation').hidden=!activeJob;$('cancel-generation').disabled=cancelling;$('cancel-generation').innerHTML=window.StudioIcons('stop')+' <span>'+(cancelling?'중단 요청 중…':'생성 중단')+'</span>';$('song-quality-wrap').hidden=mode!=='song';if(!state)return;const {quality,qualityReady}=renderSongQuality();const {ready:sa3ExtraReady}=renderSa3Model();setText('prompt-limit-help',mode==='song'?'음악 설명은 최대 2,000자까지 입력할 수 있습니다. 번역 후 음악 설명·내부 지시문을 포함해 엔진 한도인 256토큰을 검사합니다. 초과하면 줄일 수 있도록 안내하며 자동으로 자르지 않습니다.':'설명은 최대 2,000자까지 입력할 수 있습니다.');setText('prompt-language-help',state.translationReady?'한글로 입력한 설명은 내 컴퓨터에서 영어로 자동 변환해 생성에 사용합니다. 제목과 가사는 원문을 유지합니다.':'한글 자동 번역 모델이 준비되지 않았습니다. 영어 설명이나 프리셋을 사용해 주세요.');const selectedModel=$('model').value;const supported=(mode==='bgm'&&((selectedModel==='small-music'&&state.engines[$('backend').value])||(selectedModel==='medium'&&sa3ExtraReady)))||(mode==='sfx'&&selectedModel==='small-sfx'&&sa3ExtraReady)||(mode==='song'&&selectedModel==='ace-step'&&state.songEngines?.[$('backend').value]&&(!quality||qualityReady));generateButton.disabled=!supported||submitting||activeJob||window.StudioSetup?.active;const modeLabel=mode==='song'?'노래 만들기':(mode==='sfx'?'효과음 만들기':'배경음악 만들기');const buttonLabel=(submitting||activeJob)?'생성 중…':modeLabel;const buttonHTML=window.StudioIcons((submitting||activeJob)||mode==='song'?'music':'sparkles')+' <span>'+buttonLabel+'</span>';if(generateButton.innerHTML!==buttonHTML)generateButton.innerHTML=buttonHTML;$('new-track').setAttribute('aria-label',mode==='song'?'노래 새로 만들기':(mode==='sfx'?'효과음 새로 만들기':'배경음악 새로 만들기'));document.querySelector('.composer>.footnote').textContent=mode==='song'?(songInstrumental()?'ACE-Step · 가사와 보컬 없이 연주곡을 생성합니다. 첫 생성은 모델 준비 시간이 포함됩니다.':'ACE-Step · 입력한 가사로 보컬과 반주를 함께 생성합니다. 첫 생성은 모델 준비 시간이 포함됩니다.'):mode==='sfx'?'Stable Audio 3 Small-SFX · 자연음, 폴리, UI, SF 등 다양한 효과음을 생성합니다.':selectedModel==='medium'?'Stable Audio 3 Medium · 고품질 배경음악을 최대 380초까지 생성합니다.':(state.translationReady?'Small-Music 배경음악 생성 · 한글·영어 설명과 프리셋을 사용할 수 있습니다.':'Small-Music 배경음악 생성 · 영어 설명 또는 프리셋을 사용해 주세요.');document.querySelector('label[for="prompt"]').textContent=mode==='sfx'?'효과음':'프롬프트';$('prompt').placeholder=mode==='sfx'?'나무 바닥 위를 천천히 걷는 발자국 소리와 멀리서 들리는 빗소리.':'햇살이 들어오는 카페, 따뜻한 피아노와 부드러운 드럼. 일상의 기록에 어울리는 차분한 음악.';$('track-title').placeholder=mode==='sfx'?'예: 밤비 내리는 창가 소리':'예: 햇살이 머무는 아침';};
generateButton.onclick=async()=>{submitting=true;render();$('results-notice').textContent='';$('generation-status').textContent='생성 요청을 보내고 있습니다…';try{const selectedRefIds=mode==='song'?[...new Set([$('reference-audio-select')?.value,$('reference-audio-select-2')?.value].filter(Boolean))]:[];const created=await api('/api/generate',{settings:selectedSettings(),title:$('track-title').value,prompt:window.GenerationOptions.prompt($('prompt').value),negativePrompt:window.GenerationOptions.negative(),lyrics:songInstrumental()?'':$('lyrics').value,language:songInstrumental()?'unknown':$('language').value,referenceAudioIds:selectedRefIds});autoPlayPendingId=created.id;selectResultTab(created.settings.mode,created.settings.instrumental?'instrumental':'vocal');resultPages[resultPageKey()]=1;$('message').textContent='';$('results-notice').textContent='';await jobs();$('results').scrollIntoView({block:'start',behavior:'instant'});}catch(e){$('message').textContent=e.message;$('generation-status').textContent=e.message;}finally{submitting=false;render();}};
$('cancel-generation').onclick=async()=>{autoPlayPendingId=null;if(cancelling)return;cancelling=true;render();try{await api('/api/cancel',{});$('message').textContent='생성 중단을 요청했습니다.';await jobs();}catch(e){$('message').textContent=e.message;}finally{cancelling=false;render();}};
const statusLabels={queued:'대기 중',running:'생성 중',completed:'완료',cancelled:'취소됨',failed:'실패',interrupted:'중단됨'};
let jobsSignature='';
const RESULT_MODES=['bgm','song','sfx'];
let resultMode='bgm';
function getPageSize(){return 12;}
const resultPages={bgm:1,'song-vocal':1,'song-instrumental':1,sfx:1};
let songResultType='vocal';
function resultPageKey(){return resultMode==='song'?'song-'+songResultType:resultMode;}
function isSongMode(m){return m==='song'||m==='song-flash';}
function matchesCurrentResults(job){const m=job.settings.mode||'bgm';return (resultMode==='song'?isSongMode(m):m===resultMode)&&(resultMode!=='song'||Boolean(job.settings.instrumental)===(songResultType==='instrumental'));}
function resultKind(){return resultMode==='song'?(songResultType==='instrumental'?'연주곡':'노래'):(resultMode==='sfx'?'효과음':'배경음악');}
const selectedJobIds=new Set();
let paginationSignature='';
window.addEventListener('sorisoop:uimodechange',()=>{if(typeof jobHistory!=='undefined'&&typeof renderResultPage==='function'){resultPages[resultPageKey()]=1;renderResultPage(jobHistory.filter(matchesCurrentResults));}});
function selectResultTab(value,songType){
    if(value==='song'&&['vocal','instrumental'].includes(songType))songResultType=songType;
    if(!RESULT_MODES.includes(value))value='bgm';
    resultMode=value;localStorage.setItem('music-result-tab',value);
    selectedJobIds.clear();
    for(const key of RESULT_MODES){
        const tab=$('results-'+key);
        tab.classList.toggle('selected',key===value);
        tab.setAttribute('aria-selected',String(key===value));
        tab.tabIndex=key===value?0:-1;
    }
    $('song-result-types').hidden=value!=='song';
    for(const type of ['vocal','instrumental']){
        const tab=$('results-song-'+type);
        tab.setAttribute('aria-selected',String(type===songResultType));
        tab.tabIndex=type===songResultType?0:-1;
        tab.classList.toggle('selected',type===songResultType);
    }
    $('jobs').setAttribute('aria-labelledby',value==='song'?'results-song-'+songResultType:'results-'+value);
    syncBatchSelectionUI();
}
for(const key of RESULT_MODES){
    $('results-'+key).onclick=()=>{selectResultTab(key);jobs();};
    $('results-'+key).onkeydown=event=>{
        if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
        event.preventDefault();
        const idx=RESULT_MODES.indexOf(resultMode);
        const next=event.key==='Home'?RESULT_MODES[0]:event.key==='End'?RESULT_MODES[RESULT_MODES.length-1]:RESULT_MODES[(idx+(event.key==='ArrowRight'?1:RESULT_MODES.length-1))%RESULT_MODES.length];
        selectResultTab(next);$('results-'+next).focus();jobs();
    };
}
for(const type of ['vocal','instrumental']){
    const tab=$('results-song-'+type);
    tab.onclick=()=>{selectResultTab('song',type);jobs();};
    tab.onkeydown=event=>{
        if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
        event.preventDefault();
        const next=event.key==='Home'?'vocal':event.key==='End'?'instrumental':songResultType==='vocal'?'instrumental':'vocal';
        selectResultTab('song',next);$('results-song-'+next).focus();jobs();
    };
}
selectResultTab(resultMode);
const resultSignatures=new Map();
const expandedResults=new Set();
function getCurrentPageJobs(){
    const currentModeJobs=jobHistory.filter(matchesCurrentResults);
    const pageSize=getPageSize(resultMode);
    const page=resultPages[resultPageKey()]||1;
    return currentModeJobs.slice((page-1)*pageSize,page*pageSize);
}
function syncBatchSelectionUI(){
    const existingIds=new Set(jobHistory.map(j=>j.id));
    for(const id of selectedJobIds){if(!existingIds.has(id))selectedJobIds.delete(id);}
    const count=selectedJobIds.size;
    const countSpan=$('selected-count');
    if(countSpan)countSpan.textContent=count;
    const deleteBtn=$('delete-selected-results');
    if(deleteBtn){
        deleteBtn.disabled=count===0;
        deleteBtn.textContent=`선택 삭제 (${count})`;
    }
    const pageJobs=getCurrentPageJobs().filter(j=>!['queued','running'].includes(j.status));
    const pageSelected=pageJobs.filter(j=>selectedJobIds.has(j.id));
    const selectAllCheckbox=$('select-all-results');
    if(selectAllCheckbox){
        if(pageJobs.length>0&&pageSelected.length===pageJobs.length){
            selectAllCheckbox.checked=true;
            selectAllCheckbox.indeterminate=false;
        }else if(pageSelected.length>0){
            selectAllCheckbox.checked=false;
            selectAllCheckbox.indeterminate=true;
        }else{
            selectAllCheckbox.checked=false;
            selectAllCheckbox.indeterminate=false;
        }
    }
    for(const cb of document.querySelectorAll('.result-item-checkbox')){
        cb.checked=selectedJobIds.has(cb.dataset.selectId);
    }
}
function renderResultPage(allItems){
    const pageSize=getPageSize(resultMode);
    const total=allItems.length;
    const pages=Math.max(1,Math.ceil(total/pageSize));
    const page=Math.max(1,Math.min(resultPages[resultPageKey()],pages));
    resultPages[resultPageKey()]=page;
    const items=allItems.slice((page-1)*pageSize,page*pageSize);
    const signature=JSON.stringify([resultPageKey(),page,items]);
    if(signature!==jobsSignature){jobsSignature=signature;updateResultList(items);}
    $('result-pagination').hidden=total===0;
    setText('pagination-info',`전체 ${total}개 · ${page} / ${pages} 페이지`);
    const numbers=[...new Set([1,pages,page-2,page-1,page,page+1,page+2].filter(n=>n>=1&&n<=pages))].sort((a,b)=>a-b);
    let buttons=`<button type="button" data-page="${page-1}" ${page===1?'disabled':''} aria-label="이전 페이지">이전</button>`;
    numbers.forEach((number,index)=>{
        if(index&&number>numbers[index-1]+1)buttons+='<span class="page-gap" aria-hidden="true">…</span>';
        buttons+=`<button type="button" data-page="${number}" aria-label="${number} 페이지" ${number===page?'aria-current="page"':''}>${number}</button>`;
    });
    buttons+=`<button type="button" data-page="${page+1}" ${page===pages?'disabled':''} aria-label="다음 페이지">다음</button>`;
    const pagerSignature=JSON.stringify([resultPageKey(),total,page,pages]);
    if(paginationSignature!==pagerSignature){paginationSignature=pagerSignature;$('pagination-buttons').innerHTML=buttons;}
    syncBatchSelectionUI();
}
$('pagination-buttons').addEventListener('click',event=>{
    const button=event.target.closest('[data-page]');
    if(!button||button.disabled)return;
    const page=Number(button.dataset.page);
    if(!Number.isInteger(page)||page<1||page===resultPages[resultPageKey()])return;
    resultPages[resultPageKey()]=page;
    renderResultPage(jobHistory.filter(matchesCurrentResults));
    $('results-'+resultMode).focus({preventScroll:true});
    $('results').scrollIntoView({block:'start',behavior:'instant'});
});
function musicTime(value){const seconds=Math.max(0,Math.floor(Number(value)||0));return String(Math.floor(seconds/60)).padStart(2,'0')+':'+String(seconds%60).padStart(2,'0');}
function formatDuration(value){const s=Math.max(0,Math.floor(Number(value)||0));return `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')} (${s}초)`;}
function durationText(job){if(Number.isFinite(job.durationSeconds))return musicTime(job.durationSeconds);return job.settings.durationMode==='auto'?'자동 · 가사 기준':musicTime(job.settings.seconds);}
function originalLyricsForJob(job){
    if(!job)return '';
    if(job.editSpec?.originalLyrics)return job.editSpec.originalLyrics;
    if(job.rootJobId&&job.rootJobId!==job.id){
        const root=jobHistory.find(item=>item.id===job.rootJobId);
        if(root?.lyrics)return root.editSpec?.originalLyrics||root.lyrics;
    }
    return job.lyrics||'';
}
function editRecordsForJob(job){
    if(!job)return [];
    if(Array.isArray(job.editHistory)&&job.editHistory.length){
        return job.editHistory.filter(item=>item&&typeof item==='object');
    }
    if(job.editSpec?.mode){
        const spec=job.editSpec;
        const start=Number.isFinite(Number(spec.repaintStart))?Number(spec.repaintStart):0;
        const end=Number.isFinite(Number(spec.repaintEnd))?Number(spec.repaintEnd):(Number.isFinite(Number(spec.targetDuration))?Number(spec.targetDuration):(Number(spec.sourceDuration)||0));
        return [{
            jobId:job.id,
            mode:spec.mode,
            subMode:spec.subMode,
            summaryLabel:spec.summaryLabel||'',
            repaintStart:start,
            repaintEnd:end,
            startClock:spec.startClock||musicTime(start),
            endClock:spec.endClock||musicTime(end),
            editedLyrics:(spec.editedLyrics??job.lyrics??'').trim(),
            editedPrompt:(job.prompt||'').trim()
        }];
    }
    return [];
}
function resultMarkup(job){
    const settings=job.settings;
    const pending=['queued','running'].includes(job.status);
    const title=job.title?.trim()||(job.title===undefined?job.prompt:'')||(isSongMode(settings.mode)?(settings.instrumental?'연주곡':'노래'):(settings.mode==='sfx'?'효과음':'배경음악'));
    const baseName=(job.title?.trim()||('music-'+job.id)).replace(/[\\/:*?"<>|\x00-\x1f]/g,'-').replace(/[. ]+$/,'').slice(0,80)||('music-'+job.id);
    const filename=baseName.startsWith('SoriSoop_')?baseName:('SoriSoop_'+baseName);
    const date=new Date(job.createdAt*1000).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
    const language=({ko:'한국어',en:'영어',ja:'일본어',zh:'중국어',unknown:'기타 언어'})[job.language]||job.language;
    const info=[['모델',state?.models[settings.model]?.name||settings.model],['실행 방식',settings.backend==='apple'?'Apple Silicon':(settings.backend==='cuda'?'NVIDIA CUDA 가속':'CPU')],['음악 길이',durationText(job)]];
    if(job.composition?.metadata?.bpm)info.push(['곡 구성 템포',job.composition.metadata.bpm+' BPM']);
    if(job.composition?.plannerModel)info.push(['곡 구성 모델',job.composition.plannerModel.includes('1.7B')?'품질 우선 · 1.7B':'가벼운 모델 · 0.6B']);
    if(language)info.push(['보컬 언어',language]);
    if(job.negativePrompt)info.push(['네거티브 프롬프트',job.negativePrompt]);
    if(settings.peakDb!==undefined)info.push(['최대 게인',settings.peakDb+'dB']);
    if(settings.songExpert){const e=settings.songExpert;info.push(['전문가 설정',`${e.inferenceSteps}단계 · 시프트 ${e.shift} · ${String(e.inferMethod).toUpperCase()} · ${e.sampler==='heun'?'Heun':'Euler'} · DCW ${e.dcw?'켬':'끔'} · 다양성 ${e.lmTemperature} · 반영 ${e.lmCfgScale} · Top-p ${e.lmTopP}`]);}
    if(Number.isFinite(job.outputPeakDb))info.push(['실제 피크',job.outputPeakDb.toFixed(1)+'dB']);
    if(Number.isFinite(job.elapsedSeconds))info.push(['처리 시간',formatDuration(job.elapsedSeconds)]);
    if(job.processPeakGB)info.push(['프로세스 최고 메모리',job.processPeakGB+'GB']);
    if(job.enginePeakGB)info.push(['엔진 최고 메모리',job.enginePeakGB+'GB']);
    if(job.editSpec?.summaryLabel)info.push(['다듬기 작업',job.editSpec.summaryLabel]);
    const canWorkshop=job.status==='completed'&&settings.mode==='song'&&Boolean(job.audioUrl);
    const flashBadge=settings.mode==='song-flash'?'<span class="result-edit-badge">Flash</span>':'';
    const editBadge=flashBadge+(job.editSpec?.summaryLabel?`<span class="result-edit-badge">${escapeHTML(job.editSpec.summaryLabel)}</span>`:'');
    const displayLyrics=originalLyricsForJob(job);
    const editRecords=editRecordsForJob(job);
    const editRecordsListHTML=editRecords.map((rec,idx)=>{
        const startClock=rec.startClock||musicTime(rec.repaintStart||0);
        const endClock=rec.endClock||musicTime(rec.repaintEnd||0);
        const rangeText=`시작 ${startClock} ~ 끝 ${endClock}`;
        const tagText=rec.summaryLabel||'다듬기 수정';
        const contentText=String(rec.editedLyrics||'').trim();
        const sameAsOriginal=Boolean(contentText&&displayLyrics&&contentText===displayLyrics.trim());
        const bodyText=contentText?(sameAsOriginal?'원본 가사와 동일 (가사 변경 없음)'+(rec.editedPrompt?`\n스타일: ${rec.editedPrompt}`:''):contentText):(rec.editedPrompt?`스타일 변경: ${rec.editedPrompt}`:'가사 변경 없음');
        return `<article class="edit-record-item"><div class="edit-record-head"><span class="edit-record-step">${editRecords.length>1?`${idx+1}차 수정`:'수정 기록'}</span><span class="edit-record-range">${escapeHTML(rangeText)}</span><span class="edit-record-badge">${escapeHTML(tagText)}</span></div><pre class="edit-record-lyrics">${escapeHTML(bodyText)}</pre></article>`;
    }).join('');
    let lyricsSectionMarkup='';
    if(editRecords.length){
        const hasOrig=Boolean(displayLyrics);
        lyricsSectionMarkup=`<section class="saved-lyrics saved-lyrics-tabbed"><div class="saved-lyrics-header"><h3>가사${language?' · '+escapeHTML(language):''}</h3><div class="saved-lyrics-header-actions"><div class="saved-lyrics-tabs" role="tablist" aria-label="가사 및 수정 내역 보기">${hasOrig?`<button type="button" class="saved-lyrics-tab is-active" role="tab" aria-selected="true" data-result-lyrics-tab="orig">원본 가사</button>`:''}<button type="button" class="saved-lyrics-tab ${hasOrig?'':'is-active'}" role="tab" aria-selected="${hasOrig?'false':'true'}" data-result-lyrics-tab="history">수정·보완 내역 (${editRecords.length})</button></div>${hasOrig?`<button type="button" class="secondary-button result-copy-btn" data-copy-lyrics="${escapeHTML(job.id)}" aria-label="가사 복사">${window.StudioIcons('copy')}<span>복사</span></button>`:''}</div></div>${hasOrig?`<div class="saved-lyrics-panel" role="tabpanel" data-result-lyrics-panel="orig"><pre>${escapeHTML(displayLyrics)}</pre></div>`:''}<div class="saved-lyrics-panel" role="tabpanel" data-result-lyrics-panel="history" ${hasOrig?'hidden':''}><div class="edit-records-list">${editRecordsListHTML}</div></div></section>`;
    }else if(displayLyrics){
        lyricsSectionMarkup=`<section class="saved-lyrics"><div class="result-section-head"><h3>가사${language?' · '+escapeHTML(language):''}</h3><button type="button" class="secondary-button result-copy-btn" data-copy-lyrics="${escapeHTML(job.id)}" aria-label="가사 복사">${window.StudioIcons('copy')}<span>복사</span></button></div><pre>${escapeHTML(displayLyrics)}</pre></section>`;
    }
    const abcScore=(job.abcScore||job.settings?.songFlash?.abcScore||'').trim();
    const abcSectionMarkup=abcScore?`<section class="saved-abc-score abc-sheet-box" data-abc-job="${escapeHTML(job.id)}"><div class="abc-sheet-head"><h3>악보 (ABC)</h3><div class="abc-sheet-actions"><button type="button" class="secondary-button abc-action-btn" data-abc-copy="${escapeHTML(job.id)}">ABC 복사</button><button type="button" class="secondary-button abc-action-btn" data-abc-svg="${escapeHTML(job.id)}" data-abc-filename="${escapeHTML(filename)}">악보(SVG) 저장</button>${job.abcUrl?`<a class="download-result download-abc" href="${escapeHTML(job.abcUrl)}" download="${escapeHTML(filename)}.abc">ABC 다운로드</a>`:`<button type="button" class="secondary-button abc-action-btn" data-abc-download="${escapeHTML(job.id)}" data-abc-filename="${escapeHTML(filename)}">ABC 저장</button>`}</div></div><div class="abc-sheet-canvas is-thumb" data-abc-canvas="${escapeHTML(job.id)}" role="button" tabindex="0" aria-expanded="false" aria-label="악보 펼쳐서 보기" title="클릭하여 악보 펼치기/접기"></div><details class="abc-raw-details"><summary>ABC 원문 보기</summary><pre class="abc-raw-pre">${escapeHTML(abcScore)}</pre></details></section>`:'';
    return `<details id="result-${escapeHTML(job.id)}" data-job-id="${escapeHTML(job.id)}" class="notice result-item result-disclosure ${escapeHTML(job.status)}">
      <summary class="result-summary"><label class="result-checkbox-label" onclick="event.stopPropagation()"><input type="checkbox" class="result-item-checkbox" data-select-id="${escapeHTML(job.id)}" aria-label="선택" ${pending?'disabled':''} ${selectedJobIds.has(job.id)?'checked':''}></label>${pending?`<span class="result-loading" role="status" aria-label="${job.status==='queued'?'생성 대기 중':'음악 생성 중'}">${window.StudioIcons('spinner')}</span>`:`<button type="button" class="result-play" data-play="${escapeHTML(job.id)}" aria-label="${job.audioUrl?'재생':'생성 완료 후 재생 가능'}" title="${job.audioUrl?'펼쳐서 재생':'생성 완료 후 재생 가능'}" aria-pressed="false" ${job.audioUrl?'':'disabled'}><span aria-hidden="true">${window.StudioIcons('play')}</span></button>`}<span class="result-summary-main"><span class="result-summary-title">${escapeHTML(title)}</span><span class="result-summary-meta"><span class="result-state ${escapeHTML(job.status)}">${escapeHTML(statusLabels[job.status]||job.status)}</span>${editBadge}<span>${escapeHTML(durationText(job))}</span><span>${escapeHTML(date)}</span></span></span>${canWorkshop?`<button type="button" class="result-workshop-chip" data-open-workshop="${escapeHTML(job.id)}" aria-label="${escapeHTML(title)} 노래 다듬기">${window.StudioIcons('wand')}<span>다듬기</span></button>`:''}${pending?`<label class="result-autoplay-label" onclick="event.stopPropagation()" title="생성 작업이 완료되면 자동으로 재생을 시작합니다"><input type="checkbox" class="result-autoplay-checkbox" ${autoPlayEnabled?'checked':''}> <span>생성 후 자동 재생</span></label>`:''}<span class="result-chevron" aria-hidden="true">${window.StudioIcons('chevron')}</span></summary>
      <div class="result-body"><p class="playback-message" role="status" aria-live="polite"></p>
        <form class="result-title-editor" hidden><label>제목<input class="track-title" name="title" type="text" maxlength="100" required autocomplete="off"></label><div class="title-editor-actions"><button type="submit">저장</button><button type="button" data-rename-cancel>취소</button></div></form><p class="rename-message" role="status" aria-live="polite"></p>
        ${job.audioUrl?window.AudioSpectrum.markup(escapeHTML(job.audioUrl)):''}
        ${job.phase?`<p class="job-phase">${escapeHTML(job.phase)}</p>`:''}
        ${job.error?`<p class="warning">${escapeHTML(job.error)}</p>${job.errorDetails?`<details class="result-error"><summary>오류 상세</summary><div class="result-error-toolbar"><button type="button" class="secondary-button result-error-copy" data-copy-error="${escapeHTML(job.id)}">오류 로그 복사</button></div><p class="result-error-text">${escapeHTML(job.errorDetails)}</p></details>`:''}`:''}
        <div class="result-section-head"><h3>음악 설명</h3>${job.prompt?`<button type="button" class="secondary-button result-copy-btn" data-copy-prompt="${escapeHTML(job.id)}" aria-label="스타일 복사">${window.StudioIcons('copy')}<span>복사</span></button>`:''}</div><p class="result-description">${escapeHTML(job.prompt||'')}</p>
        ${job.generationPrompt?`<details class="result-translation"><summary>생성에 사용한 영어 설명</summary><p>${escapeHTML(job.generationPrompt)}</p></details>`:''}
        ${job.referenceAudioName?`<p class="result-reference-audio">참조 오디오: <strong>${escapeHTML(job.referenceAudioName)}</strong></p>`:''}
        ${lyricsSectionMarkup}
        ${abcSectionMarkup}
        <details class="result-technical"><summary>생성 설정 및 처리 정보</summary><dl>${info.map(([key,value])=>`<div><dt>${escapeHTML(key)}</dt><dd>${escapeHTML(value)}</dd></div>`).join('')}</dl></details>
        <div class="result-actions">${['failed','error','cancelled'].includes(job.status)?`<button type="button" class="retry-result" data-retry-job="${escapeHTML(job.id)}" ${activeJob?'disabled':''}>다시 만들기</button>`:''}${canWorkshop?`<button type="button" class="workshop-result-btn" data-open-workshop="${escapeHTML(job.id)}">${window.StudioIcons('wand')}<span>노래 다듬기</span></button>`:''}<button type="button" class="rename-result" data-rename ${['running','queued'].includes(job.status)?'disabled':''}>제목 수정</button>${job.audioUrl?`<a class="download-result" href="${escapeHTML(job.audioUrl)}" download="${escapeHTML(filename)}.wav">WAV 다운로드</a><a class="download-result download-mp3" href="/audio/${escapeHTML(job.id)}.mp3" download="${escapeHTML(filename)}.mp3" aria-label="MP3 다운로드 · 320kbps">MP3 다운로드</a><button type="button" class="open-folder-result" data-open-folder="${escapeHTML(job.id)}" title="저장 폴더 열기">폴더 열기</button>`:''}<button class="delete-result" data-delete="${escapeHTML(job.id)}" ${['running','queued'].includes(job.status)?'disabled':''}>삭제</button></div><p class="download-message" role="status" aria-live="polite"></p>
      </div>
    </details>`;
}
function updateResultList(items){
    const list=$('jobs');
    const wanted=new Set(items.map(job=>'result-'+job.id));
    for(const node of [...list.children]){
        if(!wanted.has(node.id)){window.AudioSpectrum?.release(node);node.querySelector('audio')?.pause();node.remove();resultSignatures.delete(node.id);}
    }
    if(!items.length){
        const message=document.createElement('p');message.className='empty-results';
        message.textContent=resultMode==='song'?(songResultType==='instrumental'?'연주곡을 생성하면 여기에 표시됩니다.':'가사를 입력하고 노래를 생성하면 여기에 표시됩니다.'):(resultMode==='sfx'?'설명을 입력하고 효과음을 생성하면 여기에 표시됩니다.':'배경음악을 생성하면 여기에 표시됩니다.');
        list.append(message);return;
    }
    items.forEach((job,index)=>{
        const id='result-'+job.id,signature=JSON.stringify(job);
        let node=document.getElementById(id);
        const previous=resultSignatures.has(id)?JSON.parse(resultSignatures.get(id)):null;
        if(node&&previous&&previous.title!==job.title&&JSON.stringify({...previous,title:job.title})===signature){
            // A title change must retain the existing audio element and playback position.
            const template=document.createElement('template');template.innerHTML=resultMarkup(job).trim();
            node.querySelector('.result-summary-title').textContent=template.content.querySelector('.result-summary-title').textContent;
            for(const link of node.querySelectorAll('.download-result')){
                const selector=link.classList.contains('download-mp3')?'.download-mp3':(link.classList.contains('download-abc')?'.download-abc':'.download-result');
                const matched=template.content.querySelector(selector);
                if(matched)link.download=matched.download;
            }
            resultSignatures.set(id,signature);
        }
        if(!node||resultSignatures.get(id)!==signature){
            const template=document.createElement('template');template.innerHTML=resultMarkup(job).trim();
            const next=template.content.firstElementChild;
            next.open=node?.open??expandedResults.has(job.id);
            if(node?.querySelector('.result-technical')?.open)next.querySelector('.result-technical').open=true;
            if(node){window.AudioSpectrum?.release(node);node.querySelector('audio')?.pause();node.replaceWith(next);}
            node=next;resultSignatures.set(id,signature);
        }
        if(list.children[index]!==node)list.insertBefore(node,list.children[index]||null);
        window.AudioSpectrum?.attach(node);
        const abcCanvas=node.querySelector('[data-abc-canvas]');
        if(abcCanvas&&!abcCanvas.dataset.abcRendered){
            const rawAbc=node.querySelector('.abc-raw-pre')?.textContent||'';
            if(rawAbc.trim()){
                window.StudioScore?.renderAbc(abcCanvas,rawAbc);
                abcCanvas.dataset.abcRendered='1';
            }
        }
    });
}
function syncPlayButton(audio){
    const buttons=audio.closest('.result-disclosure')?.querySelectorAll('[data-play]');
    if(!buttons)return;
    const playing=!audio.paused&&!audio.ended;
    for(const button of buttons){
        button.classList.toggle('is-playing',playing);
        button.setAttribute('aria-pressed',String(playing));
        button.setAttribute('aria-label',playing?'일시정지':'재생');
        button.title=playing?'일시정지':'펼쳐서 재생';
        button.querySelector('span').innerHTML=window.StudioIcons(playing?'pause':'play');
    }
}
$('jobs').addEventListener('click',event=>{
    const button=event.target.closest('[data-rename],[data-rename-cancel]');
    if(!button||button.disabled)return;
    const card=button.closest('.result-disclosure'),form=card.querySelector('.result-title-editor');
    card.querySelector('.rename-message').textContent='';
    if(button.hasAttribute('data-rename-cancel')){
        form.hidden=true;card.querySelector('[data-rename]').focus({preventScroll:true});return;
    }
    const job=jobHistory.find(job=>job.id===card.dataset.jobId);
    form.elements.title.value=(job.title??job.prompt??'').slice(0,100);
    form.hidden=false;form.elements.title.focus();form.elements.title.select();
});
$('jobs').addEventListener('click',event=>{
    const button=event.target.closest('[data-open-workshop]');
    if(!button||button.disabled)return;
    event.preventDefault();event.stopPropagation();
    window.SongWorkshop?.open(button.dataset.openWorkshop);
});
$('jobs').addEventListener('click',event=>{
    const tab=event.target.closest('[data-result-lyrics-tab]');
    if(!tab)return;
    const box=tab.closest('.saved-lyrics-tabbed');
    if(!box)return;
    const target=tab.dataset.resultLyricsTab;
    for(const b of box.querySelectorAll('[data-result-lyrics-tab]')){
        const active=b.dataset.resultLyricsTab===target;
        b.classList.toggle('is-active',active);
        b.setAttribute('aria-selected',String(active));
    }
    for(const panel of box.querySelectorAll('[data-result-lyrics-panel]')){
        panel.hidden=panel.dataset.resultLyricsPanel!==target;
    }
});
$('jobs').addEventListener('click',async event=>{
    const abcCanvasEl=event.target.closest('[data-abc-canvas]');
    if(abcCanvasEl){
        const isThumb=abcCanvasEl.classList.toggle('is-thumb');
        abcCanvasEl.setAttribute('aria-expanded',String(!isThumb));
        abcCanvasEl.setAttribute('aria-label',isThumb?'악보 펼쳐서 보기':'악보 접기');
        return;
    }
    const retryBtn=event.target.closest('[data-retry-job]');
    if(retryBtn&&!retryBtn.disabled){
        const job=jobHistory.find(j=>j.id===retryBtn.dataset.retryJob);
        if(!job)return;
        const card=retryBtn.closest('.result-disclosure'),message=card?.querySelector('.download-message');
        retryBtn.disabled=true;
        if(message)message.textContent='같은 설정으로 다시 생성을 시작하고 있습니다…';
        try{
            const payload={
                title:job.title||'',
                prompt:job.prompt||'',
                lyrics:job.lyrics||'',
                language:job.language||'ko',
                negativePrompt:job.negativePrompt||'',
                settings:JSON.parse(JSON.stringify(job.settings||{})),
            };
            if(job.referenceAudioId)payload.referenceAudioId=job.referenceAudioId;
            if(Array.isArray(job.referenceAudioIds)&&job.referenceAudioIds.length)payload.referenceAudioIds=job.referenceAudioIds;
            if(job.editSpec)payload.editSpec=job.editSpec;
            const created=await api('/api/generate',payload);
            autoPlayPendingId=created.id;
            if(message)message.textContent='다시 생성을 시작했습니다.';
            resultPages[resultPageKey()]=1;
            await jobs();
        }catch(error){
            if(message)message.textContent=error.message||'다시 생성을 시작하지 못했습니다.';
            retryBtn.disabled=false;
        }
        return;
    }
    const copyPromptBtn=event.target.closest('[data-copy-prompt]');
    if(copyPromptBtn){
        const card=copyPromptBtn.closest('.result-disclosure'),message=card?.querySelector('.download-message');
        const job=jobHistory.find(j=>j.id===copyPromptBtn.dataset.copyPrompt);
        const text=(job?.prompt??card?.querySelector('.result-description')?.textContent??'').trim();
        if(!text)return;
        try{
            await navigator.clipboard.writeText(text);
            const orig=copyPromptBtn.innerHTML;
            copyPromptBtn.innerHTML=window.StudioIcons('check')+'<span>복사됨</span>';
            if(message)message.textContent='스타일(음악 설명)을 클립보드에 복사했습니다.';
            setTimeout(()=>{copyPromptBtn.innerHTML=orig;},1800);
        }catch(error){
            if(message)message.textContent='클립보드 복사에 실패했습니다.';
        }
        return;
    }
    const copyLyricsBtn=event.target.closest('[data-copy-lyrics]');
    if(copyLyricsBtn){
        const card=copyLyricsBtn.closest('.result-disclosure'),message=card?.querySelector('.download-message');
        const job=jobHistory.find(j=>j.id===copyLyricsBtn.dataset.copyLyrics);
        const text=(job?originalLyricsForJob(job):card?.querySelector('.saved-lyrics pre')?.textContent||'').trim();
        if(!text)return;
        try{
            await navigator.clipboard.writeText(text);
            const orig=copyLyricsBtn.innerHTML;
            copyLyricsBtn.innerHTML=window.StudioIcons('check')+'<span>복사됨</span>';
            if(message)message.textContent='가사를 클립보드에 복사했습니다.';
            setTimeout(()=>{copyLyricsBtn.innerHTML=orig;},1800);
        }catch(error){
            if(message)message.textContent='클립보드 복사에 실패했습니다.';
        }
        return;
    }
    const copyErrBtn=event.target.closest('[data-copy-error]');
    if(copyErrBtn){
        const card=copyErrBtn.closest('.result-disclosure'),message=card?.querySelector('.download-message');
        const errText=card?.querySelector('.result-error-text')?.textContent||'';
        if(!errText)return;
        try{
            await navigator.clipboard.writeText(errText);
            const orig=copyErrBtn.textContent;
            copyErrBtn.textContent='복사됨!';
            if(message)message.textContent='오류 상세 로그를 클립보드에 복사했습니다.';
            setTimeout(()=>{copyErrBtn.textContent=orig;},1800);
        }catch(error){
            if(message)message.textContent='클립보드 복사에 실패했습니다.';
        }
        return;
    }
    const copyBtn=event.target.closest('[data-abc-copy]');
    if(copyBtn){
        const card=copyBtn.closest('.result-disclosure'),message=card?.querySelector('.download-message');
        const raw=card?.querySelector('.abc-raw-pre')?.textContent?.trim()||'';
        if(!raw)return;
        try{
            await navigator.clipboard.writeText(raw);
            if(message)message.textContent='ABC 악보 원문을 클립보드에 복사했습니다.';
        }catch(error){
            if(message)message.textContent='클립보드 복사에 실패했습니다.';
        }
        return;
    }
    const svgBtn=event.target.closest('[data-abc-svg]');
    if(svgBtn){
        const card=svgBtn.closest('.result-disclosure'),message=card?.querySelector('.download-message');
        const canvas=card?.querySelector('[data-abc-canvas]');
        if(window.StudioScore?.downloadSvg(canvas,svgBtn.dataset.abcFilename||'SoriSoop_score')){
            if(message)message.textContent='오선지 악보(SVG) 파일 저장을 시작했습니다.';
        }else if(message){
            message.textContent='저장할 악보 이미지를 찾지 못했습니다.';
        }
        return;
    }
    const dlBtn=event.target.closest('[data-abc-download]');
    if(dlBtn){
        const card=dlBtn.closest('.result-disclosure'),message=card?.querySelector('.download-message');
        const raw=card?.querySelector('.abc-raw-pre')?.textContent?.trim()||'';
        if(window.StudioScore?.downloadAbc(raw,dlBtn.dataset.abcFilename||'SoriSoop_score')){
            if(message)message.textContent='ABC 악보 파일 저장을 시작했습니다.';
        }
        return;
    }
    const button=event.target.closest('[data-open-folder]');
    if(!button||button.disabled)return;
    const card=button.closest('.result-disclosure'),message=card?.querySelector('.download-message');
    try{
        await api('/api/open-folder',{id:button.dataset.openFolder});
        if(message)message.textContent='저장 폴더를 열었습니다.';
    }catch(error){if(message)message.textContent=error.message;}
});
$('jobs').addEventListener('keydown',event=>{
    if(event.key!=='Enter'&&event.key!==' ')return;
    const abcCanvasEl=event.target.closest('[data-abc-canvas]');
    if(!abcCanvasEl)return;
    event.preventDefault();
    const isThumb=abcCanvasEl.classList.toggle('is-thumb');
    abcCanvasEl.setAttribute('aria-expanded',String(!isThumb));
    abcCanvasEl.setAttribute('aria-label',isThumb?'악보 펼쳐서 보기':'악보 접기');
});
$('jobs').addEventListener('click',async event=>{
    const link=event.target.closest('.download-mp3');
    if(!link)return;
    event.preventDefault();
    if(link.getAttribute('aria-disabled')==='true')return;
    const card=link.closest('.result-disclosure'),message=card.querySelector('.download-message');
    link.setAttribute('aria-disabled','true');link.setAttribute('aria-busy','true');
    link.textContent='MP3 준비 중…';message.textContent='MP3 파일을 준비하고 있습니다. 처음에는 변환에 잠시 시간이 걸릴 수 있습니다.';
    try{
        const response=await fetch(link.href);
        if(!response.ok){
            const detail=await response.json().catch(()=>({}));
            throw new Error(detail.error||'MP3 다운로드에 실패했습니다. 다시 시도해 주세요.');
        }
        // Use an HTTP download so native app save dialogs receive the filename too.
        if(response.body)await response.body.cancel();
        const download=document.createElement('a');download.href=link.href;download.download=link.download;
        document.body.append(download);download.click();download.remove();
        message.textContent='MP3 다운로드를 시작했습니다.';
    }catch(error){message.textContent=error.message;}
    finally{link.removeAttribute('aria-disabled');link.removeAttribute('aria-busy');link.textContent='MP3 다운로드';}
});
$('jobs').addEventListener('keydown',event=>{
    if(event.key==='Escape'&&event.target.closest('.result-title-editor')){
        event.preventDefault();event.target.closest('.result-title-editor').querySelector('[data-rename-cancel]').click();
    }
});
$('jobs').addEventListener('submit',async event=>{
    const form=event.target.closest('.result-title-editor');if(!form)return;
    event.preventDefault();
    const card=form.closest('.result-disclosure'),message=card.querySelector('.rename-message');
    const controls=[...form.querySelectorAll('input,button')];
    const title=form.elements.title.value.trim();
    if(!title){message.textContent='제목을 1~100자로 입력하세요.';form.elements.title.focus();return;}
    controls.forEach(control=>control.disabled=true);message.textContent='제목을 저장하고 있습니다…';
    try{
        const updated=await api('/api/rename',{id:card.dataset.jobId,title});
        jobHistory=jobHistory.map(job=>job.id===updated.id?updated:job);
        renderResultPage(jobHistory.filter(matchesCurrentResults));
        form.hidden=true;message.textContent='제목을 저장했습니다.';
        card.querySelector('[data-rename]').focus({preventScroll:true});
    }catch(error){message.textContent=error.message;}
    finally{controls.forEach(control=>control.disabled=false);}
});
for(const type of ['play','pause','ended','error'])$('jobs').addEventListener(type,event=>{
    const audio=event.target;
    if(!audio.matches('audio'))return;
    if(type==='play'&&!audio.paused&&!audio.ended){
        for(const other of $('jobs').querySelectorAll('audio'))if(other!==audio)other.pause();
        audio.closest('.result-disclosure').querySelector('.playback-message').textContent='';
    }
    if(type==='error')audio.closest('.result-disclosure').querySelector('.playback-message').textContent='음악 파일을 불러올 수 없습니다. 다시 시도해 주세요.';
    syncPlayButton(audio);
},true);
$('jobs').addEventListener('click',async event=>{
    const button=event.target.closest('[data-play]');
    if(!button||button.disabled)return;
    event.preventDefault();event.stopPropagation();
    const card=button.closest('.result-disclosure'),audio=card.querySelector('audio');
    if(!audio)return;
    card.open=true;expandedResults.add(card.dataset.jobId);
    const message=card.querySelector('.playback-message');message.textContent='';
    try{
        if(audio.paused||audio.ended){
            for(const other of $('jobs').querySelectorAll('audio'))if(other!==audio)other.pause();
            window.AudioSpectrum?.prepare(audio);
            await audio.play();
        }else{
            audio.pause();
            if(button.classList.contains('result-play')){card.open=false;expandedResults.delete(card.dataset.jobId);}
        }
    }catch(error){
        if(error.name!=='AbortError')message.textContent='음악을 재생할 수 없습니다. 재생기를 눌러 다시 시도해 주세요.';
    }
    syncPlayButton(audio);
});
$('jobs').addEventListener('toggle',event=>{
    const item=event.target;
    if(!item.matches('.result-disclosure')||!item.isConnected)return;
    if(item.open)expandedResults.add(item.dataset.jobId);else expandedResults.delete(item.dataset.jobId);
},true);
function formatDotMatrixClock(sec){const total=Math.max(0,Math.floor(Number(sec)||0));const m=Math.floor(total/60),s=total%60;return String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');}
let activeRunStartedAt=0;
setInterval(()=>{const clockEl=document.querySelector('#generation-status.is-generating .dot-matrix-clock');if(clockEl&&activeRunStartedAt)clockEl.textContent=formatDotMatrixClock(Date.now()/1000-activeRunStartedAt);},1000);
function accelerationDeviceLabel(backend){if(backend==='apple')return '생성 가속 지원 장치: Apple Silicon';if(backend==='cuda')return '생성 가속 지원 장치: NVIDIA CUDA';if(backend==='cpu')return '생성 가속 지원 장치: CPU (느림)';return '';}
async function jobs(){try{const data=await api('/api/jobs');jobHistory=data.jobs;activeJob=data.jobs.some(j=>['queued','running'].includes(j.status));const visibleJobs=data.jobs.filter(matchesCurrentResults);for(const key of RESULT_MODES)$('count-'+key).textContent=data.jobs.filter(j=>key==='song'?isSongMode(j.settings.mode||'bgm'):(j.settings.mode||'bgm')===key).length;const latest=visibleJobs[0];const running=data.jobs.find(j=>['queued','running'].includes(j.status));const kind=resultKind();for(const type of ['vocal','instrumental'])$('count-song-'+type).textContent=data.jobs.filter(job=>isSongMode(job.settings.mode)&&Boolean(job.settings.instrumental)===(type==='instrumental')).length;const runningKind=running?.settings.mode==='song-flash'?(running.settings.instrumental?'연주곡 (Flash)':'노래 (Flash)'):(running?.settings.mode==='song'?(running.settings.instrumental?'연주곡':'노래'):(running?.settings.mode==='sfx'?'효과음':'배경음악'));const runningDevice=running?accelerationDeviceLabel(running.settings?.backend):'';const statusEl=$('generation-status');const subEl=$('generation-sub-status');if(running){activeRunStartedAt=running.createdAt||Date.now()/1000;const infoLine=(running.phase||(runningKind+' 생성 중')).trim();const isCpu=running.settings?.backend==='cpu';const existingLabel=statusEl.querySelector('.dot-matrix-label');const existingClock=statusEl.querySelector('.dot-matrix-clock');if(existingLabel&&existingClock&&statusEl.querySelector('.dot-matrix-scanner')){existingLabel.textContent=`${runningKind} 생성 중`;existingClock.textContent=formatDotMatrixClock(Date.now()/1000-activeRunStartedAt);}else{statusEl.innerHTML=`<div class="dot-matrix-main"><span class="dot-matrix-label">${escapeHTML(runningKind)} 생성 중</span><span class="dot-matrix-clock">${formatDotMatrixClock(Date.now()/1000-activeRunStartedAt)}</span></div><div class="dot-matrix-scanner" aria-hidden="true"><span></span></div>`;}if(subEl){let subHTML=infoLine?`<div>${escapeHTML(infoLine)}</div>`:'';if(runningDevice)subHTML+=`<div class="generation-accel-line"><strong>${escapeHTML(runningDevice)}</strong></div>`;if(isCpu)subHTML+=`<div class="generation-cpu-notice">CPU 가속 모드일 때 10분 이상, 설정에 따라 30분 이상이 소요될 수 있습니다.</div>`;subEl.innerHTML=subHTML;subEl.hidden=!subHTML;}}else{activeRunStartedAt=0;statusEl.textContent=latest?`${kind} 최근 작업: ${statusLabels[latest.status]||latest.status} · 총 ${visibleJobs.length}개`:`아직 생성한 ${kind} 결과가 없습니다.`;if(subEl){subEl.innerHTML='';subEl.hidden=true;}}render();renderResultPage(visibleJobs);window.SongWorkshop?.onJobsUpdated(data.jobs);if(autoPlayPendingId){const target=data.jobs.find(j=>j.id===autoPlayPendingId);if(target&&target.status==='completed'){const id=autoPlayPendingId;autoPlayPendingId=null;if(autoPlayEnabled){setTimeout(()=>{const card=$('result-'+id);if(card){card.open=true;const audio=card.querySelector('audio');if(audio)audio.play().catch(()=>{});}},60);}}else if(target&&['failed','error','cancelled'].includes(target.status)){autoPlayPendingId=null;}}}catch(e){$('message').textContent=e.message;}}
setInterval(jobs,2000);jobs();
$('new-track').onclick=()=>{resetDraftInputs();$('lyric-tools-status').textContent='';$('lyric-request-fallback').value='';$('lyric-request-fallback').hidden=true;$('message').textContent='새 '+(mode==='song'?'노래':(mode==='sfx'?'효과음':'배경음악'))+'를 만들 준비가 되었습니다.';updatePromptCount();$('track-title').focus();};
function resetDraftInputs(){
    delete promptDrafts[composerDraftKey()];
    $('track-title').value='';$('prompt').value='';window.GenerationOptions.reset();$('lyrics').value='';window.MusicPresets?.reset();updatePromptCount();
    localStorage.removeItem('music-prompt');localStorage.removeItem('music-lyrics');
}
resetDraftInputs();
// Clear browser-restored form values after a fresh load as well.
window.addEventListener('pageshow',event=>{if(!event.persisted)resetDraftInputs();});

$('jobs').addEventListener('change',event=>{
    const autoCb=event.target.closest('.result-autoplay-checkbox');
    if(autoCb){
        autoPlayEnabled=autoCb.checked;
        try{localStorage.setItem('music-autoplay-completed',String(autoPlayEnabled));}catch(e){}
        document.querySelectorAll('.result-autoplay-checkbox').forEach(input=>{input.checked=autoPlayEnabled;});
        return;
    }
    const cb=event.target.closest('.result-item-checkbox');
    if(!cb)return;
    const id=cb.dataset.selectId;
    if(cb.checked)selectedJobIds.add(id);
    else selectedJobIds.delete(id);
    syncBatchSelectionUI();
});

if($('select-all-results'))$('select-all-results').onchange=()=>{
    const checked=$('select-all-results').checked;
    const pageJobs=getCurrentPageJobs().filter(j=>!['queued','running'].includes(j.status));
    for(const job of pageJobs){
        if(checked)selectedJobIds.add(job.id);
        else selectedJobIds.delete(job.id);
    }
    syncBatchSelectionUI();
};

let resultsNoticeTimer=null;
function showResultsNotice(text){
    clearTimeout(resultsNoticeTimer);
    const el=$('results-notice');
    if(!el)return;
    el.textContent=text||'';
    if(text){
        resultsNoticeTimer=setTimeout(()=>{if($('results-notice'))$('results-notice').textContent='';},10000);
    }
}

if($('delete-selected-results'))$('delete-selected-results').onclick=async()=>{
    const toDelete=Array.from(selectedJobIds);
    if(!toDelete.length)return;
    if(!confirm(`선택한 ${toDelete.length}개의 생성 결과를 삭제하시겠습니까?\n삭제된 파일은 로컬 휴지통에 보관됩니다.`))return;
    const btn=$('delete-selected-results');
    btn.disabled=true;btn.textContent='삭제 중…';
    try{
        await api('/api/delete',{ids:toDelete});
        selectedJobIds.clear();
        await jobs();
        showResultsNotice(`${toDelete.length}개의 결과를 삭제했습니다. 파일은 로컬 휴지통에 보관됩니다.`);
    }catch(e){
        showResultsNotice(e.message);
    }finally{
        syncBatchSelectionUI();
    }
};

$('jobs').addEventListener('click',async event=>{
    const button=event.target.closest('[data-delete]');
    if(!button||button.disabled)return;
    button.disabled=true;button.textContent='삭제 중…';
    try{
        await api('/api/delete',{id:button.dataset.delete});
        selectedJobIds.delete(button.dataset.delete);
        await jobs();
        showResultsNotice('결과를 삭제했습니다. 파일은 로컬 휴지통에 보관됩니다.');
    }catch(e){
        showResultsNotice(e.message);
        button.disabled=false;button.textContent='삭제';
    }finally{
        syncBatchSelectionUI();
    }
});

$('language').value=localStorage.getItem('music-language')||'ko';
$('language').onchange=()=>localStorage.setItem('music-language',$('language').value);
$('lyrics-example').onclick=()=>{
    $('lyrics').value='[Verse]\n창가에 내려앉은 따스한 햇살\n잠들었던 마음이 천천히 깨어나\n\n[Chorus]\n오늘도 너와 함께 걸어가\n작은 꿈을 품고 노래해';
    $('language').value='ko';
    localStorage.setItem('music-language','ko');
};
const LYRIC_REQUEST_PROMPT=[
    "당신은 AI 음악 생성 모델 'ACE-Step' 전용 작사가이자 프롬프트 엔지니어입니다.",
    "",
    "아래 [필수 작성 규칙 - 반드시 준수할 것]과 사용자가 제공하는 [곡 기획 정보]를 바탕으로 ACE-Step에서 가사 누락과 발음 깨짐 없이 완벽하게 노래할 수 있는 '영문 스타일 프롬프트'와 '한국어 가사'를 작성해 주세요.",
    "",
    "# AceStep 가사 생성 가이드",
    "",
    "Caption(캡션)은 생성된 음악에 영향을 주는 가장 중요한 요소입니다.",
    "단순한 스타일 단어, 쉼표로 구분된 태그, 복잡한 자연어 설명 등 다양한 형식을 지원합니다.",
    "## 좋은 캡션을 쓰기 위한 5가지 방법:",
    "\t1\t무작위 주사위 — UI의 랜덤 버튼을 클릭하여 예제 캡션이 어떻게 작성되었는지 확인하세요. 이를 템플릿으로 사용할 수 있습니다.",
    "\t2\tFormat 자동 재작성 — 간단히 쓴 내용을 LLM이 자동으로 확장해 주는 format 기능을 활용하세요.",
    "\t3\tCoT 재작성 — LM이 초기화된 경우, Chain-of-Thought를 통해 캡션을 최적화하고 확장할 수 있습니다.",
    "\t4\t오디오에서 캡션 추출 — 입력 오디오를 캡션으로 변환하는 기능도 제공합니다. 완벽하진 않아도 시작점으로 충분합니다.",
    "\t5\tSimple Mode — 간단한 곡 설명만 입력하면 LM이 캡션, 가사, 메타데이터를 모두 자동으로 생성합니다.",
    "",
    "캡션 작성을 위한 차원들: 주장(Style), 감정(Emotion), 악기(Instruments), 음색 질감(Timbre Texture), 시대(Era), 프로덕션 스타일(Production Style), 보컬 특징(Vocal), 속도/리듬(Speed) 등을 조합하세요.",
    "## 실질적인 원칙:",
    "\t1\t구체적으로 쓰세요 — \"슬픈 노래\"보다는 \"피아노 발라드와 허스키한 여성 보컬\"이 낫습니다.",
    "\t2\t여러 차원을 조합하세요 — 스타일+감정+악기+질감을 조합하면 의도를 더 정확히 고착시킬 수 있습니다.",
    "\t3\t충돌하는 단어를 피하세요 — \"클래식 현악기\"와 \"하드코어 메탈\"을 동시에 원하면 결과가 모호해질 수 있습니다.",
    "",
    "## 가사(Lyrics)에 대하여: 시간적 시나리오",
    "캡션이 음악의 \"전체 초상화\"라면, **가사는 음악의 \"시간적 시나리오\"**입니다.",
    "\t•\t가사 텍스트 그 자체",
    "\t•\t구조 태그 ([Verse], [Chorus], [Bridge]...)",
    "\t•\t보컬 스타일 힌트 ([raspy vocal], [whispered]...)",
    "\t•\t악기 연주 구간 ([guitar solo], [drum break]...)",
    "\t•\t에너지 변화 ([building energy], [explosive drop]...)",
    "",
    "구조 태그가 핵심입니다. 각 섹션이 시작될 때 [Verse], [Chorus] 등의 태그를 사용하여 모델에게 현재 구간의 성격을 알려주세요. [Chorus - anthemic]과 같이 세부 묘사를 추가할 수도 있습니다.",
    "모델과의 일관성 유지: 캡션에서 \"피아노 발라드\"라고 했다면 가사 구간에서 [Guitar Solo - electric]과 같은 충돌하는 태그를 쓰지 않도록 주의하세요.",
    "",
    "# [필수 작성 규칙 - 반드시 준수할 것]",
    "1. **음절 수 엄격 제한 (가사 누락 방지)**",
    "   - 모든 가사는 **한 줄당 공백 제외 6~10음절(3~4어절)** 이내로 짧게 끊어 작성하세요. (절대 12음절을 넘기지 마세요.)",
    "   - 1절(Verse 1)과 2절(Verse 2), 각 후렴구(Chorus)의 대응하는 줄은 음절 수와 리듬감을 동일하게 맞추세요.",
    "",
    "2. **한국어 발음 최적화 (G2P 표기 적용)**",
    "   - ACE-Step이 발음을 흘리지 않도록 **겹받침, 거센 연음, 비음화 구간은 실제 소리 나는 발음대로** 적으세요.",
    "     (예: '빛나는' → '빈나는', '같이 걸을까' → '가치 걸을까', '꽃잎이' → '꼰니피', '닿을 듯' → '다을 듯')",
    "   - 영어 단어와 숫자는 절대 알파벳이나 아라비아 숫자로 쓰지 말고 **한글 발음**으로 표기하세요. (예: 'Love' → '러브', '24시간' → '스물네 시간')",
    "   - display_lyrics(화면 표시용 정자법 가사)와 phonetic_lyrics(ACE-Step 엔진 전달용 발음 가사)를 각각 생성하여 제공",
    "",
    "3. **구조 태그 및 호흡 기호 배치**",
    "   - 가사 최상단에 `[ko]` 태그를 명시하세요.",
    "   - `[Intro]`, `[Verse 1]`, `[Pre-Chorus]`, `[Chorus]`, `[Bridge]`, `[Outro]` 같은 곡 구조 태그를 단독 줄로 배치하고, 파트 사이에는 빈 줄을 한 줄씩 넣으세요.",
    "   - 보컬이 숨을 쉬어야 하는 짧은 휴지기에는 쉼표(`,`)를 찍고, 음을 길게 끌어야 하는 단어 끝에는 하이픈(`-`)을 붙이세요.",
    "",
    "4. **ACE-Step 영문 스타일 프롬프트 세팅**",
    "   - 가사 출력 전, 곡의 장르, 악기 구성, 분위기, 보컬 성별/음색, 정확한 템포(예: `110 BPM`)를 쉼표로 구분한 영문 태그 형태로 먼저 제시하세요.",
    "",
    "",
    "# [곡 기획 정보]",
    "- **주제 및 스토리**: (예: 퇴근길 밤거리를 걸으며 느끼는 위로와 여유)",
    "- **장르 및 분위기**: (예: 시티팝, 레트로, 몽환적인, 따뜻한)",
    "- **보컬 스타일**: (예: 부드러운 여성 보컬, 공기 반 소리 반)",
    "- **희망 템포(BPM) 및 곡 길이**: (예: 105 BPM, 약 2분 30초 분량)"
].join('\n');
const LYRIC_REQUEST_PROMPT_FLASH=[
    "당신은 AI 음악 생성 모델 'ACE-Music V1 Flash' 전용 전문 작사가이자 프롬프트 엔지니어입니다.",
    "아래 [필수 작성 규칙]과 제가 제공하는 [곡 기획 정보]를 바탕으로, ACE-Music V1 Flash에서 자연스러운 보컬과 풍부한 편곡으로 생성할 수 있는 '영문 스타일 프롬프트'와 '한국어 가사'를 작성해 주세요.",
    "",
    "# [필수 작성 규칙]",
    "1. **섹션 및 편곡 태그 활용**",
    "   - `[Intro - Soft Acoustic]`, `[Verse 1 - Warm Clear Vocal]`, `[Pre-Chorus - Building]`, `[Chorus - Full Band, Stacked Harmonies]`, `[Bridge - Emotional Swell]`, `[Outro - Gentle Fade Out]`, `[Instrumental]` 같은 영문 대괄호 편곡 태그를 단독 줄로 배치하고 파트 사이에 빈 줄을 한 줄씩 넣어주세요.",
    "   - 가사 최상단에 `[ko]` 태그는 붙이지 마세요.",
    "2. **자연스러운 한국어 가사**",
    "   - ACE-Music V1 Flash는 표준 한국어 맞춤법을 자연스럽게 소화합니다. 억지 발음 표기 없이 리듬감과 호흡이 자연스러운 표준 맞춤법 가사로 작성하세요.",
    "3. **ACE-Music V1 Flash 영문 스타일 프롬프트 세팅**",
    "   - 가사 출력 전, 장르, 따뜻하고 자연스러운 보컬 음색(예: `warm natural female vocals, smooth studio mix`), 악기 편성, 분위기, 정확한 템포(예: `105 BPM`), 조성(Key)을 자연스러운 영문 문장/태그로 먼저 제시하세요.",
    "",
    "",
    "# [곡 기획 정보]",
    "- **주제 및 스토리**: (예: 퇴근길 밤거리를 걸으며 느끼는 위로와 여유)",
    "- **장르 및 분위기**: (예: 시티팝, 어쿠스틱, 따뜻한, 편안한)",
    "- **보컬 스타일**: (예: 따뜻하고 담백한 여성 보컬)",
    "- **희망 템포(BPM) 및 곡 길이**: (예: 105 BPM, 약 2분 30초 분량)"
].join('\n');
$('copy-lyric-request').onclick=async()=>{
    const isFlash=$('chatgpt-lyrics-dialog')?.dataset.targetEngine==='ace-music-flash';
    const request=isFlash?LYRIC_REQUEST_PROMPT_FLASH:LYRIC_REQUEST_PROMPT;
    try{
        await navigator.clipboard.writeText(request);
        $('lyric-request-fallback').hidden=true;
        $('lyric-tools-status').textContent=isFlash
            ?'ACE-Music V1 Flash용 요청문을 복사했습니다. 위 AI 도구를 열어 붙여넣으세요.'
            :'ACE-Step용 요청문을 복사했습니다. 위 AI 도구를 열어 붙여넣으세요.';
    }catch{
        const field=$('lyric-request-fallback');field.value=request;field.hidden=false;field.focus();field.select();
        $('lyric-tools-status').textContent='아래 요청문을 선택해 복사한 뒤 AI 도구에 붙여넣으세요.';
    }
};

// Native dialogs trap keyboard focus and return it to the opening control.
function bindModal(dialogId,openerId,closeIds,onOpen=()=>{}){
    const dialog=$(dialogId),opener=$(openerId);
    opener.onclick=()=>{onOpen();dialog.showModal();};
    closeIds.forEach(id=>$(id).onclick=()=>dialog.close());
    const isOutside=e=>{
        if(e.target!==dialog||(e.clientX===0&&e.clientY===0))return false;
        const box=dialog.getBoundingClientRect();
        return e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom;
    };
    let downOnBackdrop=false;
    dialog.addEventListener('mousedown',event=>{downOnBackdrop=isOutside(event);});
    dialog.addEventListener('click',event=>{
        if(downOnBackdrop&&isOutside(event))dialog.close();
        downOnBackdrop=false;
    });
    dialog.addEventListener('close',()=>opener.focus({preventScroll:true}));
}
bindModal('sponsor-dialog','open-sponsor',['close-sponsor'],()=>{$('sponsor-status').textContent='';});
bindModal('privacy-dialog','open-privacy',['close-privacy','confirm-privacy']);
bindModal('license-dialog','open-license',['close-license']);
bindModal('prompt-help-dialog','open-prompt-help',['close-prompt-help','confirm-prompt-help']);
bindModal('lyric-guide-dialog','open-lyric-guide',['close-lyric-guide','confirm-lyric-guide']);

$('copy-lyrics').onclick=async()=>{
    const text=$('lyrics').value.trim();
    const btn=$('copy-lyrics');
    if(!text){
        $('lyric-tools-status').className='api-key-status error';
        $('lyric-tools-status').textContent='복사할 가사가 비어 있습니다.';
        return;
    }
    try{
        await navigator.clipboard.writeText($('lyrics').value);
        $('lyric-tools-status').className='api-key-status success';
        $('lyric-tools-status').textContent='가사를 클립보드에 복사했습니다.';
        const origHTML=btn.innerHTML;
        btn.innerHTML=window.StudioIcons('check')+'<span>복사됨!</span>';
        setTimeout(()=>{btn.innerHTML=origHTML;},2000);
    }catch(e){
        $('lyric-tools-status').className='api-key-status error';
        $('lyric-tools-status').textContent='가사 복사 실패: '+e.message;
    }
};

let currentGeneratedLyrics={title:'',stylePrompt:'',g2pLyrics:'',standardLyrics:'',summary:''};
let activePreviewTab='standard';

function setPreviewTab(type){
    activePreviewTab=type==='g2p'?'g2p':'standard';
    const isStandard=activePreviewTab==='standard';
    $('tab-preview-standard').classList.toggle('active',isStandard);
    $('tab-preview-g2p').classList.toggle('active',!isStandard);
    $('lyric-gen-result-lyrics').value=isStandard?(currentGeneratedLyrics.standardLyrics||''):(currentGeneratedLyrics.g2pLyrics||'');
}

$('tab-preview-standard').onclick=()=>setPreviewTab('standard');
$('tab-preview-g2p').onclick=()=>setPreviewTab('g2p');

$('btn-copy-preview-lyrics').onclick=async()=>{
    const text=$('lyric-gen-result-lyrics').value.trim();
    const btn=$('btn-copy-preview-lyrics');
    if(!text)return;
    try{
        await navigator.clipboard.writeText($('lyric-gen-result-lyrics').value);
        const orig=btn.innerHTML;
        btn.innerHTML=window.StudioIcons('check')+'<span>복사됨!</span>';
        setTimeout(()=>{btn.innerHTML=orig;},2000);
    }catch(e){}
};

function updateExaoneKeyUi(isEditing=false){
    const key=(state?.settings?.exaoneApiKey||'').trim();
    if(key){
        $('exaone-key-summary').hidden=false;
        const masked=key.length>8?(key.slice(0,4)+'••••'+key.slice(-4)):key;
        $('exaone-key-summary-text').textContent=`EXAONE API 키 등록됨 (${masked})`;
        $('exaone-api-key').value=key;
        $('exaone-key-edit-panel').hidden=!isEditing;
        $('toggle-exaone-key-box').textContent=isEditing?'관리 닫기':'API 키 관리';
        if(!isEditing){
            $('exaone-key-status').textContent='';
            $('exaone-key-status').className='api-key-status';
        }
    }else{
        $('exaone-key-summary').hidden=true;
        $('exaone-api-key').value='';
        $('exaone-key-edit-panel').hidden=false;
        $('exaone-key-status').className='api-key-status';
        $('exaone-key-status').textContent='가사를 자동 생성하려면 K-EXAONE API 키를 먼저 입력하고 저장해 주세요.';
    }
}

$('toggle-exaone-key-box').onclick=()=>{
    const currentlyHidden=$('exaone-key-edit-panel').hidden;
    updateExaoneKeyUi(currentlyHidden);
};

function updateLyricPromptPlaceholder(){
    if(!$('lyric-gen-prompt')||!$('lyric-gen-lang'))return;
    const isEn=$('lyric-gen-lang').value==='en';
    $('lyric-gen-prompt').placeholder=isEn
        ?'예: A nostalgic late-night drive under neon city lights (한글로 "비 오는 밤 따뜻한 위로의 노래"처럼 적어도 영어 가사로 생성됩니다)'
        :'예: 늦은 밤 비 내리는 버스 정류장, 따뜻한 캔커피를 쥐고 하루의 피로를 털어내는 위로의 노래';
}
if($('lyric-gen-lang')){
    $('lyric-gen-lang').onchange=()=>{
        try{localStorage.setItem('lyric-gen-lang',$('lyric-gen-lang').value);}catch(e){}
        updateLyricPromptPlaceholder();
    };
}
const lyricCustomOptions=[
    {selectId:'lyric-gen-genre',inputId:'lyric-gen-genre-custom',fallback:'선택안함(AI추천)'},
    {selectId:'lyric-gen-mood',inputId:'lyric-gen-mood-custom',fallback:'선택안함(AI추천)'},
    {selectId:'lyric-gen-voice',inputId:'lyric-gen-voice-custom',fallback:'청아한 여성'},
    {selectId:'lyric-gen-tempo',inputId:'lyric-gen-tempo-custom',fallback:'선택안함(AI추천)'}
];
const getLyricOptionValue=(selectId,inputId,fallback)=>{
    const sel=$(selectId);
    if(!sel)return '';
    if(sel.value==='__custom__'){
        const inp=$(inputId);
        return(inp&&inp.value.trim())?inp.value.trim():fallback;
    }
    return sel.value;
};

let lyricGenTarget='song';
let lyricGenOpener=$('open-lyric-generator');

function prepareLyricGeneratorDialog(target,opener){
    lyricGenTarget=target||'song';
    if(opener)lyricGenOpener=opener;
    const descEl=$('lyric-gen-desc');
    if(descEl){
        descEl.textContent=lyricGenTarget==='song-flash'
            ?'LG K-EXAONE 2.5가 ACE-Music V1 Flash 엔진에 맞춘 자연스러운 가사, 편곡 태그 및 스타일 프롬프트를 생성합니다. (API 서버가 혼잡할 경우 ChatGPT 등 외부 서비스의 활용을 권장합니다)'
            :'LG K-EXAONE 2.5가 ACE-Step 노래 엔진에 맞춘 한 줄 6~10음절, 소리 나는 대로 적는 발음 가사(G2P) 또는 표준 정음 가사를 생성합니다. (API 서버가 혼잡할 경우 ChatGPT 등 외부 서비스의 활용을 권장합니다)';
    }
    updateExaoneKeyUi(false);
    const langSource=lyricGenTarget==='song-flash'?$('flash-language'):$('language');
    if($('lyric-gen-lang')&&langSource){
        const currentMusicLang=langSource.value==='en'?'en':'ko';
        let savedLang=null;
        try{savedLang=localStorage.getItem('lyric-gen-lang');}catch(e){}
        $('lyric-gen-lang').value=(savedLang||currentMusicLang)==='en'?'en':'ko';
    }
    updateLyricPromptPlaceholder();
    lyricCustomOptions.forEach(({selectId,inputId})=>{
        const sel=$(selectId);
        const inp=$(inputId);
        if(sel&&inp){
            inp.hidden=sel.value!=='__custom__';
        }
    });
    $('submit-lyric-gen').classList.remove('is-loading');
    $('submit-lyric-gen').disabled=false;
    $('submit-lyric-gen').innerHTML=window.StudioIcons('sparkles')+' <span>가사 및 스타일 생성하기</span>';
    $('lyric-gen-status').textContent='';
    $('lyric-gen-status').className='';
    if($('exaone-conn-status')){$('exaone-conn-status').textContent='';$('exaone-conn-status').className='api-key-status';}
}

async function runExaoneConnectionCheck(triggerBtn){
    const statusEl=$('exaone-conn-status')||$('exaone-key-status');
    const typedKey=($('exaone-api-key')?.value||'').trim();
    const btns=[$('check-exaone-connection'),$('check-exaone-connection-edit')].filter(Boolean);
    btns.forEach(b=>{b.disabled=true;});
    if(statusEl){
        statusEl.className='api-key-status';
        statusEl.textContent='K-EXAONE API 서버 연결 상태를 확인하고 있습니다…';
    }
    try{
        const res=await api('/api/exaone/check',{apiKey:typedKey});
        if(statusEl){
            statusEl.className=res.ok?'api-key-status success':'api-key-status error';
            statusEl.textContent=res.message||(res.ok?'연결이 정상입니다.':'연결 확인에 실패했습니다.');
        }
    }catch(error){
        if(statusEl){
            statusEl.className='api-key-status error';
            statusEl.textContent=error.message||'연결 확인 중 오류가 발생했습니다.';
        }
    }finally{
        btns.forEach(b=>{b.disabled=false;});
    }
}
$('check-exaone-connection')?.addEventListener('click',e=>runExaoneConnectionCheck(e.currentTarget));
$('check-exaone-connection-edit')?.addEventListener('click',e=>runExaoneConnectionCheck(e.currentTarget));

{
    const dialog=$('lyric-generator-dialog');
    const isOutside=e=>{
        if(e.target!==dialog||(e.clientX===0&&e.clientY===0))return false;
        const box=dialog.getBoundingClientRect();
        return e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom;
    };
    let downOnBackdrop=false;
    dialog.addEventListener('mousedown',event=>{downOnBackdrop=isOutside(event);});
    dialog.addEventListener('click',event=>{
        if(downOnBackdrop&&isOutside(event))dialog.close();
        downOnBackdrop=false;
    });
    dialog.addEventListener('close',()=>lyricGenOpener?.focus({preventScroll:true}));
    ['close-lyric-gen','close-lyric-gen-after'].forEach(id=>$(id).onclick=()=>dialog.close());
    $('open-lyric-generator').onclick=()=>{prepareLyricGeneratorDialog('song',$('open-lyric-generator'));dialog.showModal();};
    if($('open-flash-lyric-generator')){
        $('open-flash-lyric-generator').onclick=()=>{prepareLyricGeneratorDialog('song-flash',$('open-flash-lyric-generator'));dialog.showModal();};
    }
}

lyricCustomOptions.forEach(({selectId,inputId})=>{
    const sel=$(selectId);
    const inp=$(inputId);
    if(sel&&inp){
        sel.addEventListener('change',()=>{
            const isCustom=sel.value==='__custom__';
            inp.hidden=!isCustom;
            if(isCustom)inp.focus();
        });
    }
});
$('save-exaone-key').onclick=async()=>{
    const key=$('exaone-api-key').value.trim();
    const status=$('exaone-key-status');
    const button=$('save-exaone-key');
    if(!key){status.className='api-key-status error';status.textContent='API 키를 입력해 주세요.';return;}
    button.disabled=true;status.className='api-key-status';
    status.innerHTML=window.StudioIcons('spinner','ui-icon-spin')+' API 키 연결 확인 중…';
    try{
        await api('/api/lyrics/test',{apiKey:key});
        const current=state?.settings?{...state.settings}:{policy:'auto',mode:'song'};
        current.exaoneApiKey=key;
        const res=await api('/api/settings',current);
        if(state)state.settings=res.settings;
        status.className='api-key-status success';status.textContent='API 키가 확인되었으며 안전하게 저장되었습니다.';
        setTimeout(()=>{updateExaoneKeyUi(false);},700);
    }catch(e){status.className='api-key-status error';status.textContent=e.message;}
    finally{button.disabled=false;}
};
$('delete-exaone-key').onclick=async()=>{
    const status=$('exaone-key-status');
    const button=$('delete-exaone-key');
    button.disabled=true;
    try{
        const current=state?.settings?{...state.settings}:{policy:'auto',mode:'song'};
        current.exaoneApiKey='';
        const res=await api('/api/settings',current);
        if(state)state.settings=res.settings;
        $('exaone-api-key').value='';
        updateExaoneKeyUi(true);
        status.className='api-key-status success';
        status.textContent='등록된 API 키가 삭제되었습니다.';
    }catch(e){status.className='api-key-status error';status.textContent='삭제 실패: '+e.message;}
    finally{button.disabled=false;}
};
if($('lyric-gen-timeout')){
    $('lyric-gen-timeout').onchange=async()=>{
        const timeoutVal=parseInt($('lyric-gen-timeout').value,10);
        const current=state?.settings?{...state.settings}:{policy:'auto',mode:'song'};
        current.exaoneTimeout=isNaN(timeoutVal)?600:timeoutVal;
        try{
            const res=await api('/api/settings',current);
            if(state)state.settings=res.settings;
        }catch(e){console.error('Failed to save exaoneTimeout',e);}
    };
}
$('submit-lyric-gen').onclick=async()=>{
    const prompt=$('lyric-gen-prompt').value.trim();
    const status=$('lyric-gen-status');
    const button=$('submit-lyric-gen');
    const apiKey=$('exaone-api-key').value.trim()||state?.settings?.exaoneApiKey;
    if(!apiKey){
        updateExaoneKeyUi(true);
        status.className='api-key-status error';status.textContent='위 입력창에 EXAONE API 키를 먼저 입력하고 저장해 주세요.';
        $('exaone-api-key').focus();return;
    }
    if(!prompt){
        status.className='api-key-status error';status.textContent='곡 주제나 이야기를 입력해 주세요.';
        $('lyric-gen-prompt').focus();return;
    }
    const langSelect=$('lyric-gen-lang');
    const lang=(langSelect?langSelect.value:'ko')==='en'?'en':'ko';
    const isEn=(lang==='en');
    const langStr=isEn?'영문':'한국어';
    const timeoutSelect=$('lyric-gen-timeout');
    const parsedTimeout=timeoutSelect?parseInt(timeoutSelect.value,10):600;
    const timeoutVal=isNaN(parsedTimeout)?600:parsedTimeout;
    button.disabled=true;
    button.classList.add('is-loading');
    status.className='';
    status.textContent='';
    let elapsed=0;
    const updateProgress=()=>{
        const limitStr=timeoutVal===0?'대기 제한 없음':`최대 ${timeoutVal}초 대기`;
        button.innerHTML=window.StudioIcons('spinner','ui-icon-spin')+` <span>K-EXAONE 2.5가 ${langStr} 가사를 생성하고 있습니다… (${formatDuration(elapsed)} 경과 · ${limitStr})</span>`;
    };
    updateProgress();
    const timer=setInterval(()=>{elapsed++;updateProgress();},1000);
    try{
        const resp=await api('/api/lyrics/generate',{
            prompt:prompt,
            genre:getLyricOptionValue('lyric-gen-genre','lyric-gen-genre-custom','선택안함(AI추천)'),
            mood:getLyricOptionValue('lyric-gen-mood','lyric-gen-mood-custom','선택안함(AI추천)'),
            voice:getLyricOptionValue('lyric-gen-voice','lyric-gen-voice-custom','청아한 여성'),
            tempo:getLyricOptionValue('lyric-gen-tempo','lyric-gen-tempo-custom','선택안함(AI추천)'),
            language:lang,
            targetEngine:lyricGenTarget==='song-flash'?'ace-music-flash':'ace-step',
            apiKey:apiKey,
            timeout:timeoutVal
        });
        const data=resp.data;
        const engineName=lyricGenTarget==='song-flash'?'ACE-Music V1 Flash':'ACE-Step';
        currentGeneratedLyrics={
            title:data.title||'',
            stylePrompt:data.stylePrompt||'',
            g2pLyrics:data.lyrics||'',
            standardLyrics:data.standardLyrics||data.displayLyrics||data.lyrics||'',
            summary:data.summary||(isEn?`${engineName} 맞춤 영문 가사 완성`:`${engineName} 맞춤 가사 완성`),
            language:data.language||lang
        };
        $('lyric-gen-result').hidden=false;
        $('lyric-gen-result-title').value=currentGeneratedLyrics.title;
        $('lyric-gen-result-style').value=currentGeneratedLyrics.stylePrompt;
        $('lyric-gen-result-summary').textContent=currentGeneratedLyrics.summary;

        if(isEn){
            $('tab-preview-standard').textContent='영문 표준 가사';
            $('tab-preview-g2p').textContent='보컬 엔진 가사 ([en])';
        }else{
            $('tab-preview-standard').textContent='정음 가사 (표준 맞춤법)';
            $('tab-preview-g2p').textContent='G2P 발음 표기 (소리 나는 대로)';
        }

        setPreviewTab('standard');

        status.className='api-key-status success';
        status.textContent=`${langStr} 가사와 스타일 생성이 완료되었습니다 (${elapsed}초 소요). 아래 미리보기를 확인하고 적용하세요.`;
    }catch(e){
        status.className='api-key-status error';
        status.textContent=e.message;
    }finally{
        clearInterval(timer);
        button.classList.remove('is-loading');
        button.disabled=false;
        button.innerHTML=window.StudioIcons('sparkles')+' <span>가사 및 스타일 생성하기</span>';
    }
};
$('apply-lyric-gen').onclick=()=>{
    const title=$('lyric-gen-result-title').value.trim();
    const style=$('lyric-gen-result-style').value.trim();
    const isG2P=(activePreviewTab==='g2p');
    const chosenLyrics=isG2P?currentGeneratedLyrics.g2pLyrics:currentGeneratedLyrics.standardLyrics;
    const genLang=currentGeneratedLyrics.language||'ko';

    if(lyricGenTarget==='song-flash'){
        const instEl=$('flash-instrumental');
        if(instEl&&instEl.checked){
            instEl.checked=false;
            instEl.dispatchEvent(new Event('change'));
        }
        if(title&&$('flash-title')&&!$('flash-title').value){$('flash-title').value=title;}
        if(chosenLyrics&&$('flash-lyrics')){$('flash-lyrics').value=chosenLyrics;}
        if(style&&$('flash-prompt')){
            $('flash-prompt').value=style;
            $('flash-prompt').dispatchEvent(new Event('input'));
        }
        if($('flash-language')){$('flash-language').value=genLang;}
        $('lyric-generator-dialog').close();
        if($('flash-message')){
            $('flash-message').textContent=genLang==='en'
                ?'영문 곡 제목/가사와 스타일 프롬프트가 Flash 작업창에 적용되었습니다.'
                :(isG2P
                    ?'G2P 발음 가사와 스타일 프롬프트가 Flash 작업창에 적용되었습니다.'
                    :'정음(표준 맞춤법) 가사와 스타일 프롬프트가 Flash 작업창에 적용되었습니다.');
        }
        return;
    }

    switchComposerMode('song',false);
    if(title&&!$('track-title').value){$('track-title').value=title;}
    if(chosenLyrics){$('lyrics').value=chosenLyrics;}
    if(style){$('prompt').value=style;updatePromptCount();}
    if($('language')){
        $('language').value=genLang;
        try{localStorage.setItem('music-language',genLang);}catch(e){}
    }
    render();
    $('lyric-generator-dialog').close();

    $('lyric-tools-status').className='api-key-status success';
    if(genLang==='en'){
        $('lyric-tools-status').textContent='영문 곡 제목/가사와 음악 설명이 작업창에 적용되었습니다. (보컬 언어: 영어)';
    }else if(isG2P){
        $('lyric-tools-status').textContent='G2P 발음 가사와 음악 설명이 작업창에 적용되었습니다. (보컬 언어: 한국어)';
    }else{
        $('lyric-tools-status').textContent='정음(표준 맞춤법) 가사와 음악 설명이 작업창에 적용되었습니다. (보컬 언어: 한국어)';
    }
};
$('paypal-sponsor').onclick=async()=>{
    const button=$('paypal-sponsor'),status=$('sponsor-status');
    button.disabled=true;status.textContent='기본 웹브라우저를 열고 있습니다…';
    try{await api('/api/sponsor/paypal',{});status.textContent='기본 웹브라우저에서 PayPal 후원 페이지를 열었습니다.';}
    catch(error){status.textContent=error.message;}
    finally{button.disabled=false;}
};

for(const [id,instrumental] of [['song-type-vocal',false],['song-type-instrumental',true]]){
    $(id).onclick=()=>{switchComposerMode('song',instrumental);dirty=true;selectResultTab('song',instrumental?'instrumental':'vocal');render();jobs();};
}

let trashItems=[],trashBusy=false,trashLoading=false;
const trashKinds={bgm:'배경음악',song:'노래',instrumental:'연주곡',sfx:'효과음',unknown:'분류 미확인'};
function visibleTrashItems(){const kind=$('trash-kind').value;return trashItems.filter(item=>kind==='all'||item.kind===kind);}
function renderTrash(){
    const items=visibleTrashItems(),list=$('trash-items');list.replaceChildren();
    for(const item of items){
        const row=document.createElement('li'),title=document.createElement('span'),meta=document.createElement('span');
        title.className='trash-item-title';title.textContent=item.title;
        meta.className='trash-item-meta';meta.textContent=(trashKinds[item.kind]||'분류 미확인')+' · 삭제 '+new Date(item.deletedAt*1000).toLocaleString('ko-KR')+' · '+(item.bytes/1024/1024).toFixed(1)+' MB';
        row.append(title,meta);list.append(row);
    }
    $('trash-summary').textContent=trashLoading?'휴지통을 불러오고 있습니다…':items.length+'개 · '+(items.reduce((sum,item)=>sum+item.bytes,0)/1024/1024).toFixed(1)+' MB'+(items.length?'':' · 휴지통이 비어 있습니다.');
    for(const id of ['empty-trash-top','empty-trash']){
        $(id).disabled=trashBusy||trashLoading||!items.length;
        $(id).textContent=trashBusy?'휴지통을 비우고 있습니다…':'이 목록의 휴지통 비우기';
    }
    $('trash-kind').disabled=trashBusy||trashLoading;
    $('close-trash').disabled=trashBusy;
}
async function loadTrash(){
    trashLoading=true;renderTrash();
    try{const data=await api('/api/trash');trashItems=data.items;}
    catch(error){trashItems=[];$('trash-status').textContent=error.message;}
    finally{trashLoading=false;renderTrash();}
}
$('open-trash').innerHTML=window.StudioIcons('trash')+' <span>휴지통</span>';
$('trash-title').innerHTML=window.StudioIcons('trash')+' <span>휴지통</span>';
$('open-trash').onclick=async()=>{
    $('trash-kind').value=resultMode==='song'?songResultType==='instrumental'?'instrumental':'song':resultMode;
    $('trash-status').textContent='';trashItems=[];$('trash-dialog').showModal();await loadTrash();
};
$('close-trash').onclick=()=>$('trash-dialog').close();
$('trash-dialog').addEventListener('cancel',event=>{if(trashBusy)event.preventDefault();});
$('trash-dialog').addEventListener('close',()=>$('open-trash').focus({preventScroll:true}));
$('trash-kind').onchange=()=>{$('trash-status').textContent='';renderTrash();};
$('empty-trash').onclick=async()=>{
    const items=visibleTrashItems();
    if(trashBusy||trashLoading||!items.length)return;
    const label=$('trash-kind').selectedOptions[0].textContent;
    if(!confirm(`${label} 휴지통의 ${items.length}개 항목을 영구 삭제하시겠습니까?\n음원과 생성 기록이 완전히 삭제되며 복구할 수 없습니다.`))return;
    trashBusy=true;$('trash-status').textContent='';renderTrash();
    try{
        const result=await api('/api/trash/empty',{ids:items.map(item=>item.id)});
        $('trash-status').textContent=result.count+'개 항목을 영구 삭제했습니다.'+(result.errors?.length?' '+result.errors.length+'개 항목은 삭제하지 못했습니다. 파일 접근 권한을 확인하세요.':'');
        await loadTrash();
    }catch(error){$('trash-status').textContent=error.message;await loadTrash();}
    finally{trashBusy=false;renderTrash();}
};

$('empty-trash-top').onclick=()=>$('empty-trash').onclick();

let referenceAudios=[];
const REFERENCE_AUDIO_SLOTS=[
    {selectId:'reference-audio-select',previewId:'reference-audio-preview',deleteId:'reference-audio-delete-btn',storageKey:'music-reference-audio-id'},
    {selectId:'reference-audio-select-2',previewId:'reference-audio-preview-2',deleteId:'reference-audio-delete-btn-2',storageKey:'music-reference-audio-id-2'},
];
function formatBytes(bytes){
    if(!Number.isFinite(bytes)||bytes<=0)return '';
    if(bytes<1024*1024)return Math.max(1,Math.round(bytes/1024))+'KB';
    return (bytes/(1024*1024)).toFixed(1)+'MB';
}
function renderReferenceAudioSlot(slot){
    const select=$(slot.selectId);
    const preview=$(slot.previewId);
    const delBtn=$(slot.deleteId);
    if(!select)return;
    const savedId=select.value||localStorage.getItem(slot.storageKey)||'';
    select.innerHTML='<option value="">사용 안 함 (기본)</option>'+referenceAudios.map(item=>{
        const size=formatBytes(item.size);
        return `<option value="${escapeHTML(item.id)}">${escapeHTML(item.name)}${size?' ('+size+')':''}</option>`;
    }).join('');
    const matched=referenceAudios.find(item=>item.id===savedId);
    select.value=matched?matched.id:'';
    if(matched){
        localStorage.setItem(slot.storageKey,matched.id);
        preview.src=matched.audioUrl;
        preview.hidden=false;
        delBtn.hidden=false;
    }else{
        localStorage.removeItem(slot.storageKey);
        preview.pause();
        preview.removeAttribute('src');
        preview.hidden=true;
        delBtn.hidden=true;
    }
}
function renderReferenceAudioControls(){
    for(const slot of REFERENCE_AUDIO_SLOTS)renderReferenceAudioSlot(slot);
}
async function refreshReferenceAudios(){
    if(!$('reference-audio-select'))return;
    try{
        const data=await api('/api/reference-audio');
        referenceAudios=Array.isArray(data.items)?data.items:[];
        renderReferenceAudioControls();
    }catch(error){
        if($('reference-audio-status'))$('reference-audio-status').textContent=error.message;
    }
}
let uploadTargetSlot=0;
if($('reference-audio-file')){
    if($('reference-audio-upload-btn'))$('reference-audio-upload-btn').onclick=()=>{uploadTargetSlot=0;$('reference-audio-file').click();};
    if($('reference-audio-upload-btn-2'))$('reference-audio-upload-btn-2').onclick=()=>{uploadTargetSlot=1;$('reference-audio-file').click();};
    $('reference-audio-file').onchange=async event=>{
        const file=event.target.files?.[0];
        event.target.value='';
        if(!file)return;
        const targetSlot=REFERENCE_AUDIO_SLOTS[uploadTargetSlot]||REFERENCE_AUDIO_SLOTS[0];
        if($(targetSlot.selectId)?.value){
            const ok=confirm(`보컬 음성 ${uploadTargetSlot+1}에 이미 음성이 등록되어 있습니다. 새 음성으로 변경하시겠습니까?`);
            if(!ok)return;
        }
        const status=$('reference-audio-status');
        if($('reference-audio-upload-btn'))$('reference-audio-upload-btn').disabled=true;
        if($('reference-audio-upload-btn-2'))$('reference-audio-upload-btn-2').disabled=true;
        status.textContent='보컬 음성을 등록하고 있습니다…';
        try{
            const res=await fetch('/api/reference-audio',{
                method:'POST',
                headers:{'X-File-Name':encodeURIComponent(file.name)},
                body:file
            });
            const data=await res.json();
            if(!res.ok)throw Error(data.error||'보컬 음성 등록에 실패했습니다.');
            localStorage.setItem(targetSlot.storageKey,data.item.id);
            await refreshReferenceAudios();
            $(targetSlot.selectId).value=data.item.id;
            renderReferenceAudioControls();
            status.textContent=`'${data.item.name}'을(를) 보컬 음성 ${uploadTargetSlot+1}(으)로 등록했습니다.`;
        }catch(error){
            status.textContent=error.message;
        }finally{
            if($('reference-audio-upload-btn'))$('reference-audio-upload-btn').disabled=false;
            if($('reference-audio-upload-btn-2'))$('reference-audio-upload-btn-2').disabled=false;
        }
    };
}
for(const slot of REFERENCE_AUDIO_SLOTS){
    const select=$(slot.selectId);
    const delBtn=$(slot.deleteId);
    if(select){
        select.onchange=()=>{
            const id=select.value;
            if(id)localStorage.setItem(slot.storageKey,id);
            else localStorage.removeItem(slot.storageKey);
            if($('reference-audio-status'))$('reference-audio-status').textContent='';
            renderReferenceAudioControls();
        };
    }
    if(delBtn){
        delBtn.onclick=async()=>{
            const id=$(slot.selectId)?.value;
            if(!id)return;
            const item=referenceAudios.find(entry=>entry.id===id);
            if(!confirm(`보컬 음성 '${item?item.name:id}'을(를) 삭제하시겠습니까?`))return;
            delBtn.disabled=true;
            try{
                await api('/api/reference-audio/delete',{id});
                for(const s of REFERENCE_AUDIO_SLOTS){
                    if(localStorage.getItem(s.storageKey)===id)localStorage.removeItem(s.storageKey);
                    if($(s.selectId)?.value===id)$(s.selectId).value='';
                }
                await refreshReferenceAudios();
                if($('reference-audio-status'))$('reference-audio-status').textContent='보컬 음성을 삭제했습니다.';
            }catch(error){
                if($('reference-audio-status'))$('reference-audio-status').textContent=error.message;
            }finally{
                delBtn.disabled=false;
            }
        };
    }
}
window.addEventListener('sorisoop:referenceadded',async event=>{
    const item=event.detail?.item;
    if(!item?.id)return;
    const idx=Number.isInteger(event.detail?.slotIndex)?event.detail.slotIndex:0;
    const targetSlot=REFERENCE_AUDIO_SLOTS[idx]||REFERENCE_AUDIO_SLOTS[0];
    localStorage.setItem(targetSlot.storageKey,item.id);
    await refreshReferenceAudios();
    if($(targetSlot.selectId))$(targetSlot.selectId).value=item.id;
    renderReferenceAudioControls();
    if($('reference-audio-status'))$('reference-audio-status').textContent=`'${item.name}'을(를) 보컬 음성 ${idx+1}(으)로 등록했습니다.`;
});
refreshReferenceAudios();
window.StudioAppContext={
    getContext:()=>({
        state,
        jobs:jobHistory,
        backend:$('backend')?.value||'cpu',
        peakDb:Number($('peak-db')?.value??-8),
        songExpert:window.ExpertSettings?.value?.(),
        referenceAudios,
        refreshJobs:jobs
    })
};
