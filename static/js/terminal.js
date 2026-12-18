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
      // Monokai Classic
      background: '#272822',
      foreground: '#f8f8f2',
      cursor: '#f8f8f2',
      selectionBackground: 'rgba(174, 129, 255, 0.3)',
      black: '#272822',
      red: '#f92672',
      green: '#a6e22e',
      yellow: '#e6db74',
      blue: '#66d9ef',
      magenta: '#ae81ff',
      cyan: '#66d9ef',
      white: '#f8f8f2',
      brightBlack: '#75715e',
      brightRed: '#f92672',
      brightGreen: '#a6e22e',
      brightYellow: '#e6db74',
      brightBlue: '#66d9ef',
      brightMagenta: '#ae81ff',
      brightCyan: '#66d9ef',
      brightWhite: '#f9f8f5',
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
    const current = new WebSocket(url);
    socket = current;
    current.binaryType = 'arraybuffer';

    current.addEventListener('open', function () {
      if (socket !== current) return;
      setStatus('ok', 'Подключено');
      fitAddon.fit();
      sendResize();
      term.focus();
    });

    current.addEventListener('message', function (ev) {
      if (socket !== current) return;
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

    current.addEventListener('close', function (ev) {
      // Ignore late events from a socket that was replaced by a reconnect.
      if (socket !== current || manuallyClosed) return;
      if (ev.code === 4401) setStatus('error', 'Не авторизован');
      else if (ev.code === 4404) setStatus('error', 'Подключение не найдено');
      else setStatus('error', 'Отключено');
    });

    current.addEventListener('error', function () {
      if (socket !== current) return;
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
