// Only controls decorative movement. No shop logic or dependencies.
(() => {
  const page = document.querySelector('.ssm-six');
  const button = page?.querySelector('.ssm-motion-toggle');
  if (!page || !button) return;
  page.classList.add('ssm-motion-ready');
  button.hidden = false;
  button.addEventListener('click', () => {
    const paused = page.classList.toggle('ssm-motion-paused');
    button.setAttribute('aria-pressed', String(paused));
    button.textContent = paused ? 'Resume artwork' : 'Pause artwork';
  });
})();
