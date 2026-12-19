/* Keep noVNC canvases correct when a session tab is hidden and shown again. */
(function () {
  function refreshRfb(rfb, messages) {
    if (!rfb) return;
    window.requestAnimationFrame(function () {
      try {
        // Hidden panels are display:none, so noVNC can scale the canvas to 0.
        // Re-applying scaleViewport recalculates it from the current size and
        // redraws the visible canvas from noVNC's framebuffer.
        const scaled = rfb.scaleViewport !== false;
        rfb.scaleViewport = !scaled;
        rfb.scaleViewport = scaled;

        const display = rfb._display;
        if (display && display.width && display.height) {
          if (typeof display.viewportChangeSize === 'function') {
            display.viewportChangeSize(display.width, display.height);
          }
          if (typeof display.viewportChangePos === 'function') {
            display.viewportChangePos(0, 0);
          }
          if (typeof display.flip === 'function') display.flip();
        }

        // If the browser discarded the canvas backing store, ask the server
        // for a full framebuffer update. This uses noVNC internals guarded by
        // try/catch, so it is a no-op when the API differs.
        if (
          messages &&
          typeof messages.fbUpdateRequest === 'function' &&
          rfb._rfbConnectionState === 'connected' &&
          rfb._sock &&
          rfb._fbWidth &&
          rfb._fbHeight
        ) {
          messages.fbUpdateRequest(rfb._sock, false, 0, 0, rfb._fbWidth, rfb._fbHeight);
        }
      } catch (_) { /* ignore */ }
    });
  }

  function watchRfb(getRfb, messages) {
    function refresh() {
      refreshRfb(typeof getRfb === 'function' ? getRfb() : getRfb, messages);
    }

    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) refresh();
    });
    window.addEventListener('focus', refresh);
    window.addEventListener('pageshow', refresh);
    window.addEventListener('message', function (event) {
      if (event.source !== window.parent) return;
      if (event.origin !== window.location.origin) return;
      if (!event.data || event.data.type !== 'hlra:activate') return;
      refresh();
    });
  }

  window.HLRA = window.HLRA || {};
  window.HLRA.refreshRfb = refreshRfb;
  window.HLRA.watchRfb = watchRfb;
})();
