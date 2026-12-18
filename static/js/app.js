/* HLRA dashboard interactions */
(function () {
  const modal = document.getElementById('conn-modal');
  const form = document.getElementById('conn-form');
  if (!modal || !form) return;

  const title = document.getElementById('conn-modal-title');
  const eyebrow = document.getElementById('conn-modal-eyebrow');
  const submitBtn = document.getElementById('conn-submit');
  const passwordHint = document.getElementById('f-password-hint');
  const fields = {
    name: document.getElementById('f-name'),
    protocol: document.getElementById('f-protocol'),
    host: document.getElementById('f-host'),
    port: document.getElementById('f-port'),
    username: document.getElementById('f-username'),
    password: document.getElementById('f-password'),
    notes: document.getElementById('f-notes'),
  };

  function defaultPort(proto) {
    const map = window.HLRA_DEFAULT_PORTS || { ssh: 22, rdp: 3389, vnc: 5900 };
    return map[proto] || 22;
  }

  window.syncDefaultPort = function () {
    const proto = fields.protocol.value;
    if (!fields.port.dataset.touched) {
      fields.port.value = defaultPort(proto);
    } else if (!fields.port.value) {
      fields.port.value = defaultPort(proto);
    }
  };

  fields.port.addEventListener('input', function () {
    fields.port.dataset.touched = '1';
  });

  function openModal() {
    modal._returnFocus = document.activeElement;
    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    setTimeout(() => fields.name.focus(), 50);
  }

  window.closeConnModal = function () {
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    if (modal._returnFocus && typeof modal._returnFocus.focus === 'function') {
      modal._returnFocus.focus();
    }
    modal._returnFocus = null;
  };

  function trapFocus(e) {
    if (e.key !== 'Tab') return;
    const focusable = Array.from(
      modal.querySelectorAll(
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), ' +
          'textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      )
    ).filter(el => el.offsetParent !== null);
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  window.openConnModal = function () {
    form.action = '/api/connections';
    form.reset();
    fields.port.dataset.touched = '';
    fields.protocol.value = 'ssh';
    fields.port.value = defaultPort('ssh');
    title.textContent = 'Добавить подключение';
    eyebrow.textContent = 'Новое подключение';
    submitBtn.textContent = 'Сохранить';
    passwordHint.textContent = '';
    fields.password.placeholder = '••••••••';
    openModal();
  };

  window.openEditModal = function (id, name, protocol, host, port, username, notes, hasPassword) {
    form.action = '/api/connections/' + id;
    fields.name.value = name || '';
    fields.protocol.value = protocol || 'ssh';
    fields.host.value = host || '';
    fields.port.value = port || defaultPort(protocol || 'ssh');
    fields.port.dataset.touched = '1';
    fields.username.value = username || '';
    fields.password.value = '';
    fields.notes.value = notes || '';
    title.textContent = 'Редактировать подключение';
    eyebrow.textContent = 'Изменение';
    submitBtn.textContent = 'Сохранить изменения';
    passwordHint.textContent = hasPassword ? '(оставьте пустым, чтобы не менять)' : '';
    fields.password.placeholder = hasPassword ? 'Оставьте пустым' : '••••••••';
    openModal();
  };

  const newBtn = document.getElementById('btn-new-conn');
  if (newBtn) newBtn.addEventListener('click', window.openConnModal);

  document.addEventListener('keydown', function (e) {
    if (!modal.classList.contains('is-open')) return;
    trapFocus(e);
    if (e.key === 'Escape') window.closeConnModal();
  });
})();
