// Progressive enhancement only: every post is readable without JavaScript.
// Select one film before playback. Keep that source when rotating/resizing so a
// playing film is not restarted and the other rendition is not downloaded.
if (window.matchMedia('(max-width: 700px)').matches) {
  for (const video of document.querySelectorAll('video[data-portrait-src]')) {
    const source = video.querySelector('source');
    source.src = video.dataset.portraitSrc;
    video.poster = video.dataset.portraitPoster;
    video.width = 1080;
    video.height = 1350;
    video.classList.add('portrait-film');
    video.load();
  }
}
const search = document.querySelector('#search');
const category = document.querySelector('#category');
const items = [...document.querySelectorAll('[data-post]')];
if (search && category) {
  document.querySelector('.filters').hidden = false;
  const update = () => {
    const q = search.value.trim().toLocaleLowerCase();
    let count = 0;
    for (const item of items) {
      const show = item.dataset.search.includes(q) && (!category.value || item.dataset.category === category.value);
      item.hidden = !show;
      if (show) count++;
    }
    document.querySelector('#result-count').textContent = `${count} ${count === 1 ? 'note' : 'notes'}`;
    document.querySelector('#empty').hidden = count !== 0;
  };
  search.addEventListener('input', update);category.addEventListener('change', update);update();
}
// Theme switch is confined to the component reference. Project pages keep their theme.
for (const button of document.querySelectorAll('[data-set-theme]')) {
  button.addEventListener('click', () => {
    document.documentElement.dataset.theme = button.dataset.setTheme;
    for (const other of document.querySelectorAll('[data-set-theme]')) other.setAttribute('aria-pressed', String(other === button));
  });
}

// A rotated stamp needs real free space, including the date and link arrow.
(() => {
  const cards = [...document.querySelectorAll('.milestone-map a')]
    .filter(card => card.querySelector('.episode-state--done'));
  if (!cards.length) return;
  const textBounds = element => {
    const range = document.createRange();
    range.selectNodeContents(element);
    return range.getBoundingClientRect();
  };
  const place = () => {
    for (const card of cards) {
      card.classList.add('stamp-fits-right');
      const stamp = card.querySelector('.episode-state--done').getBoundingClientRect();
      const title = card.querySelector('strong').getBoundingClientRect();
      const date = textBounds(card.querySelector('small'));
      const arrow = card.querySelector(':scope > span:last-child');
      const edge = arrow && getComputedStyle(arrow).display !== 'none'
        ? arrow.getBoundingClientRect().left - 8 : card.getBoundingClientRect().right - 12;
      const fits = stamp.left >= Math.max(title.right, date.right) + 14 && stamp.right <= edge;
      card.classList.toggle('stamp-fits-right', fits);
    }
  };
  let frame;
  const schedule = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(place); };
  if ('ResizeObserver' in window) {
    const observer = new ResizeObserver(schedule);
    for (const card of cards) observer.observe(card);
  }
  window.addEventListener('resize', schedule, {passive: true});
  if (document.fonts) document.fonts.ready.then(schedule);
  place();
})();
