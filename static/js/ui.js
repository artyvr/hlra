/* HLRA shared UI: themed dialogs and select menus. */
(function () {
  const FOCUSABLE =
    'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), ' +
    'textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

  function visible(element) {
    return element.offsetParent !== null || element === document.activeElement;
  }

  function openModal(modal, focusTarget) {
    if (!modal || modal.classList.contains('is-open')) return;
    modal._returnFocus = document.activeElement;
    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.classList.add('modal-open');
    window.setTimeout(function () {
      const target =
        typeof focusTarget === 'string'
          ? modal.querySelector(focusTarget)
          : focusTarget || modal.querySelector(FOCUSABLE);
      const candidates = Array.from(
        modal.querySelectorAll(FOCUSABLE)
      ).filter(visible);
      const fallback = candidates.length ? candidates[0] : modal;
      const node = target && visible(target) ? target : fallback;
      if (node && typeof node.focus === 'function') node.focus();
    }, 30);
  }

  function closeModal(modal, options) {
    if (!modal || !modal.classList.contains('is-open')) return;
    const settings = options || {};
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden', 'true');
    if (!document.querySelector('.modal.is-open')) {
      document.body.classList.remove('modal-open');
    }
    const returnFocus = modal._returnFocus;
    modal._returnFocus = null;
    if (
      !settings.skipFocus &&
      returnFocus &&
      document.contains(returnFocus) &&
      typeof returnFocus.focus === 'function'
    ) {
      returnFocus.focus();
    }
  }

  function trapFocus(event, modal) {
    if (event.key !== 'Tab') return;
    const candidates = Array.from(modal.querySelectorAll(FOCUSABLE)).filter(visible);
    if (!candidates.length) return;
    const first = candidates[0];
    const last = candidates[candidates.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  /* ---------- Themed confirmation dialog ---------- */
  const confirmModal = document.getElementById('confirm-modal');
  let confirmResolver = null;

  function settleConfirm(value) {
    if (!confirmResolver) return;
    const resolve = confirmResolver;
    confirmResolver = null;
    closeModal(confirmModal);
    resolve(value);
  }

  function hlraConfirm(options) {
    const settings = options || {};
    const message = settings.message == null ? '' : String(settings.message);
    if (!confirmModal) return Promise.resolve(window.confirm(message));
    if (confirmResolver) settleConfirm(false);

    return new Promise(function (resolve) {
      confirmResolver = resolve;
      const title = confirmModal.querySelector('#confirm-modal-title');
      const text = confirmModal.querySelector('#confirm-modal-message');
      const ok = confirmModal.querySelector('[data-confirm-ok]');
      const icon = confirmModal.querySelector('.modal-icon');
      const danger = settings.danger !== false;

      if (title) title.textContent = settings.title || 'Подтвердите действие';
      if (text) text.textContent = message;
      if (ok) {
        ok.textContent = settings.confirmLabel || (danger ? 'Удалить' : 'Подтвердить');
        ok.className = 'btn ' + (danger ? 'btn-danger' : 'btn-primary');
      }
      if (icon) {
        icon.className = 'modal-icon ' + (danger ? 'modal-icon-danger' : 'modal-icon-primary');
      }
      confirmModal.classList.toggle('modal-panel-danger', danger);
      closeAllMenus();
      openModal(confirmModal, '[data-confirm-ok]');
    });
  }

  if (confirmModal) {
    confirmModal.querySelectorAll('[data-confirm-cancel]').forEach(function (el) {
      el.addEventListener('click', function () {
        settleConfirm(false);
      });
    });
    const okButton = confirmModal.querySelector('[data-confirm-ok]');
    if (okButton) {
      okButton.addEventListener('click', function () {
        settleConfirm(true);
      });
    }
  }

  /* ---------- Themed select menus ---------- */
  const menus = new Set();
  let uid = 0;

  function closeAllMenus(except) {
    menus.forEach(function (record) {
      if (record.menu !== except) record.close(false);
    });
  }

  function enhanceSelect(select) {
    if (
      !select ||
      select.dataset.enhanced === '1' ||
      select.multiple ||
      select.closest('[data-native-select]')
    ) {
      return null;
    }

    uid += 1;
    const wrap = document.createElement('div');
    wrap.className = 'select-wrap';

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'select-trigger ' + select.className;
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.disabled = select.disabled;
    if (select.id) {
      trigger.id = select.id + '-trigger';
      Array.from(document.querySelectorAll('label[for]')).forEach(function (label) {
        if (label.htmlFor === select.id) label.htmlFor = trigger.id;
      });
    } else {
      trigger.id = 'hlra-select-' + uid;
    }
    const ariaLabel = select.getAttribute('aria-label');
    if (ariaLabel) trigger.setAttribute('aria-label', ariaLabel);

    const value = document.createElement('span');
    value.className = 'select-value';
    const caret = document.createElement('span');
    caret.className = 'select-caret';
    caret.setAttribute('aria-hidden', 'true');
    caret.innerHTML =
      '<svg width="14" height="14" viewBox="0 0 24 24" fill="none">' +
      '<path d="m7 10 5 5 5-5" stroke="currentColor" stroke-width="1.8" ' +
      'stroke-linecap="round" stroke-linejoin="round"/></svg>';
    trigger.appendChild(value);
    trigger.appendChild(caret);

    const menu = document.createElement('div');
    menu.className = 'select-menu';
    menu.id = trigger.id + '-menu';
    menu.setAttribute('role', 'listbox');
    menu.hidden = true;
    trigger.setAttribute('aria-controls', menu.id);

    function optionText(option) {
      return option.textContent || option.label || option.value;
    }

    Array.from(select.options).forEach(function (option, index) {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'select-option';
      item.setAttribute('role', 'option');
      item.dataset.value = option.value;
      item.dataset.index = String(index);
      item.disabled = option.disabled;
      item.textContent = optionText(option);
      menu.appendChild(item);
    });

    select.parentNode.insertBefore(wrap, select);
    wrap.appendChild(trigger);
    wrap.appendChild(select);
    wrap.appendChild(menu);
    select.dataset.enhanced = '1';
    select.tabIndex = -1;
    select.hidden = true;

    function selectedOption() {
      return select.options[select.selectedIndex] || null;
    }

    function sync() {
      const option = selectedOption();
      value.textContent = option ? optionText(option) : '';
      trigger.title = value.textContent;
      Array.from(menu.querySelectorAll('.select-option')).forEach(function (item) {
        const active = option && Number(item.dataset.index) === select.selectedIndex;
        item.classList.toggle('is-selected', Boolean(active));
        item.setAttribute('aria-selected', active ? 'true' : 'false');
      });
    }

    function enabledItems() {
      return Array.from(menu.querySelectorAll('.select-option:not([disabled])'));
    }

    function close(returnFocus) {
      if (menu.hidden) return;
      menu.hidden = true;
      wrap.classList.remove('is-open');
      trigger.setAttribute('aria-expanded', 'false');
      if (returnFocus && menu.contains(document.activeElement)) trigger.focus();
    }

    function open(which) {
      if (select.disabled) return;
      closeAllMenus(menu);
      sync();
      menu.hidden = false;
      wrap.classList.add('is-open');
      wrap.classList.remove('is-up');
      trigger.setAttribute('aria-expanded', 'true');
      const rect = menu.getBoundingClientRect();
      if (rect.bottom > window.innerHeight - 12 && rect.top > 240) {
        wrap.classList.add('is-up');
      }
      const items = enabledItems();
      const start =
        which === 'last'
          ? items[items.length - 1]
          : menu.querySelector('.select-option.is-selected:not([disabled])') || items[0];
      if (start) start.focus();
    }

    function choose(item) {
      if (!item || item.disabled) return;
      select.value = item.dataset.value;
      sync();
      close(false);
      trigger.focus();
      select.dispatchEvent(new Event('input', { bubbles: true }));
      select.dispatchEvent(new Event('change', { bubbles: true }));
    }

    trigger.addEventListener('click', function () {
      if (menu.hidden) open('selected');
      else close(false);
    });
    trigger.addEventListener('keydown', function (event) {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        open(event.key === 'ArrowUp' ? 'last' : 'first');
      } else if (event.key === 'Escape') {
        close(false);
      }
    });

    menu.addEventListener('click', function (event) {
      const item = event.target.closest('.select-option');
      if (item) choose(item);
    });
    menu.addEventListener('keydown', function (event) {
      const items = enabledItems();
      const index = items.indexOf(document.activeElement);
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        const step = event.key === 'ArrowDown' ? 1 : -1;
        const next = items[(index + step + items.length) % items.length];
        if (next) next.focus();
      } else if (event.key === 'Home' || event.key === 'End') {
        event.preventDefault();
        const next = event.key === 'Home' ? items[0] : items[items.length - 1];
        if (next) next.focus();
      } else if (event.key === 'Escape') {
        event.preventDefault();
        close(true);
      } else if (event.key === 'Tab') {
        close(false);
      }
    });

    select.addEventListener('change', sync);
    select.addEventListener('input', sync);
    trigger.addEventListener('focus', sync);
    if (select.form) {
      select.form.addEventListener('reset', function () {
        window.setTimeout(sync, 0);
      });
    }

    const record = {
      select: select,
      menu: menu,
      sync: sync,
      close: close,
      open: open,
    };
    menus.add(record);
    sync();
    return record;
  }

  function enhanceSelects(root) {
    const scope = root || document;
    const targets = Array.from(scope.querySelectorAll('select.input'));
    if (scope.matches && scope.matches('select.input')) targets.unshift(scope);
    targets.forEach(enhanceSelect);
    return targets.length;
  }

  document.addEventListener('pointerdown', function (event) {
    if (!event.target.closest('.select-wrap.is-open')) closeAllMenus();
  }, true);
  window.addEventListener('scroll', function () {
    closeAllMenus();
  });
  window.addEventListener('resize', function () {
    closeAllMenus();
  });

  document.addEventListener('keydown', function (event) {
    const openMenu = Array.from(menus).find(function (record) {
      return !record.menu.hidden;
    });
    if (openMenu) {
      if (event.key === 'Escape' || event.key === 'Tab') {
        event.preventDefault();
        event.stopImmediatePropagation();
        openMenu.close(true);
      }
      return;
    }
    const modals = Array.from(document.querySelectorAll('.modal.is-open'));
    if (!modals.length) return;
    const top = modals[modals.length - 1];
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopImmediatePropagation();
      if (top === confirmModal && confirmResolver) settleConfirm(false);
      else closeModal(top);
      return;
    }
    if (event.key === 'Tab') trapFocus(event, top);
  }, true);

  window.hlraConfirm = hlraConfirm;
  window.HLRA = window.HLRA || {};
  window.HLRA.ui = {
    openModal: openModal,
    closeModal: closeModal,
    enhanceSelects: enhanceSelects,
    confirm: hlraConfirm,
  };

  enhanceSelects(document);
  // Inline page scripts may set select values after this script runs.
  window.setTimeout(function () {
    menus.forEach(function (record) {
      record.sync();
    });
  }, 0);
})();
