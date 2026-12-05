const home = '/?intro=seen';
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

if (document.body.classList.contains('intro-page')) {
  if (reducedMotion.matches) {
    location.replace(home);
  } else {
    window.setTimeout(() => location.replace(home), 2400);
  }
} else {
  const url = new URL(location.href);
  const completed = url.searchParams.has('intro');
  try {
    if (completed) sessionStorage.setItem('smartstyle-intro', 'seen');
    if (!completed && !url.hash && !reducedMotion.matches && !sessionStorage.getItem('smartstyle-intro')) {
      location.replace('/intro');
    }
  } catch {
    // The homepage remains available when browser storage is disabled.
  }
  if (completed) {
    url.searchParams.delete('intro');
    history.replaceState(null, '', url);
  }
}

if (document.body.classList.contains('home-page') && !reducedMotion.matches && 'IntersectionObserver' in window) {
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add('has-arrived');
      observer.unobserve(entry.target);
    });
  }, { threshold: 0.08 });

  document.querySelectorAll('[data-reveal]').forEach(section => observer.observe(section));
}
