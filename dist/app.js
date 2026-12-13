import {lab, askMentor, lessons, modules, suggestions} from './course.js';
import {mentorEndpoint} from './mentor-config.js';

const icons = {
  book: '<path d="M3 5.5A2.5 2.5 0 0 1 5.5 3H11v16H5.5A2.5 2.5 0 0 0 3 21zM21 5.5A2.5 2.5 0 0 0 18.5 3H13v16h5.5A2.5 2.5 0 0 1 21 21z"/>',
  file: '<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  spark: '<path d="M12 2.5 14.7 9.3 21.5 12l-6.8 2.7-2.7 6.8-2.7-6.8L2.5 12l6.8-2.7L12 2.5Z"/>',
  chat: '<path d="M20.5 10.8a8.5 8.5 0 0 1-8.5 8.5H4l1.3-3.7a8.5 8.5 0 1 1 15.2-4.8Z"/><path d="M8.5 11h7"/>',
  send: '<path d="m3 4 18 8-18 8 3-8-3-8zM6 12h15"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  minus: '<path d="M5 12h14"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  chev: '<path d="m9 6 6 6-6 6"/>'
};

function icon(name, size = 18) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name]}</svg>`;
}

const main = document.querySelector('#main');
const widget = document.querySelector('#widget');
const sidebar = document.querySelector('#sidebar');
const menuToggle = document.querySelector('#menu-toggle');
const menuBackdrop = document.querySelector('#menu-backdrop');
const courseNav = document.querySelector('#course-nav');
const mentorLink = document.querySelector('#mentor-link');
let visibleRoute;
let chatOpen = false;
let visitedRoute = false;
let syncMentorView;
let syncWidgetView;
const dialogs = new Map();
let mode = 'memory';
if (lab) {
  const nav = document.querySelector('#course-nav');
  nav.before(document.querySelector('.mentor-nav'));
  document.title = 'Практикум · Языковые модели';
  document.querySelector('.course-title').textContent = 'Языковые модели';
  document.querySelector('.demo').lastChild.textContent = 'Лабораторная 8';
  document.querySelector('.brand').href = '#lesson/lecture-1';
}

document.querySelector('.brand-icon').innerHTML = icon('book', 18);
menuToggle.innerHTML = icon('menu');
mentorLink.innerHTML = `<span class="mentor-nav-icon">${icon('spark', 18)}</span><span>ИИ-наставник</span><span class="mentor-chevron">${icon('chev', 16)}</span>`;
courseNav.innerHTML = modules.map((module, index) => `
  <div class="module">
    <h2><span>${String(index + 1).padStart(2, '0')}</span>${module.title}</h2>
    ${module.lessons.map(lesson => `<a href="#lesson/${lesson.id}">${icon('file', 16)}<span>${lesson.title}</span></a>`).join('')}
  </div>
`).join('');

function toggleMenu(open) {
  sidebar.classList.toggle('is-open', open);
  menuToggle.setAttribute('aria-expanded', open);
  menuBackdrop.hidden = !open;
}

menuToggle.addEventListener('click', () => toggleMenu(!sidebar.classList.contains('is-open')));
menuBackdrop.addEventListener('click', () => {
  toggleMenu(false);
  menuToggle.focus();
});
sidebar.addEventListener('click', event => {
  if (event.target.closest('a') && sidebar.classList.contains('is-open')) {
    toggleMenu(false);
    main.focus();
  }
});
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  if (sidebar.classList.contains('is-open')) {
    toggleMenu(false);
    menuToggle.focus();
  } else if (chatOpen) {
    dismissWidget();
  }
});

function getRoute() {
  if (location.hash === '#mentor') return {type: 'mentor'};

  const [, lessonId, sectionId] = location.hash.slice(1).split('/');
  const lesson = lessons.find(item => item.id === lessonId) ?? lessons[0];
  return {type: 'lesson', lesson, sectionId};
}

function navigate() {
  if (location.hash === '#main') return;
  const route = getRoute();
  const pageChanged = visibleRoute?.type !== route.type || visibleRoute?.lesson !== route.lesson;
  visibleRoute = route;
  toggleMenu(false);

  if (pageChanged) {
    chatOpen = false;
    syncMentorView = undefined;
    syncWidgetView = undefined;
    widget.replaceChildren();

    const activeHash = route.type === 'mentor' ? '#mentor' : `#lesson/${route.lesson.id}`;
    const crumb = document.querySelector('#crumb');
    crumb.innerHTML = `<a href="#lesson/${lessons[0].id}">Курс</a>${icon('chev', 14)}<span>${route.type === 'mentor' ? 'ИИ-наставник' : route.lesson.module}</span>`;

    for (const link of sidebar.querySelectorAll('a')) {
      if (link.hash === activeHash) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }

    if (route.type === 'mentor') renderMentor();
    else {
      renderLesson(route.lesson);
      if (!lab) renderWidget();
    }
    if (visitedRoute) main.focus({preventScroll: true});
    visitedRoute = true;
  }

  main.querySelector('.selected-passage')?.classList.remove('selected-passage');
  if (route.sectionId) {
    if (chatOpen) {
      chatOpen = false;
      if (!lab) renderWidget();
    }
    const section = document.getElementById(route.sectionId);
    if (section?.classList.contains('lesson-section')) {
      if (lab) section.classList.add('selected-passage');
      section.scrollIntoView();
      section.focus({preventScroll: true});
    }
  } else if (pageChanged) {
    window.scrollTo(0, 0);
  }

  for (const link of main.querySelectorAll('.toc a')) {
    link.classList.toggle('toc-current', link.hash.endsWith(`/${route.sectionId ?? route.lesson.sections[0].id}`));
  }
}

window.addEventListener('hashchange', navigate);
document.querySelector('.skip').addEventListener('click', event => {
  event.preventDefault();
  main.focus();
});

function renderLesson(lesson) {
  const index = lessons.indexOf(lesson);
  const previous = lessons[index - 1];
  const next = lessons[index + 1];
  main.className = 'main-course';
  main.innerHTML = `
    <div class="course-content">
      <section class="hero">
        <div class="hero-copy">
          <div class="hero-meta">${icon('book', 16)}<span>Урок ${index + 1} из ${lessons.length}</span><span class="meta-divider"></span>${icon('clock', 16)}<span>${lesson.minutes} мин</span></div>
          <h1>${lesson.title}</h1>
          <p>${lesson.intro}</p>
        </div>
        <canvas id="hero-diagram" width="640" height="480" aria-hidden="true"></canvas>
      </section>
      <div class="lesson-layout">
        <article class="lesson-content" aria-label="Учебный материал">
          ${lesson.sections.map(section => `
            <section id="${section.id}" class="lesson-section" tabindex="-1">
              <h2>${section.title}</h2>
              ${section.text.map(paragraph => `<p>${paragraph}</p>`).join('')}
            </section>`).join('')}
          <div class="callout"><span>${icon('check', 17)}</span><div><strong>${lab ? 'Поиск по курсу' : 'Что запомнить'}</strong><p>${lesson.note}</p></div></div>
          <nav class="lesson-pager" aria-label="Переход между уроками">
            ${previous ? `<a href="#lesson/${previous.id}"><small>Предыдущий урок</small>${previous.title}</a>` : ''}
            ${next ? `<a class="next-lesson" href="#lesson/${next.id}"><small>Следующий урок</small>${next.title}</a>` : ''}
          </nav>
        </article>
        <aside class="lesson-side">
          <nav class="toc" aria-label="Оглавление урока">
            <h2>В этом уроке</h2>
            ${lesson.sections.map(section => `<a href="#lesson/${lesson.id}/${section.id}">${section.title}</a>`).join('')}
          </nav>
        </aside>
      </div>
    </div>`;
  drawDiagram(document.querySelector('#hero-diagram'));
}

function drawDiagram(canvas) {
  const ctx = canvas.getContext('2d');
  const layers = [
    [[100, 155], [108, 240], [116, 326]],
    [[252, 87], [260, 187], [268, 283], [276, 386]],
    [[414, 135], [422, 238], [431, 340]],
    [[567, 187], [575, 287]]
  ];

  ctx.strokeStyle = 'rgba(181,158,245,.16)';
  ctx.lineWidth = 1;
  for (let x = 15; x < 640; x += 31) {
    for (let y = 20; y < 480; y += 31) {
      ctx.fillStyle = 'rgba(204,185,255,.18)';
      ctx.fillRect(x, y, 2, 2);
    }
  }

  const highlighted = [[1, 1], [1, 2], [2, 0]];
  layers.slice(0, -1).forEach((layer, index) => {
    layer.forEach(([x, y], from) => {
      layers[index + 1].forEach(([rightX, rightY], to) => {
        const hot = highlighted[index][0] === from && highlighted[index][1] === to;
        const gradient = ctx.createLinearGradient(x, y, rightX, rightY);
        gradient.addColorStop(0, hot ? '#bd9bff' : 'rgba(162,134,238,.18)');
        gradient.addColorStop(1, hot ? '#f7baff' : 'rgba(165,140,238,.44)');
        ctx.strokeStyle = gradient;
        ctx.lineWidth = hot ? 2.6 : 1;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(rightX, rightY);
        ctx.stroke();
      });
    });
  });

  layers.forEach((layer, index) => {
    layer.forEach(([x, y], node) => {
      const active = index === 0 ? node === 1 : node === highlighted[index - 1][1];
      const glow = ctx.createRadialGradient(x, y, 0, x, y, active ? 52 : 30);
      glow.addColorStop(0, active ? 'rgba(193,138,255,.58)' : 'rgba(149,108,246,.23)');
      glow.addColorStop(1, 'rgba(130,93,230,0)');
      ctx.fillStyle = glow;
      ctx.fillRect(x - 53, y - 53, 106, 106);
      ctx.beginPath();
      ctx.arc(x, y, active ? 25 : 17, 0, Math.PI * 2);
      ctx.fillStyle = active ? '#6f45ab' : '#302752';
      ctx.fill();
      ctx.strokeStyle = active ? '#bd9bff' : '#8271b7';
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(x, y, active ? 7 : 4, 0, Math.PI * 2);
      ctx.fillStyle = active ? '#f0d8ff' : '#a28bdc';
      ctx.fill();
    });
  });
}

function getDialog(key) {
  if (!dialogs.has(key)) dialogs.set(key, {messages: [], pending: false, draft: ''});
  return dialogs.get(key);
}

function renderMentor() {
  main.className = 'main-mentor';
  main.innerHTML = `
    <div class="mentor-page">
      <header class="mentor-heading">
        <span class="mentor-emblem">${icon('spark', 26)}</span>
        <div><h1>ИИ-наставник</h1><p>Вопросы по материалам курса</p></div>
      </header>
      ${lab ? `<div class="lab-controls">
        <label>Режим <select id="lab-mode">
          <option value="base">Базовый</option><option value="cache">Кэш</option>
          <option value="memory">Память</option><option value="both">Память и кэш</option>
        </select></label>
        <button type="button" id="reset-chat">Новый диалог</button>
      </div>` : ''}
      <section id="full-chat"  class="chat-surface standalone" aria-label="Диалог с ИИ-наставником"></section>
    </div>`;
  if (lab) {
    const select = main.querySelector('#lab-mode');
    select.value = mode;
    select.onchange = main.querySelector('#reset-chat').onclick = () => {
      mode = select.value;
      dialogs.delete('mentor');
      renderMentor();
    };
  }
  syncMentorView = mountChat(document.querySelector('#full-chat'), getDialog('mentor'));
}

function renderWidget(focus = false) {
  if (visibleRoute.type !== 'lesson') return;
  widget.innerHTML = `
    <button class="launcher" type="button" aria-expanded="${chatOpen}" ${chatOpen ? 'aria-controls="compact-chat"' : ''}>${icon('chat', 21)}<span>Спросить наставника</span></button>
    ${chatOpen ? `
      <section id="compact-chat" class="chat-surface compact" aria-label="ИИ-наставник">
        <header class="compact-heading">
          <span class="mentor-emblem">${icon('spark', 19)}</span>
          <div><h2>ИИ-наставник</h2><p>Помощь по материалам курса</p></div>
          <button type="button" class="icon-button minimize" aria-label="Свернуть чат">${icon('minus', 17)}</button>
          <button type="button" class="icon-button close" aria-label="Закрыть чат">${icon('close', 18)}</button>
        </header>
      </section>` : ''}`;
  const launcher = widget.querySelector('.launcher');
  launcher.addEventListener('click', () => {
    if (chatOpen) dismissWidget();
    else {
      chatOpen = true;
      renderWidget(true);
    }
  });

  syncWidgetView = undefined;
  if (!chatOpen) return;
  const surface = widget.querySelector('.compact');
  surface.querySelector('.minimize').addEventListener('click', () => dismissWidget());
  surface.querySelector('.close').addEventListener('click', () => dismissWidget(true));
  const {lesson} = visibleRoute;
  syncWidgetView = mountChat(surface, getDialog(lesson.id), lesson);
  if (focus) surface.querySelector('textarea').focus();
}

function dismissWidget(discardDraft = false) {
  if (discardDraft) getDialog(visibleRoute.lesson.id).draft = '';
  chatOpen = false;
  renderWidget();
  widget.querySelector('.launcher').focus();
}

function mountChat(surface, dialog, lesson) {
  surface.insertAdjacentHTML('beforeend', `
    <div class="messages" role="log" aria-label="Сообщения" aria-live="polite" aria-relevant="additions text" tabindex="0"></div>
    <form class="composer">
      <div class="input-row">
        <textarea rows="1" maxlength="${lab ? 1000 : 2000}" aria-label="Вопрос наставнику" placeholder="Напишите вопрос…"></textarea>
        <button class="send" type="submit" aria-label="Отправить вопрос">${icon('send', 19)}</button>
      </div>
      <div class="composer-meta">${lab ? '<span>Поиск по 6 фрагментам лекций 6 и 7</span>' : mentorEndpoint ? '<span>Поиск по загруженным PDF</span>' : lesson ? `<span title="${lesson.title}">Тема: ${lesson.title}</span>` : '<span>Демо-ответы по материалам курса</span>'}</div>
    </form>`);

  const messages = surface.querySelector('.messages');
  const form = surface.querySelector('.composer');
  const input = form.querySelector('textarea');
  const send = form.querySelector('.send');
  input.value = dialog.draft;

  function updateComposer() {
    send.disabled = dialog.pending || !input.value.trim();
  }

  input.addEventListener('input', () => {
    dialog.draft = input.value;
    updateComposer();
  });

  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener('submit', event => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || dialog.pending) return;
    input.value = '';
    dialog.draft = '';
    sendQuestion(dialog, question, lesson?.id);
  });

  function refresh() {
    updateComposer();
    messages.replaceChildren();

    if (!dialog.messages.length) {
      const welcome = document.createElement('div');
      welcome.className = 'welcome';
      welcome.innerHTML = lab
        ? `<h2>Что разберём?</h2><p>После вопроса о весах попробуйте уточнить «А для 7B?»</p>
        <div class="suggestions"><button class="suggestion">Сколько ГБ занимают веса модели 8B в формате Q4?</button>
        <button class="suggestion">Какой размер чанка обычно используют при индексации RAG?</button></div>`
        : mentorEndpoint
        ? '<p>Задайте вопрос по загруженным PDF.</p>'
        : lesson
        ? `<p>Привет! Что пояснить по этому уроку?</p><button type="button" class="suggestion">Объясни главную идею урока</button>`
        : `<span class="welcome-icon">${icon('spark', 27)}</span><h2>Что разберём?</h2><p>Выберите вопрос или напишите свой.</p><div class="suggestions">${suggestions.map(question => `<button type="button" class="suggestion">${question}</button>`).join('')}</div>`;
      for (const button of welcome.querySelectorAll('button')) {
        button.addEventListener('click', () => {
          input.focus();
          sendQuestion(dialog, button.textContent, lesson?.id);
        });
      }
      messages.append(welcome);
      return;
    }

    for (const item of dialog.messages) {
      messages.append(renderMessage(item, dialog, lesson?.id));
    }

    if (dialog.pending) {
      const status = document.createElement('div');
      status.className = 'chat-status';
      status.innerHTML = '<span class="typing" aria-hidden="true"><i></i><i></i><i></i></span>Готовлю ответ…';
      messages.append(status);
    }
    messages.scrollTop = messages.scrollHeight;
  }

  refresh();
  return refresh;
}

function renderMessage(item, dialog, sectionId) {
  const element = document.createElement('div');
  element.className = `message ${item.role}`;
  const body = document.createElement('div');
  body.className = 'message-body';

  if (item.role === 'assistant') {
    element.insertAdjacentHTML('afterbegin', `<span class="message-icon">${icon('spark', 15)}</span>`);
  }

  const text = document.createElement('p');
  text.textContent = item.text;
  body.append(text);
  if (item.stats) {
    const {ms, hit, similarity, query, matched} = item.stats;
    const info = document.createElement('small');
    info.textContent = [ms + ' мс', hit ? 'Из кэша · ' + matched : 'Без кэша',
      similarity != null && 'Сходство ' + similarity,
      query !== item.question && 'Запрос для поиска — ' + query].filter(Boolean).join(' · ');
    body.append(info);
  }

  for (const source of item.sources ?? (item.source ? [item.source] : [])) {
    const details = document.createElement('details');
    details.className = 'source';
    details.innerHTML = `<summary>${icon('file', 15)} Источник</summary><div><strong></strong><blockquote></blockquote><a>Открыть фрагмент урока</a></div>`;
    details.querySelector('strong').textContent = source.document
      ? [`[${source.number}] ${source.document}`, source.section, source.pages].filter(Boolean).join(' · ')
      : `${source.lesson} · ${source.section}`;
    details.querySelector('blockquote').textContent = source.excerpt;
    const link = details.querySelector('a');
    if (source.document) {
      link.remove();
      body.append(details);
      continue;
    }
    link.href = `#lesson/${source.lessonId}/${source.sectionId}`;
    link.addEventListener('click', event => {
      if (location.hash === link.hash) {
        event.preventDefault();
        navigate();
      }
    });
    body.append(details);
  }

  if (item.role === 'error') {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'retry';
    button.textContent = 'Повторить отправку';
    button.addEventListener('click', () => sendQuestion(dialog, item.question, sectionId, item));
    body.append(button);
  }

  element.append(body);
  return element;
}

async function sendQuestion(dialog, question, sectionId, failedMessage) {
  if (dialog.pending) return;
  const previousAnswer = dialog.messages.findLast(message => message.source)?.source;
  const history = dialog.messages.filter(message => message.role === 'assistant')
    .slice(lab ? -3 : -2).map(message => message.question);
  if (failedMessage) dialog.messages.splice(dialog.messages.indexOf(failedMessage), 1);
  else dialog.messages.push({role: 'user', text: question});

  dialog.pending = true;
  syncMentorView?.();
  syncWidgetView?.();
  try {
    const result = await askMentor({question, sectionId, previousAnswer, history, mode: lab ? mode : undefined, retry: Boolean(failedMessage)});
    dialog.messages.push({role: 'assistant', question, ...result});
  } catch {
    dialog.messages.push({role: 'error', text: 'Не удалось получить ответ. Попробуйте ещё раз.', question});
  } finally {
    dialog.pending = false;
    syncMentorView?.();
    syncWidgetView?.();
  }
}

navigate();
