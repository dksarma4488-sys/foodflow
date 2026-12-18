document.addEventListener('DOMContentLoaded', () => {
  const toggle = document.querySelector('.nav-toggle');
  const nav = document.querySelector('#primary-nav');
  if (toggle && nav) {
    toggle.addEventListener('click', () => {
      const open = nav.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', String(open));
      toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    });
  }

  document.querySelectorAll('.flash-close').forEach((button) => {
    button.addEventListener('click', () => button.closest('.flash')?.remove());
  });

  document.querySelectorAll('form[data-confirm]').forEach((form) => {
    form.addEventListener('submit', (event) => {
      if (!window.confirm(form.dataset.confirm || 'Are you sure?')) event.preventDefault();
    });
  });

  const tracking = document.querySelector('[data-status-url]');
  if (tracking) {
    const statusUrl = tracking.dataset.statusUrl;
    const applyStatus = (payload) => {
      if (!payload || !payload.order_status) return;
      tracking.dataset.currentStatus = payload.order_status;
      const heading = document.querySelector('#live-status');
      if (heading) heading.textContent = payload.order_status;
      const steps = [...document.querySelectorAll('.tracking-step')];
      const activeIndex = steps.findIndex((step) => step.dataset.stage === payload.order_status);
      steps.forEach((step, index) => {
        step.classList.toggle('is-done', index < activeIndex);
        step.classList.toggle('is-current', index === activeIndex);
        const circle = step.querySelector('.step-circle');
        if (circle) circle.textContent = index < activeIndex ? '✓' : String(index + 1).padStart(2, '0');
      });
    };
    const refresh = async () => {
      try {
        const response = await fetch(statusUrl, { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
        if (response.ok) applyStatus(await response.json());
      } catch (_) {
        // Temporary network loss should never interrupt the receipt or the order itself.
      }
    };
    window.setTimeout(refresh, 12000);
    window.setInterval(refresh, 30000);
  }
});
