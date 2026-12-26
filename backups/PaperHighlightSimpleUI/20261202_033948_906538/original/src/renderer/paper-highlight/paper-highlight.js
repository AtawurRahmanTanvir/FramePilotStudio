// FramePilot Studio — Paper Highlight workspace UI refresh
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const state = { format: 'both', outputDirectory: '', running: false, result: null, activeIndex: 0, unsubscribe: null };

  function setStatus(message, kind = '') {
    const node = $('paper-highlight-status');
    if (!node) return;
    node.textContent = message || '';
    node.className = `paper-highlight-status${kind ? ` is-${kind}` : ''}`;
  }

  function setProgress(percent, message, visible = true) {
    const panel = $('paper-highlight-progress');
    if (!panel) return;
    panel.hidden = !visible;
    const safe = Math.max(0, Math.min(100, Number(percent) || 0));
    $('paper-highlight-progress-fill').style.width = `${safe}%`;
    $('paper-highlight-progress-number').textContent = `${Math.round(safe)}%`;
    $('paper-highlight-progress-label').textContent = message || 'Preparing…';
  }

  function setRunning(running) {
    state.running = running;
    ['paper-highlight-generate', 'paper-highlight-keyword', 'paper-highlight-output-folder', 'paper-highlight-sound'].forEach(id => {
      const node = $(id); if (node) node.disabled = running;
    });
    $('paper-highlight-cancel').hidden = !running;
    document.querySelectorAll('[data-paper-format], [data-paper-phrase]').forEach(button => { button.disabled = running; });
  }

  function formatBytes(value) {
    if (!Number.isFinite(Number(value))) return '';
    const bytes = Number(value);
    if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
    return `${bytes} B`;
  }

  function updateKeywordPreview() {
    const input = $('paper-highlight-keyword');
    const phrase = input.value.trim();
    $('paper-highlight-char-count').textContent = `${input.value.length} / 100`;
    $('paper-highlight-preview-word').textContent = phrase ? phrase.toUpperCase() : 'YOUR WORD';
  }

  function updateStageFormat(format = state.format) {
    const stage = $('paper-highlight-stage-canvas');
    if (!stage) return;
    stage.classList.toggle('is-vertical', format === 'vertical');
    stage.classList.toggle('is-landscape', format !== 'vertical');
    $('paper-highlight-stage-format').textContent = format === 'vertical' ? '9:16 · VERTICAL' : format === 'horizontal' ? '16:9 · LANDSCAPE' : '9:16 + 16:9';
  }

  function selectPreview(index) {
    if (!state.result?.files?.[index]) return;
    state.activeIndex = index;
    const file = state.result.files[index];
    const video = $('paper-highlight-stage-video');
    const placeholder = $('paper-highlight-stage-placeholder');
    const error = $('paper-highlight-preview-error');
    error.hidden = true;
    video.hidden = false;
    placeholder.hidden = true;
    video.pause();
    video.src = file.previewUrl;
    video.load();
    $('paper-highlight-preview-state').textContent = 'RENDERED OUTPUT';
    const vertical = Number(file.height) > Number(file.width);
    $('paper-highlight-stage-canvas').classList.toggle('is-vertical', vertical);
    $('paper-highlight-stage-canvas').classList.toggle('is-landscape', !vertical);
    $('paper-highlight-stage-format').textContent = file.label.toUpperCase();
    $('paper-highlight-stage-caption').textContent = `${file.label} · ${file.width} × ${file.height} · 60 FPS`;
    document.querySelectorAll('[data-paper-output-index]').forEach(button => {
      button.classList.toggle('is-active', Number(button.dataset.paperOutputIndex) === index);
      button.setAttribute('aria-pressed', String(Number(button.dataset.paperOutputIndex) === index));
    });
  }

  function makeResultRow(file, folder, index) {
    const row = document.createElement('div');
    row.className = 'ph-output-row';
    const select = document.createElement('button');
    select.type = 'button';
    select.className = 'ph-output-select';
    select.dataset.paperOutputIndex = String(index);
    select.setAttribute('aria-pressed', 'false');
    const icon = document.createElement('span');
    icon.className = 'ph-file-icon';
    icon.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/></svg>';
    const info = document.createElement('span');
    info.className = 'ph-output-file-info';
    const name = document.createElement('strong'); name.textContent = file.label;
    const meta = document.createElement('small'); meta.textContent = `${file.width} × ${file.height} · ${formatBytes(file.size)}`;
    info.append(name, meta); select.append(icon, info);
    select.addEventListener('click', () => selectPreview(index));

    const actions = document.createElement('div'); actions.className = 'ph-output-actions';
    const copy = document.createElement('button'); copy.type = 'button'; copy.className = 'ph-icon-action'; copy.title = 'Copy file path'; copy.setAttribute('aria-label', `Copy ${file.label} path`);
    copy.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/></svg>';
    copy.addEventListener('click', async () => { try { await window.framepilot.copyPath(file.path); setStatus('Output path copied to clipboard.', 'success'); } catch (error) { setStatus(error.message, 'error'); } });
    const open = document.createElement('button'); open.type = 'button'; open.className = 'ph-icon-action'; open.title = 'Open output folder'; open.setAttribute('aria-label', `Open folder for ${file.label}`);
    open.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5A1.5 1.5 0 0 1 4.5 6H10l2 2h7.5A1.5 1.5 0 0 1 21 9.5v8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/></svg>';
    open.addEventListener('click', async () => { try { await window.framepilot.paperAnimationOpenFolder(folder); } catch (error) { setStatus(error.message, 'error'); } });
    actions.append(copy, open); row.append(select, actions);
    return row;
  }

  function showResult(result) {
    state.result = result;
    state.activeIndex = 0;
    const results = $('paper-highlight-results');
    results.replaceChildren();
    if (!result?.files?.length) {
      const empty = document.createElement('div'); empty.className = 'ph-output-empty';
      empty.innerHTML = '<strong>No output files returned</strong><p>Check the Activity &amp; QA log for renderer details.</p>';
      results.append(empty);
      $('paper-highlight-results-title').textContent = 'No completed output';
      return;
    }
    result.files.forEach((file, index) => results.append(makeResultRow(file, result.outputDirectory, index)));
    $('paper-highlight-results-title').textContent = `${result.files.length} file${result.files.length === 1 ? '' : 's'} ready`;
    $('paper-highlight-results-folder').textContent = result.outputDirectory;
    $('paper-highlight-results-folder').title = result.outputDirectory;
    $('paper-highlight-results-folder').hidden = false;
    $('paper-highlight-open-latest').hidden = false;
    $('paper-highlight-open-latest').onclick = async () => {
      try { await window.framepilot.paperAnimationOpenFolder(result.outputDirectory); }
      catch (error) { setStatus(error.message, 'error'); }
    };
    selectPreview(0);
  }

  async function loadInfo() {
    try {
      const info = await window.framepilot.paperAnimationInfo();
      if (!info.available) throw new Error(`PaperAnimation renderer files were not found: ${info.scriptPath}`);
      if (!state.outputDirectory) state.outputDirectory = info.outputDirectory;
      $('paper-highlight-output-path').textContent = state.outputDirectory;
      $('paper-highlight-output-path').title = state.outputDirectory;
      $('paper-highlight-engine-state').textContent = `Ready · ${info.pythonLabel}`;
      $('paper-highlight-engine-indicator').classList.add('is-ready');
      $('paper-highlight-first-run-note').textContent = info.firstRunNote;
      setStatus('Renderer ready. Enter a phrase and generate your newspaper sequence.', 'success');
    } catch (error) {
      $('paper-highlight-engine-state').textContent = 'Renderer unavailable';
      $('paper-highlight-engine-indicator').classList.remove('is-ready');
      setStatus(error.message, 'error');
      $('paper-highlight-generate').disabled = true;
    }
  }

  async function chooseOutput() {
    try {
      const selected = await window.framepilot.paperAnimationChooseOutput();
      if (!selected) return;
      state.outputDirectory = selected;
      $('paper-highlight-output-path').textContent = selected;
      $('paper-highlight-output-path').title = selected;
      setStatus('Output folder updated. Each render will use a unique timestamped subfolder.', 'success');
    } catch (error) { setStatus(error.message, 'error'); }
  }

  async function generate() {
    const phrase = $('paper-highlight-keyword').value.trim();
    if (!phrase) { setStatus('Enter the word or phrase that should be highlighted.', 'error'); $('paper-highlight-keyword').focus(); return; }
    if (phrase.length > 100) { setStatus('Use a phrase of 100 characters or fewer.', 'error'); return; }
    setRunning(true);
    $('paper-highlight-results').replaceChildren();
    $('paper-highlight-results-title').textContent = 'Rendering…';
    $('paper-highlight-results-folder').hidden = true;
    $('paper-highlight-open-latest').hidden = true;
    $('paper-highlight-stage-video').hidden = true;
    $('paper-highlight-stage-video').removeAttribute('src');
    $('paper-highlight-stage-placeholder').hidden = false;
    $('paper-highlight-preview-error').hidden = true;
    $('paper-highlight-preview-state').textContent = 'RENDERING';
    setProgress(1, 'Starting local PaperAnimation renderer…', true);
    setStatus('Rendering locally. The first run may prepare the cached Python packages.');
    try {
      const result = await window.framepilot.paperAnimationGenerate({
        phrase,
        format: state.format,
        sound: $('paper-highlight-sound').checked,
        outputDirectory: state.outputDirectory
      });
      showResult(result);
      setProgress(100, 'Render process completed. Files are ready for review.', true);
      setStatus(`Created ${result.files.length} video${result.files.length === 1 ? '' : 's'}. Select an output to preview it.`, 'success');
    } catch (error) {
      setProgress(0, 'Render did not complete.', true);
      setStatus(error.message || 'Paper Highlight rendering failed. Open Activity & QA for details.', 'error');
      $('paper-highlight-results-title').textContent = 'No completed output';
      $('paper-highlight-preview-state').textContent = 'STYLE MOCKUP';
    } finally { setRunning(false); }
  }

  async function cancel() {
    try {
      const stopped = await window.framepilot.paperAnimationCancel();
      setStatus(stopped ? 'Cancellation requested…' : 'No active Paper Highlight render.', '');
    } catch (error) { setStatus(error.message, 'error'); }
  }

  function bind() {
    $('paper-highlight-generate')?.addEventListener('click', generate);
    $('paper-highlight-cancel')?.addEventListener('click', cancel);
    $('paper-highlight-output-folder')?.addEventListener('click', chooseOutput);
    $('paper-highlight-keyword')?.addEventListener('input', updateKeywordPreview);
    $('paper-highlight-keyword')?.addEventListener('keydown', event => { if (event.key === 'Enter' && !state.running) generate(); });
    document.querySelectorAll('[data-paper-phrase]').forEach(button => button.addEventListener('click', () => {
      $('paper-highlight-keyword').value = button.dataset.paperPhrase || '';
      updateKeywordPreview(); $('paper-highlight-keyword').focus();
    }));
    document.querySelectorAll('[data-paper-format]').forEach(button => {
      button.addEventListener('click', () => {
        if (state.running) return;
        state.format = button.dataset.paperFormat;
        document.querySelectorAll('[data-paper-format]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
        updateStageFormat();
      });
    });
    $('paper-highlight-stage-video')?.addEventListener('error', () => {
      const video = $('paper-highlight-stage-video');
      if (!video.hidden && video.currentSrc) {
        $('paper-highlight-preview-error').hidden = false;
        $('paper-highlight-preview-state').textContent = 'FILE READY · PREVIEW UNAVAILABLE';
      }
    });
    state.unsubscribe = window.framepilot.onPaperAnimationEvent(event => {
      if (event.type === 'started' || event.type === 'progress') setProgress(event.percent, event.message, true);
      if (event.type === 'log' && event.message) setStatus(event.message.slice(-1200));
      if (event.type === 'completed') setProgress(100, event.message, true);
      if (event.type === 'cancelled') setStatus(event.message, 'error');
      if (event.type === 'failed') setStatus(event.message, 'error');
    });
    updateKeywordPreview();
    updateStageFormat();
    loadInfo();
  }

  bind();
})();
