/* HLRA user management interactions */
(function () {
  const userModal = document.getElementById('user-modal');
  const userForm = document.getElementById('user-form');
  const resetModal = document.getElementById('reset-modal');
  const resetForm = document.getElementById('reset-form');
  if (!userModal || !userForm || !resetModal || !resetForm) return;

  const username = document.getElementById('u-username');
  const connectionsInput = document.getElementById('u-connections');
  const list = document.getElementById('user-conn-list');
  const resetUserId = document.getElementById('r-user-id');
  const resetPassword = document.getElementById('r-password');
  const resetLabel = document.getElementById('reset-user-label');
  const defaults = { ssh: 22, rdp: 3389, vnc: 5900 };

  function anyModalOpen() {
    return userModal.classList.contains('is-open') || resetModal.classList.contains('is-open');
  }

  function openModal(modal) {
    modal._returnFocus = document.activeElement;
    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
  }

  function closeModal(modal) {
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden', 'true');
    if (!anyModalOpen()) document.body.style.overflow = '';
    if (modal._returnFocus && typeof modal._returnFocus.focus === 'function') {
      modal._returnFocus.focus();
    }
    modal._returnFocus = null;
  }

  function trapFocus(e, modal) {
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

  function connectionRow(index) {
    return `
      <div class="user-conn-item" data-conn-index="${index}">
        <div class="user-conn-item-top">
          <strong>Подключение ${index + 1}</strong>
          <button class="icon-btn" type="button" data-action="remove-user-conn" title="Удалить" aria-label="Удалить подключение ${index + 1}">
            <svg aria-hidden="true" focusable="false" width="16" height="16" viewBox="0 0 24 24" fill="none"><path d="M6 7h12l-1 13H7L6 7Zm3-3h6l1 3H8l1-3Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>
          </button>
        </div>
        <div class="form-row">
          <label class="field"><span class="field-label">Название</span><input class="input" data-c-name required maxlength="120" placeholder="Например, Домашний сервер" /></label>
          <label class="field"><span class="field-label">Протокол</span><select class="input" data-c-protocol>${Object.keys(defaults).map(p => `<option value="${p}">${p.toUpperCase()}</option>`).join('')}</select></label>
        </div>
        <div class="form-row">
          <label class="field"><span class="field-label">Хост / IP</span><input class="input" data-c-host required maxlength="255" placeholder="192.168.1.10" /></label>
          <label class="field"><span class="field-label">Порт</span><input class="input" data-c-port type="number" min="1" max="65535" value="22" /></label>
        </div>
        <div class="form-row">
          <label class="field"><span class="field-label">Имя пользователя</span><input class="input" data-c-username maxlength="128" /></label>
          <label class="field"><span class="field-label">Пароль</span><input class="input" data-c-password type="password" maxlength="512" autocomplete="new-password" /></label>
        </div>
        <label class="field"><span class="field-label">Заметки</span><textarea class="input input-textarea" data-c-notes rows="2" maxlength="4000"></textarea></label>
      </div>`;
  }

  function reindexConnections() {
    Array.from(list.children).forEach((row, index) => {
      row.dataset.connIndex = index;
      const label = row.querySelector('strong');
      const removeBtn = row.querySelector('[data-action="remove-user-conn"]');
      if (label) label.textContent = `Подключение ${index + 1}`;
      if (removeBtn) removeBtn.setAttribute('aria-label', `Удалить подключение ${index + 1}`);
      const protocol = row.querySelector('[data-c-protocol]');
      const port = row.querySelector('[data-c-port]');
      if (protocol && port && !port.dataset.touched) port.value = defaults[protocol.value] || 22;
    });
  }

  function removeConnection(row) {
    if (!row) return;
    row.remove();
    reindexConnections();
  }

  window.addUserConnection = function () {
    list.insertAdjacentHTML('beforeend', connectionRow(list.children.length));
    reindexConnections();
  };

  window.removeUserConnection = function (index) {
    removeConnection(list.querySelector(`[data-conn-index="${index}"]`));
  };

  window.openUserModal = function () {
    userForm.reset();
    list.innerHTML = '';
    connectionsInput.value = '[]';
    openModal(userModal);
    setTimeout(() => username.focus(), 50);
  };

  window.closeUserModal = function () {
    closeModal(userModal);
  };

  window.openResetModal = function (id, name) {
    resetForm.action = `/api/users/${id}/reset-password`;
    resetForm.reset();
    resetUserId.value = String(id);
    resetLabel.textContent = `Новый пароль для пользователя ${name}`;
    openModal(resetModal);
    setTimeout(() => resetPassword.focus(), 50);
  };

  window.closeResetModal = function () {
    closeModal(resetModal);
  };

  userForm.addEventListener('submit', function () {
    const values = Array.from(list.children).map(row => ({
      name: row.querySelector('[data-c-name]').value.trim(),
      protocol: row.querySelector('[data-c-protocol]').value,
      host: row.querySelector('[data-c-host]').value.trim(),
      port: Number(row.querySelector('[data-c-port]').value) || 0,
      username: row.querySelector('[data-c-username]').value.trim(),
      password: row.querySelector('[data-c-password]').value,
      notes: row.querySelector('[data-c-notes]').value.trim(),
    })).filter(item => item.name && item.host && item.port > 0);
    connectionsInput.value = JSON.stringify(values);
  });

  list.addEventListener('click', function (e) {
    const button = e.target.closest('[data-action="remove-user-conn"]');
    if (button) removeConnection(button.closest('.user-conn-item'));
  });

  list.addEventListener('input', function (e) {
    if (e.target.matches('[data-c-port]')) e.target.dataset.touched = '1';
  });

  list.addEventListener('change', function (e) {
    if (!e.target.matches('[data-c-protocol]')) return;
    const row = e.target.closest('.user-conn-item');
    const port = row && row.querySelector('[data-c-port]');
    if (port && !port.dataset.touched) port.value = defaults[e.target.value] || 22;
  });

  document.addEventListener('keydown', function (e) {
    if (userModal.classList.contains('is-open')) {
      trapFocus(e, userModal);
      if (e.key === 'Escape') closeModal(userModal);
    }
    if (resetModal.classList.contains('is-open')) {
      trapFocus(e, resetModal);
      if (e.key === 'Escape') closeModal(resetModal);
    }
  });
})();
