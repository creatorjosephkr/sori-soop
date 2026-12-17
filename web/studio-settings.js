/* Sori-Soop Settings dialog: model folder, model install/delete manager, and update check. */
(()=>{
    const $=id=>document.getElementById(id);
    const dialog=$('app-settings-dialog');
    const opener=$('open-app-settings');
    if(!dialog||!opener)return;

    let previousFocus=null;
    let currentData=null;
    let busy=false;
    let updateBusy=false;
    const TABS=['folder','models','updates'];
    let activeTab='folder';

    function selectTab(nextTab){
        if(!TABS.includes(nextTab))nextTab='folder';
        activeTab=nextTab;
        for(const key of TABS){
            const tab=$('settings-tab-'+key);
            const panel=$('settings-panel-'+key);
            const selected=key===activeTab;
            if(tab){
                tab.classList.toggle('selected',selected);
                tab.setAttribute('aria-selected',String(selected));
                tab.tabIndex=selected?0:-1;
            }
            if(panel)panel.hidden=!selected;
        }
    }

    for(const key of TABS){
        const tab=$('settings-tab-'+key);
        if(!tab)continue;
        tab.addEventListener('click',()=>selectTab(key));
        tab.addEventListener('keydown',event=>{
            if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
            event.preventDefault();
            const idx=TABS.indexOf(activeTab);
            const target=event.key==='Home'?TABS[0]:event.key==='End'?TABS[TABS.length-1]:TABS[(idx+(event.key==='ArrowRight'?1:TABS.length-1))%TABS.length];
            selectTab(target);
            $('settings-tab-'+target)?.focus();
        });
    }
    selectTab(activeTab);

    function formatBytes(bytes){
        if(!Number.isFinite(bytes)||bytes<=0)return '';
        if(bytes>=1024**3)return (bytes/1024**3).toFixed(2)+' GB';
        if(bytes>=1024**2)return (bytes/1024**2).toFixed(1)+' MB';
        return Math.max(1,Math.round(bytes/1024))+' KB';
    }

    function escapeText(value){
        return String(value??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
    }

    async function requestJson(url,body){
        const opts=body!==undefined
            ?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}
            :{method:'GET'};
        const res=await fetch(url,opts);
        const data=await res.json().catch(()=>({}));
        if(!res.ok)throw new Error(data.error||'요청을 처리하지 못했습니다.');
        return data;
    }

    function render(data){
        currentData=data;
        const folderInput=$('settings-model-folder-input');
        const folderMeta=$('settings-folder-meta');
        const resetBtn=$('settings-reset-folder');
        const deleteFolderBtn=$('settings-delete-folder');
        const saveBtn=$('settings-save-folder');
        const browseBtn=$('settings-browse-folder');
        const cancelSetupBtn=$('settings-cancel-setup');
        const versionEl=$('settings-current-version');
        const listEl=$('settings-model-list');
        const setupRunning=Boolean(window.StudioSetup?.active);
        const driveUnavailable=Boolean(data.driveUnavailable);
        const isBusy=Boolean(data.busy||busy||setupRunning);

        if(folderInput&&document.activeElement!==folderInput){
            folderInput.value=data.engineRoot||'';
        }
        if(folderMeta){
            const freeText=Number.isFinite(data.freeBytes)?`여유 공간 ${(data.freeBytes/1024**3).toFixed(1)} GB`:'여유 공간 확인 불가';
            const modeText=data.isCustomEngineRoot?'사용자 지정 경로':'기본 경로';
            folderMeta.textContent=driveUnavailable?`${modeText} · 외장 저장장치 연결 안 됨`:`${modeText} · ${freeText}`;
        }
        if(resetBtn)resetBtn.disabled=isBusy||!data.isCustomEngineRoot;
        if(deleteFolderBtn)deleteFolderBtn.disabled=isBusy||driveUnavailable;
        if(saveBtn)saveBtn.disabled=isBusy;
        if(browseBtn)browseBtn.disabled=isBusy;
        if(cancelSetupBtn){cancelSetupBtn.hidden=!setupRunning;cancelSetupBtn.disabled=!setupRunning;}
        if(versionEl&&data.currentVersion)versionEl.textContent='v'+data.currentVersion;

        if(!listEl)return;
        const installedMap=Object.fromEntries((data.models||[]).map(m=>[m.id,Boolean(m.installed)]));
        listEl.innerHTML=(data.models||[]).map(item=>{
            const installed=Boolean(item.installed);
            const partial=!installed&&Boolean(item.partial);
            const sizeLabel=(installed||partial)&&item.sizeBytes>0?formatBytes(item.sizeBytes):item.sizeHint;
            const reqMissing=Boolean(item.requires&&!installedMap[item.requires]);
            const statusClass=installed?'is-installed':(partial?'is-partial':'is-missing');
            const statusText=installed?'설치됨':(partial?'미완료':'미설치');
            const deleteBtn=`<button type="button" class="settings-model-btn is-delete" data-model-action="delete" data-model-id="${escapeText(item.id)}" data-model-name="${escapeText(item.name)}" data-partial="${partial?'1':'0'}"${isBusy?' disabled':''}>${partial?'잔여 삭제':'삭제'}</button>`;
            const reinstallBtn=`<button type="button" class="settings-model-btn is-reinstall" data-model-action="reinstall" data-model-id="${escapeText(item.id)}" data-model-name="${escapeText(item.name)}" data-installer-type="${escapeText(item.installerType||'setup')}" data-tts-mode="${escapeText(item.ttsMode||'')}"${(isBusy||driveUnavailable||reqMissing)?' disabled':''}${reqMissing?' title="기본 모델을 먼저 설치해 주세요"':''}>재설치</button>`;
            const installBtn=`<button type="button" class="settings-model-btn is-install" data-model-action="install" data-model-id="${escapeText(item.id)}" data-installer-type="${escapeText(item.installerType||'setup')}" data-tts-mode="${escapeText(item.ttsMode||'')}"${(isBusy||driveUnavailable||reqMissing)?' disabled':''}${reqMissing?' title="기본 모델을 먼저 설치해 주세요"':''}>설치</button>`;
            const actionBtn=installed?(reinstallBtn+deleteBtn):(partial?(deleteBtn+installBtn):installBtn);
            return `<li class="settings-model-row">
                <div class="settings-model-info">
                    <div class="settings-model-head">
                        <span class="settings-model-cat">${escapeText(item.category)}</span>
                        <strong class="settings-model-name">${escapeText(item.name)}</strong>
                        <span class="settings-model-badge ${statusClass}">${statusText}</span>
                    </div>
                    <p class="settings-model-desc">${escapeText(item.description)}${sizeLabel?` · ${escapeText(sizeLabel)}`:''}</p>
                    ${item.path?`<p class="settings-model-path" title="${escapeText(item.path)}">${escapeText(item.path)}</p>`:''}
                </div>
                <div class="settings-model-actions">${actionBtn}</div>
            </li>`;
        }).join('');
    }

    async function loadModels(showMessage=false){
        const statusEl=$('settings-models-status');
        try{
            if(showMessage&&statusEl)statusEl.textContent='모델 설치 상태를 확인하고 있습니다…';
            const data=await requestJson('/api/models/manage');
            render(data);
            if(showMessage&&statusEl)statusEl.textContent='모델 설치 상태를 최신으로 갱신했습니다.';
        }catch(error){
            if(statusEl)statusEl.textContent=error.message;
        }
    }

    function openDialog(){
        if(dialog.open)return;
        previousFocus=document.activeElement;
        dialog.showModal();
        loadModels(false);
    }

    function closeDialog(){
        dialog.close();
    }

    opener.addEventListener('click',openDialog);
    $('close-app-settings')?.addEventListener('click',closeDialog);
    $('confirm-app-settings')?.addEventListener('click',closeDialog);
    dialog.addEventListener('close',()=>previousFocus?.focus({preventScroll:true}));
    const isOutsideSettingsDialog=e=>{
        if(e.target!==dialog||(e.clientX===0&&e.clientY===0))return false;
        const box=dialog.getBoundingClientRect();
        return e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom;
    };
    let downOnBackdrop=false;
    dialog.addEventListener('mousedown',e=>{downOnBackdrop=isOutsideSettingsDialog(e);});
    dialog.addEventListener('click',e=>{
        if(downOnBackdrop&&isOutsideSettingsDialog(e))closeDialog();
        downOnBackdrop=false;
    });

    $('settings-refresh-models')?.addEventListener('click',()=>loadModels(true));

    $('settings-browse-folder')?.addEventListener('click',async()=>{
        const statusEl=$('settings-folder-status');
        try{
            if(statusEl)statusEl.textContent='폴더 선택 창을 열고 있습니다…';
            const res=await requestJson('/api/settings/browse-folder',{});
            if(res.path&&$('settings-model-folder-input')){
                $('settings-model-folder-input').value=res.path;
                if(statusEl)statusEl.textContent='폴더를 선택했습니다. [경로 적용]을 눌러 저장하세요.';
            }else if(statusEl){
                statusEl.textContent='폴더 선택이 취소되었습니다.';
            }
        }catch(error){
            if(statusEl)statusEl.textContent=error.message;
        }
    });

    $('settings-save-folder')?.addEventListener('click',async()=>{
        const statusEl=$('settings-folder-status');
        const nextPath=($('settings-model-folder-input')?.value||'').trim();
        if(!nextPath){
            if(statusEl)statusEl.textContent='모델 설치 폴더 경로를 입력해 주세요.';
            return;
        }
        busy=true;
        try{
            if(statusEl)statusEl.textContent='모델 설치 폴더를 변경하고 있습니다…';
            const data=await requestJson('/api/settings/model-folder',{path:nextPath});
            render(data);
            if(statusEl)statusEl.textContent='모델 설치 폴더를 변경했습니다. 해당 폴더 기준으로 모델 상태를 다시 확인했습니다.';
            if(typeof refresh==='function')await refresh();
        }catch(error){
            if(statusEl)statusEl.textContent=error.message;
        }finally{
            busy=false;
            if(currentData)render(currentData);
        }
    });

    $('settings-reset-folder')?.addEventListener('click',async()=>{
        const statusEl=$('settings-folder-status');
        busy=true;
        try{
            if(statusEl)statusEl.textContent='기본 모델 설치 폴더로 복원하고 있습니다…';
            const data=await requestJson('/api/settings/model-folder',{reset:true});
            render(data);
            if(statusEl)statusEl.textContent='기본 모델 설치 폴더로 복원했습니다.';
            if(typeof refresh==='function')await refresh();
        }catch(error){
            if(statusEl)statusEl.textContent=error.message;
        }finally{
            busy=false;
            if(currentData)render(currentData);
        }
    });

    $('settings-delete-folder')?.addEventListener('click',async()=>{
        const statusEl=$('settings-folder-status');
        const folderPath=currentData?.engineRoot||$('settings-model-folder-input')?.value||'';
        if(!window.confirm(`모델 설치 폴더를 통째로 삭제할까요?\n경로: ${folderPath}\n\n이 폴더 안에 설치된 모든 AI 모델과 실행 환경이 영구 삭제됩니다.`))return;
        busy=true;
        if(currentData)render(currentData);
        try{
            if(statusEl)statusEl.textContent='모델 설치 폴더를 삭제하고 있습니다…';
            const data=await requestJson('/api/settings/model-folder/delete',{});
            render(data);
            if(statusEl)statusEl.textContent='모델 설치 폴더를 삭제했습니다.';
            if(typeof refresh==='function')await refresh();
        }catch(error){
            if(statusEl)statusEl.textContent=error.message;
        }finally{
            busy=false;
            if(currentData)render(currentData);
        }
    });

    $('settings-cancel-setup')?.addEventListener('click',async()=>{
        const statusEl=$('settings-models-status');
        const btn=$('settings-cancel-setup');
        if(btn)btn.disabled=true;
        try{
            if(statusEl)statusEl.textContent='모델 설치를 중단하고 임시 파일을 정리하고 있습니다…';
            await requestJson('/api/setup/cancel',{});
            if(statusEl)statusEl.textContent='모델 설치를 중단하고 설치 중이던 파일을 정리했습니다.';
            await loadModels(false);
        }catch(error){
            if(statusEl)statusEl.textContent=error.message;
        }
    });

    $('settings-model-list')?.addEventListener('click',async event=>{
        const btn=event.target.closest('[data-model-action]');
        if(!btn||btn.disabled)return;
        const action=btn.dataset.modelAction;
        const id=btn.dataset.modelId;
        const statusEl=$('settings-models-status');

        if(action==='delete'){
            const name=btn.dataset.modelName||id;
            const isPartial=btn.dataset.partial==='1';
            const confirmMsg=isPartial
                ?`"${name}"의 미완료 잔여 파일을 삭제할까요?`
                :`"${name}" 모델 파일을 삭제할까요?\n삭제 후에는 다시 설치해야 사용할 수 있습니다.`;
            if(!window.confirm(confirmMsg))return;
            busy=true;
            if(currentData)render(currentData);
            try{
                if(statusEl)statusEl.textContent=`${name} 모델을 삭제하고 있습니다…`;
                const data=await requestJson('/api/models/delete',{id});
                render(data);
                if(statusEl)statusEl.textContent=`${name} 모델을 삭제했습니다.`;
                if(typeof refresh==='function')await refresh();
            }catch(error){
                if(statusEl)statusEl.textContent=error.message;
            }finally{
                busy=false;
                if(currentData)render(currentData);
            }
            return;
        }

        if(action==='reinstall'){
            const name=btn.dataset.modelName||id;
            const installerType=btn.dataset.installerType;
            const ttsMode=btn.dataset.ttsMode||'custom';
            if(!window.confirm(`"${name}" 모델을 삭제한 뒤 현재 모델 경로에 다시 설치할까요?`))return;
            busy=true;
            if(currentData)render(currentData);
            try{
                if(statusEl)statusEl.textContent=`${name} 모델을 삭제한 뒤 다시 설치하고 있습니다…`;
                const data=await requestJson('/api/models/delete',{id});
                render(data);
                if(typeof refresh==='function')await refresh();
                if(installerType==='tts'){
                    await requestJson('/api/tts/install',{voiceMode:ttsMode});
                    if(statusEl)statusEl.textContent=`${name} 모델 재설치를 시작했습니다. 백그라운드에서 다운로드가 진행됩니다.`;
                    setTimeout(()=>loadModels(false),1500);
                }else{
                    closeDialog();
                    if(window.StudioSetup?.prepareComponent){
                        window.StudioSetup.prepareComponent(id);
                    }
                }
            }catch(error){
                if(statusEl)statusEl.textContent=error.message;
            }finally{
                busy=false;
                if(currentData)render(currentData);
            }
            return;
        }

        if(action==='install'){
            const installerType=btn.dataset.installerType;
            if(installerType==='tts'){
                const ttsMode=btn.dataset.ttsMode||'custom';
                busy=true;
                if(currentData)render(currentData);
                try{
                    if(statusEl)statusEl.textContent='Qwen3-TTS 모델 설치를 시작했습니다. 백그라운드에서 다운로드가 진행됩니다.';
                    await requestJson('/api/tts/install',{voiceMode:ttsMode});
                    setTimeout(()=>loadModels(false),1500);
                }catch(error){
                    if(statusEl)statusEl.textContent=error.message;
                }finally{
                    busy=false;
                    if(currentData)render(currentData);
                }
                return;
            }
            closeDialog();
            if(window.StudioSetup?.prepareComponent){
                window.StudioSetup.prepareComponent(id);
            }
        }
    });

    async function checkUpdatesInSettings(){
        if(updateBusy)return;
        updateBusy=true;
        const checkBtn=$('settings-check-updates');
        const statusEl=$('settings-update-status');
        const dlBtn=$('settings-update-download');
        const relBtn=$('settings-update-release');
        if(checkBtn)checkBtn.disabled=true;
        if(dlBtn)dlBtn.hidden=true;
        if(relBtn)relBtn.hidden=true;
        if(statusEl)statusEl.textContent='최신 버전을 확인하고 있습니다…';
        try{
            const res=await requestJson('/api/updates/check',{});
            if($('settings-current-version')&&res.currentVersion){
                $('settings-current-version').textContent='v'+res.currentVersion;
            }
            if(res.available){
                if(statusEl)statusEl.textContent=`새 버전 v${res.latestVersion}이(가) 출시되었습니다. (현재 v${res.currentVersion})`;
                if(dlBtn)dlBtn.hidden=!res.releaseUrl;
                if(relBtn)relBtn.hidden=false;
            }else{
                if(statusEl)statusEl.textContent=`현재 최신 버전(v${res.currentVersion})을 사용하고 있습니다.`;
                if(relBtn)relBtn.hidden=false;
            }
        }catch(error){
            if(statusEl)statusEl.textContent=error.message||'업데이트를 확인하지 못했습니다.';
        }finally{
            updateBusy=false;
            if(checkBtn)checkBtn.disabled=false;
        }
    }

    $('settings-check-updates')?.addEventListener('click',checkUpdatesInSettings);
    $('settings-update-download')?.addEventListener('click',async()=>{
        const statusEl=$('settings-update-status');
        try{
            if(statusEl)statusEl.textContent='최신 릴리즈 페이지를 열고 앱을 종료합니다…';
            await requestJson('/api/updates/open/download',{});
        }catch(error){
            if(statusEl)statusEl.textContent=error.message;
        }
    });
    $('settings-update-release')?.addEventListener('click',async()=>{
        const statusEl=$('settings-update-status');
        try{
            await requestJson('/api/updates/open/release',{});
            if(statusEl)statusEl.textContent='기본 웹브라우저에서 GitHub 릴리즈 페이지를 열었습니다.';
        }catch(error){
            if(statusEl)statusEl.textContent=error.message;
        }
    });

    window.StudioSettings={open:openDialog,refresh:()=>loadModels(false)};
})();
