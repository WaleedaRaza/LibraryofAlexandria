// Scholia: keep, report and moderate on the board; publish and read notes beside a page in the reader.
(() => {
  const post = async (url, body) => {
    const response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'That did not work. Try again.');
    return data;
  };
  const el = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const say = (button, text) => { button.textContent = text; };

  document.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-keep], [data-report], [data-resolve]');
    const card = button && button.closest('.scholion');
    if (!card) return;
    button.disabled = true;
    const url = `/scholia/${encodeURIComponent(card.dataset.id)}`;
    try {
      if (button.matches('[data-keep]')) {
        const data = await post(`${url}/keep`);
        button.setAttribute('aria-pressed', String(data.kept));
        say(button, `${data.kept ? 'Kept' : 'Keep'} · ${data.keeps}`);
        button.disabled = false;
      } else if (button.matches('[data-report]')) {
        await post(`${url}/report`);
        say(button, 'Reported. We will look at it.');
      } else {
        await post(`${url}/resolve`, { hide: button.dataset.resolve === 'hide' });
        card.remove();
      }
    } catch (error) {
      say(button, error.message);
    }
  });

  // --- in the reader ---
  const shell = document.querySelector('.reader-shell');
  const list = document.getElementById('highlight-list');
  if (!shell || !list) return;
  const bookId = shell.dataset.bookId;
  const signedIn = shell.dataset.authenticated === 'true';
  const saved = JSON.parse(document.getElementById('reader-data').textContent).highlights || [];
  const isPublic = new Set(saved.filter((item) => item.visibility === 'public').map((item) => item.id));

  // Publishing sits under every kept passage; a note stays private until this is pressed.
  function addSwitch(entry) {
    if (!signedIn || entry.querySelector('.publish-note')) return;
    const button = el('button', null, 'publish-note');
    button.type = 'button';
    const status = el('p', null, 'publish-status');
    status.setAttribute('role', 'status');
    const show = () => {
      const on = isPublic.has(entry.dataset.id);
      button.textContent = on ? 'Make this note private' : 'Publish for the next reader';
      status.textContent = on ? 'Public: readers of this page can see the passage, your note and your name.' : '';
    };
    button.addEventListener('click', async () => {
      const wanted = !isPublic.has(entry.dataset.id);
      button.disabled = true;
      try {
        if (wanted) {   // publish what is on screen, not an older saved version
          await post(`/read/${encodeURIComponent(bookId)}/highlights/${entry.dataset.id}/note`, { text: entry.querySelector('.note-input').value });
        }
        await post(`/scholia/note/${entry.dataset.id}/publish`, { public: wanted });
        if (wanted) isPublic.add(entry.dataset.id); else isPublic.delete(entry.dataset.id);
        show();
        loadPage(true);
      } catch (error) {
        status.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    });
    show();
    entry.querySelector('.save-note').after(button, status);
  }
  list.querySelectorAll('.highlight-entry').forEach(addSwitch);
  new MutationObserver(() => list.querySelectorAll('.highlight-entry').forEach(addSwitch)).observe(list, { childList: true });

  const margin = el('section', null, 'page-scholia');
  margin.hidden = true;
  list.after(margin);
  const toggle = el('button', null, 'scholia-toggle');
  toggle.type = 'button';
  toggle.hidden = true;
  toggle.addEventListener('click', () => {
    document.querySelector('.reader-workspace').classList.remove('notebook-closed');
    document.getElementById('toggle-notebook').setAttribute('aria-expanded', 'true');
    margin.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  document.querySelector('.pdf-workspace').append(toggle);

  const input = document.getElementById('page-number');
  let shownPage = 0;
  async function loadPage(force) {
    const page = Number(input.value) || 1;
    if (page === shownPage && !force) return;
    shownPage = page;
    let notes = [];
    try {
      const response = await fetch(`/scholia/book/${encodeURIComponent(bookId)}?page=${page}`);
      if (response.ok) notes = (await response.json()).scholia;
    } catch (_) { /* the book still reads fine without them */ }
    if (page !== shownPage) return;
    const others = notes.filter((note) => !note.is_own);
    margin.hidden = toggle.hidden = !others.length;
    toggle.textContent = others.length === 1 ? '1 note on this page' : `${others.length} notes on this page`;
    margin.replaceChildren(el('h3', 'Other readers on this page'));
    others.forEach((note) => {
      const card = el('article', null, 'scholion');
      card.dataset.id = note.id;
      card.append(el('blockquote', note.selected_text), el('p', note.note, 'scholion-note'), el('p', note.reader, 'scholion-source'));
      if (signedIn) {
        const actions = el('p', null, 'scholion-actions');
        const keep = el('button', `${note.kept ? 'Kept' : 'Keep'} · ${note.keeps}`);
        keep.type = 'button';
        keep.dataset.keep = '';
        keep.setAttribute('aria-pressed', String(note.kept));
        const report = el('button', 'Report');
        report.type = 'button';
        report.dataset.report = '';
        actions.append(keep, report);
        card.append(actions);
      }
      margin.append(card);
    });
  }
  // Each drawn page replaces the text layer, which is when the page number is settled.
  let timer = null;
  new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(loadPage, 250); })
    .observe(document.getElementById('text-layer'), { childList: true });
})();
