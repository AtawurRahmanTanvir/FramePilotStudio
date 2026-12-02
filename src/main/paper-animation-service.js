// FramePilot Studio — Paper Highlight integration
// Uses the existing PaperAnimation renderer through the application's allow-listed IPC bridge.
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const { spawn } = require('node:child_process');

function isInside(parent, candidate) {
  const relative = path.relative(path.resolve(parent), path.resolve(candidate));
  return relative === '' || (!relative.startsWith(`..${path.sep}`) && relative !== '..' && !path.isAbsolute(relative));
}

function makeSlug(value) {
  return String(value).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'phrase';
}

function getPythonCommand(appRoot, requirementsPath) {
  const configured = process.env.FRAMEPILOT_PAPER_PYTHON || process.env.FRAMEPILOT_DEV_PYTHON;
  if (configured && fs.existsSync(configured)) return { command: configured, prefix: [] };

  // The installer pre-creates the same requirements-hash cache used by upstream make.py.
  // Prefer it so a packaged app can run after setup without depending on the system py launcher.
  try {
    const requirementsHash = crypto.createHash('sha1').update(fs.readFileSync(requirementsPath)).digest('hex').slice(0, 8);
    const cacheRoot = process.env.LOCALAPPDATA || process.env.XDG_CACHE_HOME || path.join(os.homedir(), '.cache');
    const cachedPython = path.join(cacheRoot, 'paper-animation', `venv-${requirementsHash}`, process.platform === 'win32' ? 'Scripts' : 'bin', process.platform === 'win32' ? 'python.exe' : 'python');
    if (fs.existsSync(cachedPython)) return { command: cachedPython, prefix: [] };
  } catch { /* The renderer will show a clear missing-runtime error if the cache cannot be read. */ }

  const projectPython = path.join(appRoot, '.build-runtime-venv', 'Scripts', 'python.exe');
  if (process.platform === 'win32' && fs.existsSync(projectPython)) return { command: projectPython, prefix: [] };

  const packagedPython = path.join(appRoot, 'runtime', 'paper-animation', 'python.exe');
  if (process.platform === 'win32' && fs.existsSync(packagedPython)) return { command: packagedPython, prefix: [] };

  // The make.py launcher validates Python 3.11+ and can re-launch through the py launcher.
  if (process.platform === 'win32') return { command: 'py', prefix: [] };
  return { command: 'python3', prefix: [] };
}

function terminateTree(child) {
  if (!child || child.killed || !child.pid) return;
  if (process.platform === 'win32') {
    const killer = spawn('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' });
    killer.on('error', () => { try { child.kill(); } catch {} });
    return;
  }
  try { process.kill(-child.pid, 'SIGTERM'); }
  catch { try { child.kill('SIGTERM'); } catch {} }
}

function registerPaperAnimationService({ handle, app, appRoot, dialog, shell, getWindow, send }) {
  const skillRoot = path.join(appRoot, 'PaperAnimation', 'skills', 'paper-animation');
  const scriptRoot = path.join(skillRoot, 'scripts');
  const makeScript = path.join(scriptRoot, 'make.py');
  const requirements = path.join(scriptRoot, 'requirements.txt');
  const approvedOutputRoots = new Set();
  let activeChild = null;
  let cancelRequested = false;

  const defaultOutputDirectory = path.join(app.getPath('videos'), 'FramePilot Studio', 'Paper Highlight');
  fs.mkdirSync(defaultOutputDirectory, { recursive: true });
  approvedOutputRoots.add(path.resolve(defaultOutputDirectory));

  function emit(payload) {
    send('paper-animation:event', payload);
  }

  function requireText(value, label, maximum = 100) {
    if (typeof value !== 'string' || !value.trim()) throw new Error(`${label} is required.`);
    const text = value.trim();
    if (text.length > maximum) throw new Error(`${label} must be ${maximum} characters or fewer.`);
    return text;
  }

  function reserveOutputDirectory(parent, phrase) {
    const stamp = new Date().toISOString().replace(/[-:.TZ]/g, '').slice(0, 14);
    const base = `${makeSlug(phrase)}_${stamp}`;
    let candidate = path.join(parent, base);
    let suffix = 2;
    while (fs.existsSync(candidate)) candidate = path.join(parent, `${base}_${suffix++}`);
    fs.mkdirSync(candidate, { recursive: false });
    return candidate;
  }

  function runOne(python, phrase, outputDirectory, orientation, sound) {
    return new Promise((resolve, reject) => {
      if (cancelRequested) return reject(Object.assign(new Error('Paper Highlight rendering was cancelled.'), { cancelled: true }));
      const args = [...python.prefix, makeScript, phrase, outputDirectory, '--only', orientation];
      if (sound) args.push('--sound');

      let stderrTail = '';
      let stdoutTail = '';
      let settled = false;
      const child = spawn(python.command, args, {
        cwd: scriptRoot,
        detached: process.platform !== 'win32',
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
        env: {
          ...process.env,
          PYTHONUTF8: '1',
          PYTHONIOENCODING: 'utf-8',
          PYTHONDONTWRITEBYTECODE: '1'
        }
      });
      activeChild = child;

      const finish = (error, result) => {
        if (settled) return;
        settled = true;
        if (activeChild === child) activeChild = null;
        if (error) reject(error); else resolve(result);
      };

      child.stdout.setEncoding('utf8');
      child.stdout.on('data', chunk => {
        stdoutTail = (stdoutTail + chunk).slice(-6000);
        const message = String(chunk).trim();
        if (message) emit({ type: 'log', level: 'info', message });
      });
      child.stderr.setEncoding('utf8');
      child.stderr.on('data', chunk => {
        stderrTail = (stderrTail + chunk).slice(-10000);
        const message = String(chunk).trim();
        if (message) emit({ type: 'log', level: 'info', message });
      });
      child.once('error', error => finish(new Error(`Could not start Python for PaperAnimation: ${error.message}`)));
      child.once('close', code => {
        if (cancelRequested) return finish(Object.assign(new Error('Paper Highlight rendering was cancelled.'), { cancelled: true }));
        if (code !== 0) {
          const detail = (stderrTail || stdoutTail).trim().split(/\r?\n/).slice(-8).join('\n');
          return finish(new Error(detail || `PaperAnimation exited with code ${code}. Check that Python 3.11+ and the required packages are installed.`));
        }
        const slug = makeSlug(phrase);
        const spec = orientation === 'reel'
          ? { label: 'Vertical 9:16', filename: `${slug}_reel_2160x3840_60fps.mp4`, width: 2160, height: 3840 }
          : { label: 'Landscape 16:9', filename: `${slug}_youtube_3840x2160_60fps.mp4`, width: 3840, height: 2160 };
        const output = path.join(outputDirectory, spec.filename);
        if (!fs.existsSync(output) || !fs.statSync(output).isFile()) {
          return finish(new Error(`Renderer completed but the expected output was not found: ${output}`));
        }
        finish(null, { ...spec, path: output, size: fs.statSync(output).size });
      });
    });
  }

  handle('paper-animation:info', () => {
    const python = getPythonCommand(appRoot, requirements);
    return {
      available: fs.existsSync(makeScript) && fs.existsSync(requirements),
      scriptPath: makeScript,
      pythonCommand: python.command,
      pythonLabel: path.isAbsolute(python.command) ? path.basename(python.command) : `${python.command} (Python 3.11+)`,
      outputDirectory: defaultOutputDirectory,
      firstRunNote: 'The first render may download and cache approximately 250 MB of Python packages.'
    };
  });

  handle('paper-animation:choose-output', async () => {
    const result = await dialog.showOpenDialog(getWindow(), {
      title: 'Choose Paper Highlight output folder',
      defaultPath: defaultOutputDirectory,
      properties: ['openDirectory', 'createDirectory']
    });
    if (result.canceled || !result.filePaths?.length) return null;
    const selected = path.resolve(result.filePaths[0]);
    approvedOutputRoots.add(selected);
    return selected;
  });

  handle('paper-animation:generate', async (_event, input = {}) => {
    if (activeChild) throw new Error('A Paper Highlight render is already running. Wait for it to finish or cancel it.');
    if (!fs.existsSync(makeScript) || !fs.existsSync(requirements)) {
      throw new Error(`PaperAnimation source is missing. Expected: ${makeScript}`);
    }

    const phrase = requireText(input.phrase, 'Keyword or phrase');
    const format = ['both', 'vertical', 'horizontal'].includes(input.format) ? input.format : 'both';
    const sound = input.sound === true;
    const outputRoot = path.resolve(requireText(input.outputDirectory || defaultOutputDirectory, 'Output folder', 4000));
    if (!approvedOutputRoots.has(outputRoot)) throw new Error('Choose the output folder using the Paper Highlight folder picker first.');
    fs.mkdirSync(outputRoot, { recursive: true });

    const outputDirectory = reserveOutputDirectory(outputRoot, phrase);
    cancelRequested = false;
    const python = getPythonCommand(appRoot, requirements);
    const orientations = format === 'both' ? ['reel', 'youtube'] : [format === 'vertical' ? 'reel' : 'youtube'];
    const files = [];

    emit({ type: 'started', message: 'Paper Highlight render started.', outputDirectory, percent: 1 });
    try {
      for (let index = 0; index < orientations.length; index++) {
        const orientation = orientations[index];
        const start = 8 + Math.round((index / orientations.length) * 78);
        emit({ type: 'progress', percent: start, message: orientation === 'reel' ? 'Rendering vertical 9:16 video…' : 'Rendering landscape 16:9 video…' });
        const file = await runOne(python, phrase, outputDirectory, orientation, sound);
        files.push(file);
        emit({ type: 'progress', percent: 8 + Math.round(((index + 1) / orientations.length) * 85), message: `${file.label} render verified.` });
      }

      approvedOutputRoots.add(outputRoot);
      const resultFiles = files.map(file => {
        const relative = path.relative(outputRoot, file.path).split(path.sep).map(encodeURIComponent).join('/');
        return { ...file, previewUrl: `framepilot://paper-output/${relative}` };
      });
      const result = { phrase, outputDirectory, outputRoot, files: resultFiles, sound };
      emit({ type: 'completed', percent: 100, message: 'Newspaper highlight video(s) rendered and checked.', result });
      return result;
    } catch (error) {
      if (error.cancelled || cancelRequested) {
        emit({ type: 'cancelled', message: 'Paper Highlight render cancelled.' });
        throw new Error('Paper Highlight rendering was cancelled.');
      }
      emit({ type: 'failed', message: error.message });
      throw error;
    } finally {
      activeChild = null;
      cancelRequested = false;
    }
  });

  handle('paper-animation:cancel', () => {
    if (!activeChild) return false;
    cancelRequested = true;
    terminateTree(activeChild);
    return true;
  });

  handle('paper-animation:open-folder', async (_event, rawPath) => {
    const target = path.resolve(requireText(rawPath, 'Folder path', 4000));
    const approved = [...approvedOutputRoots].some(root => isInside(root, target));
    if (!approved || !fs.existsSync(target) || !fs.statSync(target).isDirectory()) {
      throw new Error('The selected Paper Highlight output folder is unavailable or not part of this session.');
    }
    const error = await shell.openPath(target);
    if (error) throw new Error(error);
    return true;
  });

  return {
    terminate() {
      if (!activeChild) return false;
      cancelRequested = true;
      terminateTree(activeChild);
      return true;
    },
    resolvePreviewPath(relativePath) {
      const decoded = String(relativePath || '').replace(/^[/\\]+/, '');
      if (!decoded || path.isAbsolute(decoded)) return null;
      for (const root of approvedOutputRoots) {
        const candidate = path.resolve(root, decoded);
        if (!isInside(root, candidate) || path.extname(candidate).toLowerCase() !== '.mp4') continue;
        if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) return candidate;
      }
      return null;
    }
  };
}

module.exports = { registerPaperAnimationService };
