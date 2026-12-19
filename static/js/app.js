/* HLRA dashboard interactions */
(function () {
  const ui = window.HLRA && window.HLRA.ui;
  const modal = document.getElementById('conn-modal');
  const form = document.getElementById('conn-form');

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
    if (!fields.protocol || !fields.port) return;
    const proto = fields.protocol.value;
    if (!fields.port.dataset.touched) {
      fields.port.value = defaultPort(proto);
    } else if (!fields.port.value) {
      fields.port.value = defaultPort(proto);
    }
  };

  if (fields.port) {
    fields.port.addEventListener('input', function () {
      fields.port.dataset.touched = '1';
    });
  }

  function openModal() {
    if (ui && modal) ui.openModal(modal, fields.name);
  }

  window.closeConnModal = function () {
    if (ui && modal) ui.closeModal(modal);
  };

  window.openConnModal = function () {
    if (!form) return;
    form.action = '/api/connections';
    form.reset();
    fields.port.dataset.touched = '';
    fields.protocol.value = 'ssh';
    fields.protocol.dispatchEvent(new Event('change', { bubbles: true }));
    fields.port.value = defaultPort('ssh');
    title.textContent = 'Добавить подключение';
    eyebrow.textContent = 'Новое подключение';
    submitBtn.textContent = 'Сохранить';
    passwordHint.textContent = '';
    fields.password.placeholder = '••••••••';
    openModal();
  };

  window.openEditModal = function (id, name, protocol, host, port, username, notes, hasPassword) {
    if (!form) return;
    form.action = '/api/connections/' + id;
    fields.name.value = name || '';
    fields.protocol.value = protocol || 'ssh';
    fields.protocol.dispatchEvent(new Event('change', { bubbles: true }));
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

  // Search/filter connections on the dashboard.
  const searchInput = document.getElementById('conn-search');
  const grid = document.getElementById('conn-grid');
  if (searchInput && grid) {
    const cards = Array.from(grid.querySelectorAll('.conn-card[data-id]'));
    const empty = document.createElement('div');
    empty.className = 'conn-search-empty';
    empty.hidden = true;
    empty.innerHTML = '<h3>Ничего не найдено</h3><p>Попробуйте изменить запрос.</p>';
    grid.insertAdjacentElement('afterend', empty);

    function normalize(value) {
      return String(value || '')
        .toLowerCase()
        .replace(/ё/g, 'е')
        .trim();
    }

    function applyFilter() {
      const query = normalize(searchInput.value);
      const terms = query ? query.split(/\s+/).filter(Boolean) : [];
      let visible = 0;
      cards.forEach(function (card) {
        const haystack = normalize(
          [card.dataset.name, card.dataset.protocol, card.dataset.host, card.dataset.username, card.dataset.notes].join(' ')
        );
        const match = terms.every(function (term) { return haystack.indexOf(term) !== -1; });
        card.hidden = !match;
        card.style.display = match ? '' : 'none';
        if (match) visible += 1;
      });
      empty.hidden = visible !== 0;
      grid.style.display = visible === 0 ? 'none' : '';
    }

    searchInput.addEventListener('input', applyFilter);
    searchInput.addEventListener('search', applyFilter);
    applyFilter();
  }

  // Themed delete confirmation. The form still submits normally when confirmed.
  document.querySelectorAll('form[data-confirm-delete]').forEach(function (formToConfirm) {
    formToConfirm.addEventListener('submit', function (event) {
      event.preventDefault();
      const name = formToConfirm.dataset.connName || 'это подключение';
      const confirmFn =
        window.hlraConfirm ||
        function (options) {
          return Promise.resolve(window.confirm(options.message));
        };
      confirmFn({
        title: 'Удалить подключение?',
        message: 'Подключение «' + name + '» будет удалено. Это действие нельзя отменить.',
        confirmLabel: 'Удалить',
        danger: true,
      }).then(function (confirmed) {
        if (confirmed) formToConfirm.submit();
      });
    });
  });
})();
