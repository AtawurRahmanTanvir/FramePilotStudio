// FramePilot Studio — Paper Highlight workspace
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const state = { format: 'both', outputDirectory: '', running: false, result: null, unsubscribe: null };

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
    $('paper-highlight-progress-fill').style.width = `${Math.max(0, Math.min(100, Number(percent) || 0))}%`;
    $('paper-highlight-progress-number').textContent = `${Math.round(Math.max(0, Math.min(100, Number(percent) || 0)))}%`;
    $('paper-highlight-progress-label').textContent = message || 'Preparing…';
  }

  function setRunning(running) {
    state.running = running;
    $('paper-highlight-generate').disabled = running;
    $('paper-highlight-cancel').hidden = !running;
    $('paper-highlight-keyword').disabled = running;
    $('paper-highlight-output-folder').disabled = running;
    $('paper-highlight-sound').disabled = running;
    document.querySelectorAll('[data-paper-format]').forEach(button => { button.disabled = running; });
  }

  function formatBytes(value) {
    if (!Number.isFinite(value)) return '';
    if (value >= 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
    return `${Math.round(value / 1024)} KB`;
  }

  function makeResultCard(file, folder) {
    const card = document.createElement('article');
    card.className = 'paper-highlight-result';
    const head = document.createElement('div');
    head.className = 'paper-highlight-result-head';
    const title = document.createElement('strong');
    title.textContent = file.label;
    const meta = document.createElement('span');
    meta.textContent = `${file.width} × ${file.height} · 60 FPS · ${formatBytes(file.size)}`;
    head.append(title, meta);

    const video = document.createElement('video');
    video.className = 'paper-highlight-video';
    video.controls = true;
    video.preload = 'metadata';
    video.src = file.previewUrl;
    video.playsInline = true;

    const path = document.createElement('div');
    path.className = 'paper-highlight-result-path';
    path.textContent = file.path;

    const actions = document.createElement('div');
    actions.className = 'paper-highlight-result-actions';
    const open = document.createElement('button');
    open.className = 'paper-highlight-secondary';
    open.type = 'button';
    open.textContent = 'Open output folder';
    open.addEventListener('click', async () => {
      try { await window.framepilot.paperAnimationOpenFolder(folder); }
      catch (error) { setStatus(error.message, 'error'); }
    });
    const copy = document.createElement('button');
    copy.className = 'paper-highlight-secondary';
    copy.type = 'button';
    copy.textContent = 'Copy file path';
    copy.addEventListener('click', async () => {
      try { await window.framepilot.copyPath(file.path); setStatus('Output path copied to clipboard.', 'success'); }
      catch (error) { setStatus(error.message, 'error'); }
    });
    actions.append(open, copy);
    card.append(head, video, path, actions);
    return card;
  }

  function showResult(result) {
    state.result = result;
    const results = $('paper-highlight-results');
    results.replaceChildren();
    if (!result?.files?.length) {
      results.innerHTML = '<div class="paper-highlight-preview-empty"><div><div class="preview-icon">▧</div><strong>No output files returned</strong><p>Check the Activity &amp; QA log.</p></div></div>';
      return;
    }
    result.files.forEach(file => results.append(makeResultCard(file, result.outputDirectory)));
    $('paper-highlight-results-title').textContent = `${result.files.length} video${result.files.length === 1 ? '' : 's'} ready`;
    $('paper-highlight-results-folder').textContent = result.outputDirectory;
    $('paper-highlight-results-folder').title = result.outputDirectory;
    $('paper-highlight-open-latest').hidden = false;
    $('paper-highlight-open-latest').onclick = async () => {
      try { await window.framepilot.paperAnimationOpenFolder(result.outputDirectory); }
      catch (error) { setStatus(error.message, 'error'); }
    };
  }

  async function loadInfo() {
    try {
      const info = await window.framepilot.paperAnimationInfo();
      if (!info.available) throw new Error(`PaperAnimation renderer files were not found: ${info.scriptPath}`);
      if (!state.outputDirectory) state.outputDirectory = info.outputDirectory;
      $('paper-highlight-output-path').textContent = state.outputDirectory;
      $('paper-highlight-output-path').title = state.outputDirectory;
      $('paper-highlight-engine-state').textContent = `Renderer found · ${info.pythonLabel}`;
      $('paper-highlight-first-run-note').textContent = info.firstRunNote;
      setStatus('Ready. Enter a word or phrase to create a newspaper highlight hook.', 'success');
    } catch (error) {
      $('paper-highlight-engine-state').textContent = 'Renderer unavailable';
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
      setStatus('Output folder updated. New renders will be saved in a unique subfolder.', 'success');
    } catch (error) { setStatus(error.message, 'error'); }
  }

  async function generate() {
    const phrase = $('paper-highlight-keyword').value.trim();
    if (!phrase) { setStatus('Enter the word or phrase that should be highlighted.', 'error'); $('paper-highlight-keyword').focus(); return; }
    if (phrase.length > 100) { setStatus('Use a phrase of 100 characters or fewer.', 'error'); return; }
    setRunning(true);
    $('paper-highlight-results').replaceChildren();
    $('paper-highlight-results-title').textContent = 'Rendering…';
    $('paper-highlight-open-latest').hidden = true;
    setProgress(1, 'Starting local PaperAnimation renderer…', true);
    setStatus('The renderer will create the selected format(s). The first run may install its local Python packages.');
    try {
      const result = await window.framepilot.paperAnimationGenerate({
        phrase,
        format: state.format,
        sound: $('paper-highlight-sound').checked,
        outputDirectory: state.outputDirectory
      });
      showResult(result);
      setProgress(100, 'Rendering complete. Output verification passed.', true);
      setStatus(`Created ${result.files.length} video${result.files.length === 1 ? '' : 's'} successfully.`, 'success');
    } catch (error) {
      setProgress(0, 'Render did not complete.', true);
      setStatus(error.message || 'Paper Highlight rendering failed. Open the Activity & QA log for details.', 'error');
      $('paper-highlight-results-title').textContent = 'No completed output';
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
    $('paper-highlight-keyword')?.addEventListener('keydown', event => { if (event.key === 'Enter' && !state.running) generate(); });
    document.querySelectorAll('[data-paper-format]').forEach(button => {
      button.addEventListener('click', () => {
        state.format = button.dataset.paperFormat;
        document.querySelectorAll('[data-paper-format]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
      });
    });
    state.unsubscribe = window.framepilot.onPaperAnimationEvent(event => {
      if (event.type === 'started') setProgress(event.percent, event.message, true);
      if (event.type === 'progress') setProgress(event.percent, event.message, true);
      if (event.type === 'log' && event.message) setStatus(event.message.slice(-1200));
      if (event.type === 'completed') setProgress(100, event.message, true);
      if (event.type === 'cancelled') setStatus(event.message, 'error');
      if (event.type === 'failed') setStatus(event.message, 'error');
    });
    loadInfo();
  }

  bind();
})();
