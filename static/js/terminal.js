/* HLRA SSH terminal client (xterm.js + websocket) */
(function () {
  const cfg = window.HLRA_SESSION;
  if (!cfg || cfg.type !== 'ssh') return;

  const statusEl = document.getElementById('session-status');
  const statusText = document.getElementById('session-status-text');
  const termContainer = document.getElementById('terminal');
  const wrap = document.getElementById('terminal-wrap');
  const reconnectBtn = document.getElementById('btn-reconnect');
  const fsBtn = document.getElementById('btn-fullscreen');

  function setStatus(state, text) {
    statusEl.querySelector('.status-dot').className = 'status-dot status-' + state;
    statusText.textContent = text;
  }

  function wsUrl(path) {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    return proto + '//' + location.host + path;
  }

  const term = new Terminal({
    cursorBlink: true,
    fontSize: 14,
    fontFamily: "'Cascadia Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Consolas, monospace",
    theme: {
      background: '#0a0f14',
      foreground: '#d7e3ef',
      cursor: '#7ee2b8',
      selectionBackground: 'rgba(79, 140, 255, 0.28)',
      black: '#0f1720',
      red: '#ff7b7b',
      green: '#56dba0',
      yellow: '#f2c86a',
      blue: '#6aa0ff',
      magenta: '#c79af5',
      cyan: '#7ad7e3',
      white: '#d7e3ef',
      brightBlack: '#6f8194',
      brightRed: '#ff9a9a',
      brightGreen: '#7ee8b8',
      brightYellow: '#ffd98a',
      brightBlue: '#96beff',
      brightMagenta: '#dab7ff',
      brightCyan: '#a3e9f1',
      brightWhite: '#f2f7fb',
    },
    allowProposedApi: false,
    scrollback: 5000,
    convertEol: false,
  });

  const fitAddon = new FitAddon.FitAddon();
  term.loadAddon(fitAddon);
  try {
    const webLinks = new WebLinksAddon.WebLinksAddon();
    term.loadAddon(webLinks);
  } catch (e) { /* optional */ }

  term.open(termContainer);
  fitAddon.fit();
  term.focus();

  let socket = null;
  let manuallyClosed = false;

  function connect() {
    manuallyClosed = false;
    setStatus('connecting', 'Подключение...');
    const cols = term.cols;
    const rows = term.rows;
    const url = wsUrl(cfg.wsPath + '?cols=' + cols + '&rows=' + rows);
    socket = new WebSocket(url);
    socket.binaryType = 'arraybuffer';

    socket.addEventListener('open', function () {
      setStatus('ok', 'Подключено');
      fitAddon.fit();
      sendResize();
      term.focus();
    });

    socket.addEventListener('message', function (ev) {
      if (typeof ev.data === 'string') {
        // Control/status messages from server
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === 'error') {
            setStatus('error', msg.message || 'Ошибка');
            term.writeln('\r\n\x1b[31m' + (msg.message || 'Ошибка') + '\x1b[0m');
            return;
          }
          if (msg.type === 'status') {
            if (msg.message === 'connected') setStatus('ok', 'Подключено');
            return;
          }
        } catch (e) {
          // Not JSON, write as text
          term.write(ev.data);
          return;
        }
        return;
      }
      // Binary data (terminal output)
      const bytes = new Uint8Array(ev.data);
      term.write(bytes);
    });

    socket.addEventListener('close', function (ev) {
      if (manuallyClosed) return;
      if (ev.code === 4401) setStatus('error', 'Не авторизован');
      else if (ev.code === 4404) setStatus('error', 'Подключение не найдено');
      else setStatus('error', 'Отключено');
    });

    socket.addEventListener('error', function () {
      setStatus('error', 'Ошибка соединения');
    });
  }

  function sendResize() {
    if (!socket || socket.readyState !== WebSocket.OPEN) return;
    socket.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }));
  }

  term.onData(function (data) {
    if (!socket || socket.readyState !== WebSocket.OPEN) return;
    socket.send(data);
  });

  // Handle binary-friendly paste via terminal (xterm handles paste by default).
  // Ensure keyboard shortcuts are captured by the terminal when focused.
  term.attachCustomKeyEventHandler(function (ev) {
    // Let F11 be handled by our fullscreen handler.
    if (ev.key === 'F11') return false;
    // Allow Ctrl+Shift+C/V for copy/paste to work naturally in browser/xterm.
    return true;
  });

  let resizeTimer = null;
  window.addEventListener('resize', function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      fitAddon.fit();
      sendResize();
    }, 100);
  });

  reconnectBtn.addEventListener('click', function () {
    manuallyClosed = true;
    if (socket) try { socket.close(); } catch (e) {}
    term.reset();
    connect();
  });

  async function toggleFullscreen() {
    if (!document.fullscreenElement) {
      await wrap.requestFullscreen().catch(() => {});
    } else {
      await document.exitFullscreen().catch(() => {});
    }
  }
  fsBtn.addEventListener('click', toggleFullscreen);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'F11') {
      e.preventDefault();
      toggleFullscreen();
    }
  });
  document.addEventListener('fullscreenchange', function () {
    fsBtn.querySelector('.btn-label').textContent = document.fullscreenElement ? 'Выйти из полноэкранного' : 'Полный экран';
    setTimeout(function () { fitAddon.fit(); sendResize(); term.focus(); }, 100);
  });

  window.addEventListener('beforeunload', function () {
    manuallyClosed = true;
    if (socket) try { socket.close(); } catch (e) {}
  });

  connect();
})();
