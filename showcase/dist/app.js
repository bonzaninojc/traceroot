'use strict';
document.documentElement.classList.add('js');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const icon = (id) => `<svg aria-hidden="true"><use href="#i-${id}"/></svg>`;

// Reveal a section as one gesture; its contents stay together.
const revealObserver = new IntersectionObserver(entries => {
  entries.forEach(entry => {
    if (entry.isIntersecting) {
      entry.target.classList.add('visible');
      revealObserver.unobserve(entry.target);
    }
  });
}, { threshold: .12, rootMargin: '0px 0px -15px 0px' });
$$('.reveal').forEach(el => revealObserver.observe(el));
let headerFrame = 0;
addEventListener('scroll', () => {
  if (headerFrame) return;
  headerFrame = requestAnimationFrame(() => {
    $('.site-header').classList.toggle('scrolled', scrollY > 14);
    headerFrame = 0;
  });
}, { passive: true });

const menu = $('.menu-toggle');
function closeMenu() { menu.setAttribute('aria-expanded', 'false'); $('.nav-links').classList.remove('open'); }
menu.addEventListener('click', () => {
  const open = menu.getAttribute('aria-expanded') !== 'true';
  menu.setAttribute('aria-expanded', String(open));
  menu.setAttribute('aria-label', open ? 'Fechar menu' : 'Abrir menu');
  $('.nav-links').classList.toggle('open', open);
});
$$('.nav-links a, .nav-demo').forEach(a => a.addEventListener('click', closeMenu));
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeMenu(); });

// A critically damped spring only runs while a fine pointer is interacting.
const core = $('#hero-core');
let tiltX = 0, tiltY = 0, targetX = 0, targetY = 0, vx = 0, vy = 0, tiltFrame = 0, lastTime = 0;
const pointerFine = matchMedia('(hover: hover) and (pointer: fine)');
function spring(time) {
  const dt = Math.min((time - (lastTime || time - 16)) / 1000, .032); lastTime = time;
  vx += (160 * (targetX - tiltX) - 25 * vx) * dt;
  vy += (160 * (targetY - tiltY) - 25 * vy) * dt;
  tiltX += vx * dt; tiltY += vy * dt;
  core.style.transform = `rotateX(${12 + tiltX}deg) rotateY(${-10 + tiltY}deg) rotateZ(-5deg)`;
  if (Math.abs(targetX - tiltX) + Math.abs(targetY - tiltY) + Math.abs(vx) + Math.abs(vy) > .025) tiltFrame = requestAnimationFrame(spring);
  else { tiltFrame = 0; lastTime = 0; }
}
function startTilt() { if (!tiltFrame) tiltFrame = requestAnimationFrame(spring); }
$('.hero-system').addEventListener('pointermove', e => {
  if (!pointerFine.matches || reducedMotion.matches) return;
  const r = $('.hero-system').getBoundingClientRect();
  targetX = -(e.clientY - r.top - r.height / 2) / r.height * 5;
  targetY = (e.clientX - r.left - r.width / 2) / r.width * 7;
  core.style.transition = 'none'; startTilt();
});
$('.hero-system').addEventListener('pointerleave', () => { targetX = targetY = 0; if (!reducedMotion.matches) startTilt(); });

const steps = [
  { label: 'UM SINAL QUE MERECE ATENÇÃO', title: 'Os pedidos começaram<br>a falhar.', description: 'Uma regra do Prometheus identifica a degradação. O incidente é registrado e a investigação entra em movimento.', note: 'A detecção inicia o fluxo automaticamente.', visual: `<div class="visual-card"><div class="visual-top"><span>orders · pedidos</span><span class="demo-tag error-tag">Degradação detectada</span></div><div class="visual-value">100%<small>dos pedidos com erro</small></div><svg class="mini-chart" viewBox="0 0 320 65" fill="none" aria-label="Exemplo ilustrativo de aumento de erros"><path class="chart-grid" d="M0 20h320M0 50h320"/><path d="M0 52h56l13-3 16 3h26l15-7h18l10-18 11 18 17-30h22l9-10h45l10 3h52"/></svg></div>` },
  { label: 'MÉTRICAS, LOGS E TRACES', title: 'O agente conecta<br>as evidências.', description: 'O LangGraph organiza as etapas. O modelo via Ollama analisa sinais e formula hipóteses com referências verificáveis.', note: 'A análise explicita os limites e os dados ausentes.', visual: `<div class="visual-card"><div class="visual-top"><span>TraceRoot · investigação</span><span class="demo-tag">Em análise</span></div><div class="agent-event">${icon('check')}Métricas consultadas<span class="agent-reference">E001</span></div><div class="agent-event">${icon('check')}Logs correlacionados<span class="agent-reference">E002</span></div><div class="agent-event">${icon('check')}Traces revisados<span class="agent-reference">E003</span></div><div class="agent-event">${icon('search')}Hipótese: degradação na dependência</div></div>` },
  { label: 'UMA PESSOA NO CONTROLE', title: 'Uma proposta.<br>A sua decisão.', description: 'A hipótese e a ação chegam pelo Telegram. Você revisa o efeito esperado, o escopo e a reversão antes de autorizar.', note: 'Experimente aprovar ou rejeitar este exemplo.', visual: `<div class="visual-card approval-card"><div class="visual-top"><span>Telegram · proposta</span><span class="demo-tag">Aguardando você</span></div><h4>Trocar o provedor de pagamentos.</h4><p>Principal para alternativo.<br>Objetivo: reduzir erros e latência.<br>Reversão: outra proposta e aprovação.</p><div class="approval-buttons"><button data-demo-decision="approve">Aprovar exemplo</button><button data-demo-decision="reject">Rejeitar</button></div></div>` },
  { label: 'PRÉ-CONDIÇÕES REVALIDADAS', title: 'Autorizada por você.<br>Executada com contexto.', description: 'A proposta precisa continuar válida. O sistema confere os sinais e a rota antes da troca, e registra o resultado da execução.', note: 'A autorização vale para a versão aprovada.', visual: `<div class="visual-card"><div class="visual-top"><span>payments · rota</span><span class="demo-tag">Troca ilustrativa</span></div><div class="routing-visual"><span class="route-pill">principal</span><span class="route-connection"></span><span class="route-pill active">alternativo</span></div><div class="agent-event">${icon('check')}Aprovação registrada</div><div class="agent-event">${icon('check')}Troca confirmada pelo executor</div></div>` },
  { label: 'O RESULTADO TAMBÉM É EVIDÊNCIA', title: 'A recuperação<br>precisa ser observada.', description: 'O sistema avalia volume, erros, latência e rota após a ação. O painel, o Jira e o Telegram acompanham o desfecho.', note: 'Melhora após uma ação não confirma a causa raiz.', visual: `<div class="visual-card result-card"><span class="success-ring">${icon('check')}</span><h4>Recuperação observada</h4><p>Erros e latência dentro dos limites do exemplo.</p><span class="demo-tag">Jira · Done</span></div>` }
];
let currentStep = 0, playing = false, demoTimer = 0, swapAnimation;
function stopDemo() { playing = false; clearTimeout(demoTimer); updatePlayButton(); }
function updatePlayButton() {
  $('#play-flow').innerHTML = `${icon(playing ? 'pause' : 'play')}<span>${playing ? 'Pausar fluxo' : currentStep === 4 ? 'Rever fluxo' : 'Reproduzir fluxo'}</span>`;
}
function renderStep(index, { keyboard = false, autoplay = false } = {}) {
  clearTimeout(demoTimer); currentStep = index;
  const s = steps[index];
  $$('.flow-steps button').forEach((button, i) => { button.setAttribute('aria-selected', String(i === index)); button.tabIndex = i === index ? 0 : -1; });
  $('#flow-panel').setAttribute('aria-labelledby', `step-${index}`);
  $('#demo-label').textContent = s.label;
  $('#demo-title').innerHTML = s.title;
  $('#demo-description').textContent = s.description;
  $('#demo-note').textContent = s.note;
  $('#demo-visual').innerHTML = s.visual;
  swapAnimation?.cancel();
  if (!keyboard && !reducedMotion.matches) swapAnimation = $('#flow-panel').animate([{ opacity: .45 }, { opacity: 1 }], { duration: 230, easing: 'ease-out' });
  $$('[data-demo-decision]').forEach(button => button.addEventListener('click', e => decideExample(button.dataset.demoDecision, e.detail === 0)));
  if (autoplay && index < 4 && index !== 2) demoTimer = setTimeout(() => renderStep(index + 1, { autoplay: true }), index === 1 ? 3200 : 2800);
  if (index === 2 && playing) { playing = false; $('#demo-note').textContent = 'O fluxo aguarda você. Escolha abaixo para continuar o exemplo.'; }
  if (index === 4) playing = false;
  updatePlayButton();
}
function decideExample(decision, keyboard) {
  if (decision === 'approve') {
    playing = true; renderStep(3, { keyboard, autoplay: true });
  } else {
    stopDemo();
    $('#demo-title').innerHTML = 'Sua decisão<br>foi respeitada.';
    $('#demo-description').textContent = 'A proposta foi rejeitada. Nenhuma troca foi executada. O incidente permanece disponível para revisão.';
    $('#demo-note').textContent = 'Você pode selecionar outra etapa ou rever o fluxo.';
    $('#demo-visual').innerHTML = `<div class="visual-card result-card rejected-card"><span class="success-ring">${icon('shield')}</span><h4>Proposta rejeitada</h4><p>Este ciclo não autoriza uma ação.</p><span class="demo-tag">Jira · In Review</span></div>`;
  }
}
$$('[data-step]').forEach(button => button.addEventListener('click', e => { stopDemo(); renderStep(Number(button.dataset.step), { keyboard: e.detail === 0 }); }));
$('#play-flow').addEventListener('click', e => {
  if (playing) { stopDemo(); return; }
  playing = true; renderStep(0, { keyboard: e.detail === 0, autoplay: true });
});
function keyboardTabs(container, buttons, onSelect) {
  container.addEventListener('keydown', e => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
    const index = buttons.indexOf(document.activeElement); if (index < 0) return;
    e.preventDefault();
    const target = e.key === 'Home' ? 0 : e.key === 'End' ? buttons.length - 1 : (index + (e.key === 'ArrowRight' ? 1 : -1) + buttons.length) % buttons.length;
    onSelect(target); buttons[target].focus();
  });
}
keyboardTabs($('.flow-steps'), $$('[data-step]'), i => { stopDemo(); renderStep(i, { keyboard: true }); });
renderStep(0, { keyboard: true });

const evidence = [
  { title: 'O tamanho do impacto.', description: 'Volume de pedidos, taxa de erros e tempo de resposta. As métricas ajudam a distinguir uma degradação de uma impressão.', source: 'Prometheus', content: `<div class="metrics-art"><div class="metrics-art-values"><div><strong>100<span style="font-size:.9rem;display:inline">%</span></strong><span>erros no exemplo</span></div><div><strong>0,9<span style="font-size:.9rem;display:inline"> s</span></strong><span>latência p95 ilustrativa</span></div></div><svg viewBox="0 0 400 85" fill="none" aria-hidden="true"><path d="M0 72h77l13-4 8 4h41l12-9 16 9 12-33 13 25 20-48 14 8 18-12h45l10 6 13-6h67l8 3h13"/></svg></div>` },
  { title: 'As pistas no caminho.', description: 'Os logs mostram eventos e falhas dentro da janela investigada. O agente busca contexto, mantendo as referências acessíveis para revisão.', source: 'Loki', content: `<div class="code-art"><span class="dim">15:56:03</span> <span class="warn">WARN</span> payments<br>dependency_timeout · provider=primary<br><span class="dim">15:56:03</span> <span class="warn">ERROR</span> orders<br>upstream_failure · status=502<br><span class="dim">Exemplo ilustrativo de eventos correlacionados.</span></div>` },
  { title: 'A história de uma requisição.', description: 'Os traces conectam os serviços envolvidos. Assim, a investigação pode acompanhar o caminho entre pedidos, pagamentos e a dependência.', source: 'Tempo', content: `<div class="trace-art"><div class="trace-row"><span>orders</span><div class="trace-bar"></div><small>920 ms</small></div><div class="trace-row"><span>payments</span><div class="trace-bar"></div><small>880 ms</small></div><div class="trace-row"><span>provider</span><div class="trace-bar"></div><small>timeout</small></div></div>` }
];
let evidenceAnimation;
function selectEvidence(index, keyboard = false) {
  const e = evidence[index];
  $$('[data-evidence]').forEach((button, i) => { button.setAttribute('aria-selected', String(i === index)); button.tabIndex = i === index ? 0 : -1; });
  $('#evidence-title').textContent = e.title; $('#evidence-description').textContent = e.description;
  $('#evidence-source').textContent = e.source; $('#evidence-content').innerHTML = e.content;
  $('.evidence-id').textContent = `E00${index + 1}`;
  evidenceAnimation?.cancel();
  if (!keyboard && !reducedMotion.matches) evidenceAnimation = $('#evidence-art').animate([{ opacity: .35 }, { opacity: 1 }], { duration: 220, easing: 'ease-out' });
}
$$('[data-evidence]').forEach(button => button.addEventListener('click', e => selectEvidence(Number(button.dataset.evidence), e.detail === 0)));
keyboardTabs($('.evidence-tabs'), $$('[data-evidence]'), i => selectEvidence(i, true));
selectEvidence(0, true);

// Re-targetable board card: repeated clicks cancel the previous demonstration.
let boardTimers = [];
function boardMove(index, instant = false) {
  const column = $$('.board-columns>div')[index], card = $('#board-card'), board = $('.board-preview');
  // offsetLeft is unaffected by the decorative rotation of the board.
  const target = Math.min($('.board-columns').offsetLeft + column.offsetLeft + 3, board.clientWidth - card.offsetWidth - 14);
  const base = card.offsetLeft;
  card.style.transitionDuration = instant || reducedMotion.matches ? '0ms' : '480ms';
  card.style.transform = `translateX(${target - base}px)`;
  $('#board-state').textContent = ['Na fila', 'Investigando', 'Aguardando decisão', 'Recuperação observada'][index];
}
$('#move-card').addEventListener('click', e => {
  boardTimers.forEach(clearTimeout); boardTimers = [];
  if (e.detail === 0 || reducedMotion.matches) { boardMove(3, true); return; }
  boardMove(0);
  boardTimers.push(setTimeout(() => boardMove(1), 850), setTimeout(() => boardMove(2), 1800), setTimeout(() => boardMove(3), 3200));
});

// Native dialogs keep focus in the active surface and return it to the trigger.
let lastTechnicalTrigger;
const technicalDialog = $('#technical-dialog');
function syncModalLock() { document.body.classList.toggle('modal-open', technicalDialog.open); }
$('#open-technical').addEventListener('click', e => { lastTechnicalTrigger = e.currentTarget; technicalDialog.showModal(); syncModalLock(); });
$('#close-technical').addEventListener('click', () => technicalDialog.close());
technicalDialog.addEventListener('close', () => { syncModalLock(); lastTechnicalTrigger?.focus({ preventScroll: true }); });
technicalDialog.addEventListener('click', e => { if (e.target === technicalDialog) { const r = technicalDialog.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) technicalDialog.close(); } });
document.addEventListener('visibilitychange', () => {
  if (document.hidden) { stopDemo(); boardTimers.forEach(clearTimeout); }
});
reducedMotion.addEventListener('change', () => { cancelAnimationFrame(tiltFrame); tiltFrame = 0; targetX = targetY = tiltX = tiltY = vx = vy = 0; core.style.transform = ''; stopDemo(); });

// Each action advances one stage. The approval decision is always explicit.
const replayCases = {
  errors: {
    errors: '32%', latency: '920 ms',
    metric: 'Na janela simulada, 32% dos pedidos falharam e o p95 subiu para 920 ms.',
    log: 'payments · HTTP 503 ao chamar o provedor principal.',
    trace: 'orders → payments → provider. O erro se propaga a partir da chamada ao provedor.'
  },
  latency: {
    errors: '26%', latency: '1.500 ms',
    metric: 'Na janela simulada, o p95 chegou a 1.500 ms e 26% dos pedidos falharam.',
    log: 'payments · tempo limite excedido ao chamar o provedor principal.',
    trace: 'orders → payments → provider. A espera pela dependência concentra a lentidão.'
  }
};
const replayStates = [
  { title: 'Pedidos operando normalmente', copy: 'Inicie o cenário para ver como o TraceRoot transforma uma mudança nas métricas em um incidente.', next: 'Iniciar simulação', jira: 'Aguardando alerta' },
  { title: 'Degradação detectada', copy: 'A regra do Prometheus reconhece o aumento de erros e abre um incidente. O Jira registra o card na fila.', next: 'Investigar sinais', jira: 'To Do', event: 'Alerta recebido do Prometheus' },
  { title: 'O agente correlacionou os sinais', copy: 'As métricas, os logs e o trace apontam para uma falha na comunicação com o provedor. A causa raiz ainda precisa de validação.', next: 'Ver proposta', jira: 'In Progress', event: 'Evidências correlacionadas' },
  { title: 'A proposta chegou pelo Telegram', copy: 'O agente propõe trocar o provedor principal pelo alternativo. Revise as evidências ao lado e decida se autoriza a troca simulada.', next: 'Aprovar troca', jira: 'In Review', event: 'Proposta enviada para decisão' },
  { title: 'Troca executada. Agora, observar.', copy: 'Com a aprovação registrada, a rota foi revalidada e a troca foi aplicada. O fluxo avalia erros, latência e volume antes de concluir.', next: 'Verificar recuperação', jira: 'In Progress', event: 'Aprovação registrada e troca confirmada' },
  { title: 'Recuperação observada', copy: 'Os sinais voltaram ao intervalo esperado neste exemplo. O Jira é atualizado e o histórico fica disponível para o post-mortem.', next: 'Simular novamente', jira: 'Done', event: 'Recuperação observada e resultado registrado' }
];
const rejectedReplay = {
  title: 'O incidente segue para revisão',
  copy: 'A proposta foi rejeitada. A rota continua no provedor principal e as evidências seguem disponíveis para revisão.',
  next: 'Simular novamente', jira: 'In Review', event: 'Proposta rejeitada. Rota preservada'
};
const replayConsole = $('#replay-console');
const replayScenario = $('#replay-scenario');
const replayNext = $('#replay-next');
const replayReject = $('#replay-reject');
let replayStage = 0;
let replayRejected = false;
let replayHistory = [];
let replayAnimation;
let signalAnimation;

function renderReplay(animate = false) {
  const state = replayRejected ? rejectedReplay : replayStates[replayStage];
  const chosen = replayCases[replayScenario.value];
  const degraded = replayStage > 0 && replayStage < 5;
  replayConsole.dataset.health = degraded ? 'degraded' : 'healthy';
  $('#replay-errors').textContent = degraded ? chosen.errors : replayStage === 5 ? '1%' : '0%';
  $('#replay-latency').textContent = degraded ? chosen.latency : replayStage === 5 ? '210 ms' : '180 ms';
  $('#replay-jira').textContent = state.jira;
  $('#replay-empty').hidden = replayStage >= 2;
  $('#replay-evidence-list').hidden = replayStage < 2;
  $('#replay-postmortem').hidden = replayStage !== 5;
  $('#replay-metric').textContent = chosen.metric;
  $('#replay-log').textContent = chosen.log;
  $('#replay-trace').textContent = chosen.trace;
  const content = $('.replay-state');
  const heading = document.createElement('h3');
  heading.textContent = state.title;
  const description = document.createElement('p');
  description.textContent = state.copy;
  content.replaceChildren(heading, description);
  replayNext.textContent = state.next;
  replayReject.hidden = replayStage !== 3 || replayRejected;
  $('#replay-reset').hidden = replayStage === 0;
  $$('.replay-stages li').forEach((item, index) => {
    item.dataset.state = index + 1 < replayStage ? 'complete' : index + 1 === replayStage ? 'current' : 'pending';
    if (index + 1 === replayStage) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
  });
  $('.replay-progress i').style.transform = `scaleX(${replayStage / 5})`;
  const chart = $('.chart-signal');
  chart.setAttribute('d', degraded
    ? 'M0 82 L33 76 L64 81 L94 72 L128 79 L161 67 L191 77 L220 69 L249 35 L281 52 L315 30 L347 44 L379 17 L410 34 L442 22 L480 27'
    : 'M0 81 L35 76 L66 80 L95 73 L125 79 L156 72 L189 76 L218 69 L253 74 L283 68 L315 74 L351 68 L380 73 L410 66 L445 70 L480 66');
  const timeline = $('#replay-events');
  timeline.replaceChildren(...replayHistory.map(event => {
    const row = document.createElement('li');
    row.textContent = event;
    return row;
  }));
  replayAnimation?.cancel();
  signalAnimation?.cancel();
  if (animate && !reducedMotion.matches) {
    timeline.firstElementChild?.animate([{ opacity: .4 }, { opacity: 1 }], { duration: 220, easing: 'ease-out' });
    signalAnimation = chart.animate([{ strokeDasharray: '1', strokeDashoffset: .75 }, { strokeDasharray: '1', strokeDashoffset: 0 }], { duration: 550, easing: 'cubic-bezier(.23,1,.32,1)' });
    replayAnimation = content.animate([{ opacity: .5, transform: 'translateY(6px)' }, { opacity: 1, transform: 'none' }], { duration: 260, easing: 'cubic-bezier(.23,1,.32,1)' });
  }
}
function resetReplay(animate = false) {
  replayStage = 0;
  replayRejected = false;
  replayHistory = [];
  $$('.replay-context details').forEach(detail => { detail.open = false; });
  renderReplay(animate);
}
replayNext.addEventListener('click', event => {
  if (replayRejected || replayStage === 5) {
    resetReplay(event.detail > 0);
    return;
  }
  replayStage += 1;
  replayHistory.unshift(replayStates[replayStage].event);
  renderReplay(event.detail > 0);
});
replayReject.addEventListener('click', event => {
  replayRejected = true;
  replayHistory.unshift(rejectedReplay.event);
  renderReplay(event.detail > 0);
  replayNext.focus({ preventScroll: true });
});
$('#replay-reset').addEventListener('click', event => {
  resetReplay(event.detail > 0);
  replayNext.focus({ preventScroll: true });
});
replayScenario.addEventListener('change', () => resetReplay());
reducedMotion.addEventListener('change', () => {
  replayAnimation?.cancel();
  signalAnimation?.cancel();
});
renderReplay();

const readProgress = document.createElement('div');
readProgress.className = 'read-progress';
readProgress.setAttribute('aria-hidden', 'true');
$('.site-header').append(readProgress);
function updateReadProgress() {
  const range = document.documentElement.scrollHeight - innerHeight;
  readProgress.style.transform = `scaleX(${range > 0 ? Math.min(1, Math.max(0, scrollY / range)) : 0})`;
}
let progressFrame = 0;
addEventListener('scroll', () => {
  if (progressFrame) return;
  progressFrame = requestAnimationFrame(() => {
    updateReadProgress();
    progressFrame = 0;
  });
}, { passive: true });
addEventListener('resize', updateReadProgress);
updateReadProgress();
