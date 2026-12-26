// FramePilot Studio — Paper Highlight simple workspace
// Keeps the existing local PaperAnimation renderer and FramePilot IPC contract.
(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const state = {
    format: 'both',
    outputDirectory: '',
    running: false,
    unsubscribe: null
  };

  function setStatus(message, kind = '') {
    const node = $('paper-highlight-status');
    if (!node) return;
    node.textContent = message || '';
    node.className = `ph-status-message${kind ? ` is-${kind}` : ''}`;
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
    ['paper-highlight-generate', 'paper-highlight-keyword', 'paper-highlight-output-folder', 'paper-highlight-sound', 'paper-highlight-format']
      .forEach(id => {
        const node = $(id);
        if (node) node.disabled = running;
      });
    $('paper-highlight-cancel').hidden = !running;
  }

  function formatBytes(value) {
    const bytes = Number(value);
    if (!Number.isFinite(bytes)) return '';
    if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
    return `${bytes} B`;
  }

  function makeResultRow(file, folder) {
    const row = document.createElement('div');
    row.className = 'file-field ph-output-file';

    const icon = document.createElement('div');
    icon.className = 'file-field-icon csv-file';
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML = '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/></svg>';

    const copy = document.createElement('div');
    copy.className = 'file-field-copy';
    const name = document.createElement('strong');
    name.textContent = file.label || file.name || 'Newspaper animation';
    const meta = document.createElement('span');
    const dimensions = file.width && file.height ? `${file.width} × ${file.height}` : 'MP4 video';
    const size = formatBytes(file.size);
    meta.textContent = [dimensions, size].filter(Boolean).join(' · ');
    const filePath = document.createElement('small');
    filePath.textContent = file.path || '';
    filePath.title = file.path || '';
    copy.append(name, meta, filePath);

    const actions = document.createElement('div');
    actions.className = 'ph-file-actions';

    const copyButton = document.createElement('button');
    copyButton.type = 'button';
    copyButton.className = 'outline-button';
    copyButton.textContent = 'Copy path';
    copyButton.addEventListener('click', async () => {
      try {
        await window.framepilot.copyPath(file.path);
        setStatus('File path copied.', 'success');
      } catch (error) {
        setStatus(error.message || 'Could not copy the file path.', 'error');
      }
    });

    const openButton = document.createElement('button');
    openButton.type = 'button';
    openButton.className = 'outline-button';
    openButton.textContent = 'Open folder';
    openButton.addEventListener('click', async () => {
      try {
        await window.framepilot.paperAnimationOpenFolder(folder);
      } catch (error) {
        setStatus(error.message || 'Could not open the output folder.', 'error');
      }
    });

    actions.append(copyButton, openButton);
    row.append(icon, copy, actions);
    return row;
  }

  function showResult(result) {
    const panel = $('paper-highlight-results-panel');
    const list = $('paper-highlight-results');
    list.replaceChildren();

    if (!result?.files?.length) {
      $('paper-highlight-results-title').textContent = 'No output files were returned';
      $('paper-highlight-results-folder').textContent = '';
      $('paper-highlight-open-latest').hidden = true;
      panel.hidden = false;
      return;
    }

    result.files.forEach(file => list.append(makeResultRow(file, result.outputDirectory)));
    $('paper-highlight-results-title').textContent = `${result.files.length} video${result.files.length === 1 ? '' : 's'} ready`;
    $('paper-highlight-results-folder').textContent = result.outputDirectory || state.outputDirectory;
    $('paper-highlight-results-folder').title = result.outputDirectory || state.outputDirectory;
    $('paper-highlight-open-latest').hidden = false;
    $('paper-highlight-open-latest').onclick = async () => {
      try {
        await window.framepilot.paperAnimationOpenFolder(result.outputDirectory || state.outputDirectory);
      } catch (error) {
        setStatus(error.message || 'Could not open the output folder.', 'error');
      }
    };
    panel.hidden = false;
  }

  async function loadInfo() {
    try {
      const info = await window.framepilot.paperAnimationInfo();
      if (!info.available) {
        throw new Error(`PaperAnimation renderer files were not found: ${info.scriptPath || 'unknown path'}`);
      }
      if (!state.outputDirectory) state.outputDirectory = info.outputDirectory || '';
      $('paper-highlight-output-path').textContent = state.outputDirectory || 'Default output folder';
      $('paper-highlight-output-path').title = state.outputDirectory;
      $('paper-highlight-generate').disabled = false;
      setStatus(`Ready · ${info.pythonLabel || 'Local Python renderer'}.`, 'success');
    } catch (error) {
      $('paper-highlight-generate').disabled = true;
      setStatus(error.message || 'PaperAnimation renderer is unavailable.', 'error');
    }
  }

  async function chooseOutput() {
    try {
      const selected = await window.framepilot.paperAnimationChooseOutput();
      if (!selected) return;
      state.outputDirectory = selected;
      $('paper-highlight-output-path').textContent = selected;
      $('paper-highlight-output-path').title = selected;
      setStatus('Output folder updated.', 'success');
    } catch (error) {
      setStatus(error.message || 'Could not change the output folder.', 'error');
    }
  }

  async function generate() {
    const phrase = $('paper-highlight-keyword').value.trim();
    if (!phrase) {
      setStatus('Enter a word or phrase to highlight.', 'error');
      $('paper-highlight-keyword').focus();
      return;
    }
    if (phrase.length > 100) {
      setStatus('Use 100 characters or fewer.', 'error');
      return;
    }

    setRunning(true);
    $('paper-highlight-results-panel').hidden = true;
    setProgress(1, 'Starting PaperAnimation…', true);
    setStatus('Rendering locally…');

    try {
      const result = await window.framepilot.paperAnimationGenerate({
        phrase,
        format: $('paper-highlight-format').value,
        sound: $('paper-highlight-sound').checked,
        outputDirectory: state.outputDirectory
      });
      showResult(result);
      setProgress(100, 'Render complete.', false);
      setStatus(`Created ${result.files.length} video${result.files.length === 1 ? '' : 's'}.`, 'success');
    } catch (error) {
      setProgress(0, 'Render failed.', false);
      setStatus(error.message || 'Paper Highlight rendering failed. Check Activity & QA for details.', 'error');
    } finally {
      setRunning(false);
    }
  }

  async function cancel() {
    try {
      const stopped = await window.framepilot.paperAnimationCancel();
      setStatus(stopped ? 'Cancellation requested…' : 'No active Paper Highlight render.');
    } catch (error) {
      setStatus(error.message || 'Could not cancel the render.', 'error');
    }
  }

  function bind() {
    $('paper-highlight-generate')?.addEventListener('click', generate);
    $('paper-highlight-cancel')?.addEventListener('click', cancel);
    $('paper-highlight-output-folder')?.addEventListener('click', chooseOutput);
    $('paper-highlight-format')?.addEventListener('change', event => {
      state.format = event.target.value;
    });
    $('paper-highlight-keyword')?.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !state.running) generate();
    });

    state.unsubscribe = window.framepilot.onPaperAnimationEvent(event => {
      if (event.type === 'started' || event.type === 'progress') {
        setProgress(event.percent, event.message, true);
      }
      if (event.type === 'log' && event.message) setStatus(event.message.slice(-500));
      if (event.type === 'failed') setStatus(event.message || 'Rendering failed.', 'error');
      if (event.type === 'cancelled') setStatus(event.message || 'Render cancelled.', 'error');
    });

    loadInfo();
  }

  bind();
})();
