// Small, shared timestamp formatter using Intl APIs
// - window.formatLocalTime(iso, { seconds = true, locale } = {})
// - window.renderLocalTimeEl(el)

(() => {
  const formatLocalTime = (iso, { seconds = true, locale } = {}) => {
    const options = {
      timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
      timeZoneName: 'short',
    };
    if (seconds) options.second = '2-digit';
    return new Intl.DateTimeFormat(locale, options).format(new Date(iso));
  };

  const renderLocalTimeEl = (el) => {
    const iso = el.dateTime || el.getAttribute('datetime') || el.textContent;
    const seconds = String(el.dataset.seconds ?? 'true').toLowerCase() === 'true';
    try { el.textContent = formatLocalTime(iso, { seconds }); } catch {}
  };

  window.formatLocalTime = formatLocalTime;
  window.renderLocalTimeEl = renderLocalTimeEl;
})();
