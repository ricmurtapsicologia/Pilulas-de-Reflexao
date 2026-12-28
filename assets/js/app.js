(() => {
  'use strict';

  const state = {
    data: null,
    items: [],
    tracks: [],
    activeTrack: 'all',
    audioOnly: false,
    query: '',
    activeItem: null,
    completed: new Set(readArray('pr_practice_completed_v2')),
    legacyCompleted: new Set(readArray('pr_completed')),
    listened: new Set(readArray('pr_listened')),
    rate: safeRate(readJSON('pr_speed',1)),
    positions: readRecord('pr_positions'),
    currentAudioId: null,
    saveTick: 0,
    pendingAudio: false,
    hasPlayed: false,
    opener: null
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  const els = {
    needs: $('#need-grid'), tracks: $('#track-grid'), filters: $('#filters'), catalog: $('#catalog'),
    search: $('#search'), resultCount: $('#result-count'), recommendation: $('#recommendation-card'),
    progressPanel: $('#progress-panel'), progressLabel: $('#progress-label'), progressBar: $('#progress-bar'),
    dialog: $('#pill-dialog'), dialogContent: $('#dialog-content'), player: $('#player'), audio: $('#global-audio'),
    playerTitle: $('#player-title'), playerSubtitle: $('#player-subtitle'), playPause: $('#play-pause'),
    back10: $('#back-10'), forward10: $('#forward-10'), seek: $('#seek'), currentTime: $('#current-time'),
    duration: $('#duration'), speed: $('#speed'), toast: $('#toast')
  };

  document.addEventListener('DOMContentLoaded', init);

  async function init() {
    try {
      const [catalogResponse, extraResponse, femaleResponse, transcriptResponse] = await Promise.all([
        fetch('./data/pilulas.json?v=4.1.2', { cache: 'no-store' }),
        fetch('./data/pilulas-v3-extra.json?v=4.1.2', { cache: 'no-store' }),
        fetch('./data/audio-v5-feminina.json?v=4.1.2', {cache:'no-store'}).catch(()=>null),
        fetch('./data/transcripts.json?v=4.1.2', {cache:'no-store'}).catch(()=>null)
      ]);
      if (!catalogResponse.ok) throw new Error(`Falha ao carregar catálogo: ${catalogResponse.status}`);
      state.data = await catalogResponse.json();
      const extras = extraResponse.ok ? await extraResponse.json() : { items: {} };
      const female = femaleResponse?.ok ? await femaleResponse.json().catch(()=>null) : null;
      const audio = await chooseAudioManifest(state.data.items||[],female);
      const transcripts = transcriptResponse?.ok ? await transcriptResponse.json().catch(()=>({items:{}})) : {items:{}};
      state.items = (state.data.items || []).map((item) => {
        const extra = item.practice && item.takeaway && item.example ? {} : (extras.items?.[item.id] || {});
        const audioV3 = audio.items?.[item.id];
        return {
          ...item,
          ...extra,
          audioUrl: audioV3?.url || item.audioUrl || null,
          audioVersion: (audioV3?.profile?.startsWith('N3') || audioV3?.version?.startsWith('n3')) ? 'n3' : ((audioV3?.url || item.audioUrl) ? 'legado' : null),
          audioDuration: audioV3?.duration || item.duration,
          audioDurationSeconds: Number(audioV3?.duration_seconds)||0,
          audioTranscript: transcripts.items?.[item.id]?.text || null
        };
      });
      state.tracks = state.data.tracks || [];
      renderNeeds();
      renderTracks();
      renderFilters();
      renderCatalog();
      renderDailyRecommendation();
      updateProgress();
      bindEvents();
      openFromHash();
    } catch (error) {
      console.error(error);
      if (els.catalog) els.catalog.innerHTML = '<div class="empty-state">Não foi possível carregar a biblioteca agora. Tente atualizar a página.</div>';
    }
  }

  function isCompleteFemaleManifest(items, manifest) {
    if(!Array.isArray(items)||items.length!==40||!manifest?.items||typeof manifest.items!=="object"||Array.isArray(manifest.items))return false;
    const ids=items.map(item=>item.id);
    if(new Set(ids).size!==40||Object.keys(manifest.items).length!==40)return false;
    return ids.every(id=>{
      if(!/^pr-\d{3}$/.test(id))return false;
      const record=manifest.items[id];
      if(!record || typeof record.url!=="string" || record.url.split("?")[0]!==("./audio/n3f/"+id+".mp3"))return false;
      const voice=record.voice||manifest.voice;
      const profile=record.profile||manifest.profile;
      return voice==="pt-BR-FranciscaNeural" && typeof profile==="string" && profile.startsWith("N3-F") &&
        Number.isFinite(Number(record.duration_seconds)) && Number(record.duration_seconds)>0;
    });
  }
  async function chooseAudioManifest(items, female) {
    if(isCompleteFemaleManifest(items,female))return female;
    // Never mix narrators by filling individual gaps in a partial new manifest.
    try {
      const response=await fetch("./data/audio-v4.json?v=4.1.2",{cache:"no-store"});
      return response.ok ? await response.json() : {items:{}};
    }catch{return {items:{}};}
  }
  function injectExperienceStrip() {
    const hero = $('.hero');
    if (!hero || $('.experience-strip')) return;
    const section = document.createElement('section');
    section.className = 'experience-strip';
    section.setAttribute('aria-label', 'Como funciona cada pílula');
    section.innerHTML = `<div class="shell"><div class="experience-grid">
      <div class="experience-item"><span class="experience-number">01</span><div><strong>Escute</strong><p>Áudios breves, com ritmo de conversa e sem introduções longas.</p></div></div>
      <div class="experience-item"><span class="experience-number">02</span><div><strong>Compreenda</strong><p>Leitura enxuta, exemplo cotidiano e um conceito psicológico por vez.</p></div></div>
      <div class="experience-item"><span class="experience-number">03</span><div><strong>Experimente</strong><p>Uma prática pequena para transformar reflexão em comportamento observável.</p></div></div>
    </div></div>`;
    hero.insertAdjacentElement('afterend', section);
  }

  function bindEvents() {
    els.search?.addEventListener('input', (event) => {
      state.query = normalize(event.target.value.trim());
      renderCatalog();
    });
    const menu=$("#menu-toggle"),nav=$("#main-nav");
    function menuOpen(open){if(!menu||!nav)return;menu.setAttribute("aria-expanded",String(open));menu.setAttribute("aria-label",open?"Fechar menu":"Abrir menu");nav.classList.toggle("is-open",open);}
    menu?.addEventListener("click",()=>menuOpen(menu.getAttribute("aria-expanded")!=="true"));
    nav?.addEventListener("click",event=>{if(event.target.closest("a"))menuOpen(false);});
    menu?.addEventListener("keydown",event=>{if(event.key==="Escape")menuOpen(false);});
    nav?.addEventListener("keydown",event=>{if(event.key==="Escape"){menuOpen(false);menu?.focus();}});
    $('#audios')?.addEventListener('click',()=>setAudioOnly(!state.audioOnly));
    $('.footer-shortcuts a[href="#audios"]')?.addEventListener('click',event=>{event.preventDefault();setTrack("all");setAudioOnly(true);$('#biblioteca')?.scrollIntoView({behavior:prefersReducedMotion()?"auto":"smooth"});$('#audios')?.focus({preventScroll:true});});
    $('#dialog-close')?.addEventListener('click', closeDialog);
    els.dialog?.addEventListener('click', (event) => { if (event.target === els.dialog) closeDialog(); });
    els.dialog?.addEventListener('close', () => {
      if (location.hash.startsWith('#pilula=')) history.replaceState(null, '', location.pathname + location.search);
      state.opener?.focus?.();
    });
    window.addEventListener('hashchange', openFromHash);
    els.playPause?.addEventListener('click', toggleAudio);
    els.back10?.addEventListener('click', () => jumpAudio(-10));
    els.forward10?.addEventListener('click', () => jumpAudio(10));
    els.seek?.addEventListener('input', () => {
      if (Number.isFinite(els.audio?.duration) && els.audio.duration>0) els.audio.currentTime=clamp(Number(els.seek.value),0,Math.max(0,els.audio.duration-.2));
    });
    if(els.speed) els.speed.value=String(state.rate);
    els.speed?.addEventListener('change', () => { state.rate=safeRate(Number(els.speed.value)); if (els.audio) els.audio.playbackRate=state.rate; writeJSON('pr_speed',state.rate); });
    $('#clear-history')?.addEventListener('click', clearHistory);
    els.audio?.addEventListener('play', () => {state.hasPlayed=true;syncPlayButton();});
    els.audio?.addEventListener('pause', () => {savePosition();syncPlayButton();});
    window.addEventListener('pagehide',savePosition);
    els.audio?.addEventListener('loadedmetadata', onMetadata);
    els.audio?.addEventListener('timeupdate', onTimeUpdate);
    els.audio?.addEventListener('ended', onAudioEnded);
    els.audio?.addEventListener('error', () => showToast('Não foi possível reproduzir este áudio.'));
  }

  function themeIcon(key) {
    const paths={"mente-acelerada":"M4 12h4l2-6 3 12 2-6h5","pensando-demais":"M5 10a7 7 0 1 1 12 5l1 5h-6l-3-3H7l-2-3Z","inseguro":"M12 3 3 7v6c0 5 9 8 9 8s9-3 9-8V7Z M8 12l3 3 5-5","desanimado":"M3 18h18M5 17a7 7 0 0 1 14 0M12 3v3M4 5l2 2M20 5l-2 2","evitando":"M4 12h15m-5-5 5 5-5 5","irritado":"M4 8h16M4 12h16M4 16h16","organizar":"M4 6h16M4 12h16M4 18h10","pausa":"M5 18c11 0 15-8 15-13C10 5 4 11 5 18ZM5 18l9-8"};
    const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg"),path=document.createElementNS(ns,"path");
    svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("fill","none");svg.setAttribute("stroke","currentColor");svg.setAttribute("stroke-width","1.7");svg.setAttribute("stroke-linecap","round");svg.setAttribute("stroke-linejoin","round");svg.setAttribute("aria-hidden","true");svg.setAttribute("focusable","false");
    path.setAttribute("d",paths[key]||"M4 12h16M12 4v16");svg.append(path);return svg;
  }
  function renderNeeds() {
    if (!els.needs) return;
    els.needs.innerHTML = '';
    (state.data.needs || []).forEach((need) => {
      const button = document.createElement('button');
      button.className = 'chip theme-chip'; button.type = 'button'; const icon=themeIcon(need.id);button.append(icon);const label=document.createElement('span');label.textContent=need.label;button.append(label);const arrow=document.createElement('span');arrow.className='theme-arrow';arrow.setAttribute('aria-hidden','true');arrow.textContent='›';button.append(arrow);
      button.setAttribute('aria-pressed', 'false');
      button.addEventListener('click', () => {
        $$('.chip', els.needs).forEach((item) => item.setAttribute('aria-pressed', 'false'));
        button.setAttribute('aria-pressed', 'true');
        const candidates = need.items.map(findItem).filter(Boolean);
        const item = candidates.find((candidate) => !state.completed.has(candidate.id)) || candidates[0];
        if (item) renderRecommendation(item, `Para “${need.label}”`);
        $('#recomendacao')?.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'start' });
      });
      els.needs.appendChild(button);
    });
  }

  function renderDailyRecommendation() {
    if (!state.items.length) return;
    const now=new Date();const dayIndex=Math.floor(Date.UTC(now.getFullYear(),now.getMonth(),now.getDate())/86400000)%state.items.length;
    const ordered = [...state.items.slice(dayIndex), ...state.items.slice(0, dayIndex)];
    renderRecommendation(ordered.find((item) => !state.completed.has(item.id)) || ordered[0], 'Pílula do dia');
  }

  function renderRecommendation(item, eyebrow) {
    if (!els.recommendation || !item) return;
    els.recommendation.replaceChildren();
    const photo=makePhoto(item);if(photo){photo.classList.add("recommendation-photo");els.recommendation.append(photo);}
    const copy=document.createElement("div");copy.className="recommendation-copy";
    const kicker=document.createElement("span");kicker.className="recommendation-kicker";kicker.textContent=eyebrow;
    const heading=document.createElement("h3");heading.textContent=item.title;
    const description=document.createElement("p");description.textContent=item.takeaway||item.description;
    copy.append(kicker,heading,description);els.recommendation.append(copy);
    const actions=document.createElement("div");actions.className="recommendation-actions";
    const open=document.createElement("button");open.type="button";open.className="recommendation-open";open.dataset.open=item.id;open.textContent=item.audioUrl?"Abrir reflexão":"Ler reflexão";open.addEventListener("click",()=>openItem(item.id));actions.append(open);
    if(item.audioUrl){const play=document.createElement("button");play.type="button";play.className="recommendation-play";play.textContent="▶";play.setAttribute("aria-label","Ouvir reflexão: "+item.title);play.addEventListener("click",()=>playItem(item.id));actions.append(play);const time=document.createElement("span");time.className="recommendation-time";time.textContent=item.audioDuration||item.duration||"";actions.append(time);}
    els.recommendation.append(actions);
  }

  function renderTracks() {
    if (!els.tracks) return;
    els.tracks.innerHTML = '';
    state.tracks.forEach((track) => {
      const items = state.items.filter((item) => item.track === track.id);
      const done = items.filter((item) => state.completed.has(item.id)).length;
      const article = document.createElement('article');
      article.className = 'track-card';
      article.innerHTML = `<div><div class="track-meta">${done}/${items.length} práticas concluídas</div><h3>${escapeHTML(track.name)}</h3><p>${escapeHTML(track.description)}</p></div><button type="button" class="ghost-button" data-track="${escapeAttr(track.id)}">Explorar trilha →</button>`;
      const icon=themeIcon({pensamentos:'pensando-demais',emocoes:'inseguro',acao:'evitando',regulacao:'pausa',autoconhecimento:'organizar',cotidiano:'desanimado'}[track.id]);icon.classList.add('track-icon');article.prepend(icon);
      $('[data-track]', article)?.addEventListener('click', () => { setTrack(track.id); $('#biblioteca')?.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth' }); });
      els.tracks.appendChild(article);
    });
  }

  function renderFilters() {
    if (!els.filters) return;
    els.filters.innerHTML = '';
    [{ id: 'all', name: 'Todas' }, ...state.tracks].forEach((track) => {
      const button = document.createElement('button');
      button.type = 'button'; button.className = 'filter-button'; button.textContent = track.name; button.dataset.track = track.id;
      button.setAttribute('aria-pressed', String(track.id === state.activeTrack));
      button.addEventListener('click', () => setTrack(track.id));
      els.filters.appendChild(button);
    });
  }

  function setAudioOnly(value){state.audioOnly=Boolean(value);$('#audios')?.setAttribute('aria-pressed',String(state.audioOnly));renderCatalog();}
  function setTrack(trackId) {
    state.activeTrack = trackId;
    $$('.filter-button', els.filters).forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.track === trackId)));
    renderCatalog();
  }

  function getFilteredItems() {
    return state.items.filter((item) => {
      const matchTrack = state.activeTrack === 'all' || item.track === state.activeTrack;
      const haystack = [item.title, item.shortTitle, item.description, item.skill, item.takeaway, item.example, trackName(item.track)].filter(Boolean).join(' ');
      return matchTrack && (!state.audioOnly || Boolean(item.audioUrl)) && (!state.query || normalize(haystack).includes(state.query));
    });
  }

  function renderCatalog() {
    if (!els.catalog) return;
    const items = getFilteredItems(); els.catalog.innerHTML = '';
    if (els.resultCount) els.resultCount.textContent = `${items.length} ${items.length === 1 ? 'pílula' : 'pílulas'}`;
    if (!items.length) {
      els.catalog.innerHTML = '<div class="empty-state">Nenhuma pílula corresponde a esse filtro. Tente outro termo ou explore todas as trilhas.</div>';
      return;
    }
    items.forEach((item) => {
      const completed = state.completed.has(item.id);
      const article = document.createElement('article'); article.className = 'pill-card';article.dataset.itemId=item.id;
      article.innerHTML = `<div class="pill-top"><span class="pill-tag">${escapeHTML(trackName(item.track))}</span><span class="pill-status">${completed ? '<span class="completed-dot"></span>prática concluída' : escapeHTML(item.audioDuration || item.duration || '')}</span></div>
        <div class="pill-format-row"><span class="format-pill">${item.audioUrl ? 'áudio + leitura' : 'leitura guiada'}</span><span class="format-pill subtle">prática breve</span></div>
        <h3>${escapeHTML(item.title)}</h3><p>${escapeHTML(item.takeaway || item.description)}</p>
        <div class="pill-meta"><span>${escapeHTML(item.skill || '')}</span></div>
        <div class="card-actions"><button class="card-action" type="button" data-open="${escapeAttr(item.id)}">${item.audioUrl ? 'Ouvir, ler e praticar' : 'Ler e praticar'}</button></div>`;
      const photo=makePhoto(item);if(photo)article.prepend(photo);
      $('[data-open]', article)?.addEventListener('click', () => openItem(item.id));
      els.catalog.appendChild(article);
    });
  }

  function openItem(id) {
    const item = findItem(id); if (!item || !els.dialog) return;
    if(!els.dialog.open)state.opener=document.activeElement;
    state.activeItem = item;
    const reading = (item.reading || []).map((paragraph) => `<p>${escapeHTML(paragraph)}</p>`).join('');
    const visual = item.visual ? renderVisual(item.visual) : '';
    const completed = state.completed.has(item.id);
    const practice = item.practice ? `<section class="practice-box"><div class="box-label">Experimente agora</div><h3>${escapeHTML(item.practice.title)}</h3><div class="practice-steps">${(item.practice.steps || []).map((step) => `<div class="practice-step">${escapeHTML(step)}</div>`).join('')}</div></section>` : '';
    const example = item.example ? `<aside class="example-box"><div class="box-label">Exemplo cotidiano</div><p>${escapeHTML(item.example)}</p></aside>` : '';
    const takeaway = item.takeaway ? `<aside class="takeaway-box"><div class="box-label">Leve com você</div><p>${escapeHTML(item.takeaway)}</p></aside>` : '';
    const audioButton = item.audioUrl ? `<button class="primary-button" type="button" id="dialog-play">▶ ${Number(state.positions[item.id])>0?'Retomar reflexão':'Ouvir reflexão'}</button>` : '';
    const transcript=item.audioUrl && typeof item.audioTranscript==="string" && item.audioTranscript.trim() ? '<details class="audio-transcript"><summary>Ler transcrição do áudio</summary>'+item.audioTranscript.split(/\n\s*\n/).filter(Boolean).map(paragraph=>"<p>"+escapeHTML(paragraph)+"</p>").join("")+"</details>" : "";
    const next = relatedItem(item);
    els.dialogContent.innerHTML = `<div class="article-breadcrumb">Pílulas de Reflexão <span aria-hidden="true">›</span> Artigo <span aria-hidden="true">·</span> ${escapeHTML(trackName(item.track))}</div><h2 class="dialog-title" id="pill-title" tabindex="-1">${escapeHTML(item.title)}</h2>
      <div class="dialog-meta">${escapeHTML(item.audioDuration || item.duration || '')} · ${escapeHTML(item.skill || '')}</div>
      <div class="detail-audio">${audioButton}</div>${transcript}<p class="dialog-lead">${escapeHTML(item.description)}</p>${takeaway}${visual}
      <section class="reading" aria-labelledby="read-${escapeAttr(item.id)}"><h3 id="read-${escapeAttr(item.id)}">Entenda</h3>${reading}</section>
      ${example}${practice}
      <aside class="reflection-box"><h3>Para refletir</h3><p>${escapeHTML(item.reflection || '')}</p></aside>
      <div class="dialog-nav"><button class="complete-button ${completed ? 'is-complete' : ''}" id="complete-item" type="button">${completed ? '✓ Prática concluída' : 'Marcar prática como concluída'}</button>${next ? `<button class="next-pill" type="button" data-next="${escapeAttr(next.id)}">Próxima relacionada →<br><span>${escapeHTML(next.shortTitle || next.title)}</span></button>` : ''}</div>`;
    const photo=makePhoto(item);if(photo){const meta=$('.dialog-meta',els.dialogContent);meta?.insertAdjacentElement('afterend',photo);}
    $('#dialog-play', els.dialogContent)?.addEventListener('click', () => playItem(item.id));
    $('#complete-item', els.dialogContent)?.addEventListener('click', () => toggleCompleted(item.id));
    $('[data-next]', els.dialogContent)?.addEventListener('click', () => openItem(next.id));
    if (!els.dialog.open) els.dialog.showModal();
    $('#pill-title',els.dialogContent)?.focus();
    history.replaceState(null, '', `${location.pathname}${location.search}#pilula=${encodeURIComponent(item.slug)}`);
  }

  function makePhoto(item){
    if(!/^pr-\d{3}$/.test(item.id||""))return null;
    const frame=document.createElement("div");frame.className="photo-frame";frame.dataset.photoId=item.id;
    const img=document.createElement("img");img.className="pill-photo";img.alt="";img.loading="lazy";img.decoding="async";img.width=720;img.height=405;
    img.addEventListener("error",()=>{img.remove();frame.classList.add("photo-unavailable");});
    img.src="./assets/photos/"+item.id+".webp?v=4.1.2";frame.append(img);return frame;
  }
  function renderVisual(visual) {
    return `<section class="visual-block" aria-label="Microvisual: ${escapeAttr(visual.title)}"><h3>${escapeHTML(visual.title)}</h3><div class="visual-flow">${(visual.steps || []).map((step) => `<div class="visual-step">${escapeHTML(step)}</div>`).join('')}</div></section>`;
  }

  function relatedItem(item) {
    const same = state.items.filter((candidate) => candidate.track === item.track && candidate.id !== item.id);
    if (!same.length) return null;
    const index = state.items.indexOf(item);
    return same.find((candidate) => state.items.indexOf(candidate) > index) || same[0];
  }

  function closeDialog() { els.dialog?.close(); }

  function toggleCompleted(id) {
    state.completed.has(id) ? state.completed.delete(id) : state.completed.add(id);
    writeJSON('pr_practice_completed_v2',[...state.completed]);
    renderCatalog(); renderTracks(); updateProgress();
    if (state.activeItem?.id === id) openItem(id);
  }

  function clearHistory(){
    if(!window.confirm("Apagar práticas concluídas, áudios ouvidos e posições salvas somente neste navegador?"))return;
    state.currentAudioId=null;state.pendingAudio=false;state.hasPlayed=false;
    els.audio?.pause();els.audio?.removeAttribute("src");els.audio?.load();
    els.player?.classList.remove("is-visible");
    state.completed.clear();state.legacyCompleted.clear();state.listened.clear();state.positions={};state.rate=1;if(els.speed)els.speed.value="1";
    try{["pr_completed","pr_practice_completed_v2","pr_listened","pr_positions","pr_speed"].forEach(key=>localStorage.removeItem(key));}catch{}
    renderCatalog();renderTracks();updateProgress();showToast("Histórico local apagado.");
  }

  function updateProgress() {
    if (!els.progressPanel || !state.items.length) return;
    const done = state.items.filter((item) => state.completed.has(item.id)).length;
    const percentage = Math.round((done / state.items.length) * 100);
    els.progressPanel.classList.add('is-visible');
    const heard=state.items.filter(item=>state.listened.has(item.id)).length;
    if($('#audio-history'))$('#audio-history').textContent=heard+' áudios ouvidos até o fim · práticas concluídas são registradas manualmente.'+(state.legacyCompleted.size?' Histórico anterior preservado: '+state.legacyCompleted.size+' registros sem distinção entre escuta e prática.':'');
    if (els.progressLabel) els.progressLabel.textContent = `${done} de ${state.items.length} práticas concluídas`;
    if (els.progressBar) { els.progressBar.style.width = `${percentage}%`; els.progressBar.parentElement?.setAttribute('aria-valuenow', String(percentage)); }
  }

  function playItem(id) {
    const item=findItem(id);if(!item?.audioUrl||!els.audio)return;
    const changed=state.currentAudioId!==id;
    if(changed){savePosition();state.currentAudioId=null;state.hasPlayed=false;els.audio.pause();state.currentAudioId=id;state.pendingAudio=true;els.audio.src=item.audioUrl;els.audio.load();}
    els.playerTitle.textContent=item.title;
    els.playerSubtitle.textContent=trackName(item.track)+" · Áudio";
    els.player.classList.add("is-visible");els.audio.playbackRate=state.rate;
    if(!changed)els.audio.play().catch(()=>showToast("Toque em reproduzir para iniciar o áudio."));
    closeDialog();
  }
  function toggleAudio(){if(!state.currentAudioId||!els.audio?.src)return;els.audio.paused?els.audio.play().catch(()=>showToast("Não foi possível iniciar o áudio.")):els.audio.pause();}
  function jumpAudio(seconds){if(Number.isFinite(els.audio?.duration)&&els.audio.duration>0)els.audio.currentTime=clamp(els.audio.currentTime+seconds,0,Math.max(0,els.audio.duration-.2));}
  function mediaCurrent(){const item=findItem(state.currentAudioId);if(!item?.audioUrl||!els.audio)return false;try{return new URL(item.audioUrl,document.baseURI).href===(els.audio.currentSrc||els.audio.src);}catch{return false;}}
  function onMetadata(){
    if(!mediaCurrent())return;
    els.seek.max=String(Math.floor(els.audio.duration||0));els.duration.textContent=formatTime(els.audio.duration);
    const saved=Number(state.positions[state.currentAudioId]||0);if(saved>0&&saved<els.audio.duration-1)els.audio.currentTime=saved;
    els.audio.playbackRate=state.rate;
    if(state.pendingAudio){state.pendingAudio=false;els.audio.play().catch(()=>showToast("Toque em reproduzir para iniciar o áudio."));}
  }
  function savePosition(){
    if(!state.hasPlayed||!mediaCurrent()||els.audio.ended||!Number.isFinite(els.audio.currentTime))return;
    state.positions[state.currentAudioId]=Math.floor(els.audio.currentTime);writeJSON("pr_positions",state.positions);
  }
  function onTimeUpdate(){
    if(!mediaCurrent())return;
    els.seek.value=String(Math.floor(els.audio.currentTime||0));els.currentTime.textContent=formatTime(els.audio.currentTime);state.saveTick++;
    if(state.saveTick%5===0)savePosition();
  }
  function onAudioEnded(){
    if(!mediaCurrent())return;
    const id=state.currentAudioId;state.positions[id]=0;state.listened.add(id);writeJSON("pr_positions",state.positions);writeJSON("pr_listened",[...state.listened]);state.hasPlayed=false;
    renderCatalog();updateProgress();showToast("Áudio ouvido. Marque a prática como concluída somente se desejar.");
  }
  function syncPlayButton() { if (!els.playPause) return; const paused = els.audio.paused; els.playPause.textContent = paused ? '▶' : 'Ⅱ'; els.playPause.setAttribute('aria-label', paused ? 'Reproduzir' : 'Pausar'); }

  function openFromHash() {
    if (!location.hash.startsWith('#pilula=')) return;
    let slug;try{slug=decodeURIComponent(location.hash.slice('#pilula='.length));}catch{return;}
    const item = state.items.find((candidate) => candidate.slug === slug); if (item) openItem(item.id);
  }
  function findItem(id) { return state.items.find((item) => item.id === id); }
  function trackName(id) { return state.tracks.find((track) => track.id === id)?.name || id || ''; }
  function formatTime(value) { if (!Number.isFinite(value)) return '0:00'; const total = Math.max(0, Math.floor(value)); return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`; }
  function readJSON(key, fallback) { try { const value = JSON.parse(localStorage.getItem(key)); return value ?? fallback; } catch { return fallback; } }
  function readArray(key){const data=readJSON(key,[]);return Array.isArray(data)?data.filter(x=>typeof x==="string"):[];}
  function readRecord(key){const data=readJSON(key,{});return data&&typeof data==="object"&&!Array.isArray(data)?data:{};}
  function writeJSON(key,value){try{localStorage.setItem(key,JSON.stringify(value));}catch{}}
  function safeRate(value){return [.75,1,1.25,1.5,2].includes(value)?value:1;}
  function normalize(value){return String(value||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLocaleLowerCase("pt-BR");}
  function showToast(message) { if (!els.toast) return; els.toast.textContent = message; els.toast.classList.add('is-visible'); clearTimeout(showToast.timer); showToast.timer = setTimeout(() => els.toast.classList.remove('is-visible'), 2200); }
  function prefersReducedMotion() { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; }
  function clamp(value, min, max) { return Math.min(max, Math.max(min, value)); }
  function escapeHTML(value = '') { return String(value).replace(/[&<>'"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[char])); }
  function escapeAttr(value = '') { return escapeHTML(value); }
})();
