document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const content = await store.loadContent();
  let state = store.read();
  const root = document.querySelector("#exam-root");
  const ticketNumber = Number(root.dataset.ticketNumber);
  const ticket = content.tickets.tickets.find((item) => Number(item.number) === ticketNumber);
  const questionsById = new Map(content.questions.map((question) => [Number(question.id), question]));
  const topicByQuestion = new Map();
  content.topics.forEach((topic) => topic.question_ids.forEach((id) => {
    topicByQuestion.set(Number(id), topic);
  }));
  let timer = null;
  let finishing = false;

  if (!ticket) {
    root.innerHTML = '<section class="exam-start-card"><h1>Simulacro no encontrado</h1><a class="primary-button" href="/simulacros">Volver a simulacros</a></section>';
    return;
  }

  function formatClock(milliseconds) {
    const seconds = Math.max(0, Math.ceil(milliseconds / 1000));
    return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  }

  function formatDuration(seconds) {
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    return `${minutes}:${String(rest).padStart(2, "0")}`;
  }

  function imageUrl(question) {
    return question.image ? `/static/questions/${question.image.split("/").pop()}` : "";
  }

  function activeExamMatches() {
    return state.activeExam
      && Number(state.activeExam.ticketId) === ticketNumber
      && Number(state.activeExam.version) === Number(content.tickets.version)
      && Array.isArray(state.activeExam.questionIds)
      && state.activeExam.questionIds.length === content.tickets.questions_per_ticket;
  }

  function renderStart() {
    clearInterval(timer);
    const progress = state.examProgress[String(ticketNumber)] || null;
    const otherExam = state.activeExam && Number(state.activeExam.ticketId) !== ticketNumber
      ? Number(state.activeExam.ticketId)
      : null;
    const previous = progress
      ? `<div class="exam-previous-result">
          <span>Mejor resultado</span>
          <strong>${Number(progress.bestScore)}/40</strong>
          <small>${Number(progress.attempts)} ${Number(progress.attempts) === 1 ? "intento" : "intentos"}</small>
        </div>`
      : "";
    const warning = otherExam
      ? `<p class="exam-active-warning">Tenés el simulacro ${otherExam} en curso. Si empezás este, esa tentativa se reemplazará.</p>`
      : "";
    root.innerHTML = `<div class="exam-simple-head">
        <a class="back-link" href="/simulacros">← Todos los simulacros</a>
      </div>
      <section class="exam-start-card">
        <span class="eyebrow">Simulacro fijo</span>
        <h1>Simulacro ${ticketNumber}</h1>
        <p>Las respuestas correctas se mostrarán únicamente después de entregar el examen.</p>
        <div class="exam-rules">
          <div><strong>40</strong><span>preguntas</span></div>
          <div><strong>45:00</strong><span>minutos</span></div>
          <div><strong>34</strong><span>para aprobar</span></div>
        </div>
        ${previous}${warning}
        <button id="start-exam" class="primary-button exam-start-button" type="button">Comenzar simulacro</button>
      </section>`;
    document.querySelector("#start-exam").addEventListener("click", startExam);
  }

  function startExam() {
    if (state.activeExam && !activeExamMatches()) {
      if (!confirm(`El simulacro ${Number(state.activeExam.ticketId)} está en curso. ¿Abandonarlo y comenzar este?`)) return;
    }
    const now = Date.now();
    state.activeExam = {
      version: Number(content.tickets.version),
      ticketId: ticketNumber,
      questionIds: store.shuffled(ticket.question_ids.map(Number)),
      answers: {},
      currentIndex: 0,
      startedAt: new Date(now).toISOString(),
      deadlineAt: new Date(now + Number(content.tickets.duration_minutes) * 60_000).toISOString(),
    };
    state.lastExamResult = null;
    store.write(state);
    renderExam(true);
  }

  function startTimer() {
    clearInterval(timer);
    const update = () => {
      if (!activeExamMatches() || finishing) return;
      const remaining = Date.parse(state.activeExam.deadlineAt) - Date.now();
      const timerNode = document.querySelector("#exam-timer");
      if (timerNode) {
        timerNode.textContent = formatClock(remaining);
        timerNode.classList.toggle("is-low", remaining <= 5 * 60_000);
      }
      if (remaining <= 0) finishExam(true);
    };
    update();
    timer = setInterval(update, 1000);
  }

  function renderExam(scrollToTop = false) {
    if (!activeExamMatches()) {
      renderStart();
      return;
    }
    const exam = state.activeExam;
    exam.currentIndex = Math.max(0, Math.min(Number(exam.currentIndex) || 0, exam.questionIds.length - 1));
    const questionId = Number(exam.questionIds[exam.currentIndex]);
    const question = questionsById.get(questionId);
    const selected = exam.answers[String(questionId)] || null;
    const answered = Object.keys(exam.answers).length;
    const image = question.image
      ? `<img class="question-image" src="${imageUrl(question)}" alt="Imagen de la pregunta" loading="eager">`
      : "";
    const answers = question.options.map((option) => `
      <button class="answer-button${selected === option.label ? " selected" : ""}" type="button"
              data-answer="${store.escapeHtml(option.label)}" aria-pressed="${selected === option.label}">
        <span class="answer-label">${store.escapeHtml(option.label)}</span>
        <span class="answer-text">${store.escapeHtml(option.text)}</span>
      </button>`).join("");
    const questionMap = exam.questionIds.map((id, index) => {
      const classes = ["exam-map-button"];
      if (exam.answers[String(id)]) classes.push("answered");
      if (index === exam.currentIndex) classes.push("current");
      return `<button class="${classes.join(" ")}" type="button" data-question-index="${index}" aria-label="Pregunta ${index + 1}">${index + 1}</button>`;
    }).join("");

    root.innerHTML = `<section class="exam-live-head">
        <a class="icon-button" href="/simulacros" aria-label="Guardar y salir">×</a>
        <div><span>Simulacro ${ticketNumber}</span><strong>${answered}/40 respondidas</strong></div>
        <div class="exam-timer" id="exam-timer">45:00</div>
      </section>
      <section class="exam-progress-line"><span style="width:${((exam.currentIndex + 1) / exam.questionIds.length) * 100}%"></span></section>
      <section class="question-card exam-question-card">
        <div class="question-meta"><span>Pregunta ${exam.currentIndex + 1} de 40</span><span>${store.escapeHtml(topicByQuestion.get(questionId)?.name || question.section)}</span></div>
        <h2>${store.escapeHtml(question.question)}</h2>
        ${image}<div class="answer-list">${answers}</div>
      </section>
      <div class="exam-controls">
        <button id="exam-previous" class="ghost-button" type="button" ${exam.currentIndex === 0 ? "disabled" : ""}>← Anterior</button>
        <button id="exam-next" class="primary-button" type="button">${exam.currentIndex === exam.questionIds.length - 1 ? "Entregar examen" : "Siguiente →"}</button>
      </div>
      <section class="exam-map" aria-label="Navegación por preguntas">${questionMap}</section>
      <button id="exam-submit" class="exam-submit-text" type="button">Entregar antes de tiempo</button>`;

    root.querySelectorAll("[data-answer]").forEach((button) => button.addEventListener("click", () => {
      exam.answers[String(questionId)] = button.dataset.answer;
      store.write(state);
      renderExam(false);
    }));
    root.querySelectorAll("[data-question-index]").forEach((button) => button.addEventListener("click", () => {
      exam.currentIndex = Number(button.dataset.questionIndex);
      store.write(state);
      renderExam(true);
    }));
    document.querySelector("#exam-previous").addEventListener("click", () => {
      exam.currentIndex -= 1;
      store.write(state);
      renderExam(true);
    });
    document.querySelector("#exam-next").addEventListener("click", () => {
      if (exam.currentIndex === exam.questionIds.length - 1) requestFinish();
      else {
        exam.currentIndex += 1;
        store.write(state);
        renderExam(true);
      }
    });
    document.querySelector("#exam-submit").addEventListener("click", requestFinish);
    startTimer();
    if (scrollToTop) window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function requestFinish() {
    if (!activeExamMatches()) return;
    const unanswered = state.activeExam.questionIds.length - Object.keys(state.activeExam.answers).length;
    const message = unanswered
      ? `Quedan ${unanswered} preguntas sin responder. ¿Entregar igualmente?`
      : "¿Entregar el examen y ver el resultado?";
    if (confirm(message)) finishExam(false);
  }

  function finishExam(timedOut) {
    if (!activeExamMatches() || finishing) return;
    finishing = true;
    clearInterval(timer);
    const exam = state.activeExam;
    const answers = { ...exam.answers };
    const finishedAt = Date.now();
    let score = 0;

    exam.questionIds.forEach((rawId) => {
      const questionId = Number(rawId);
      const question = questionsById.get(questionId);
      const correct = answers[String(questionId)] === question.correct_option;
      if (correct) score += 1;
      const key = String(questionId);
      const stat = state.stats[key] || { shown: 0, mistakes: 0, correctStreak: 0, lastCorrect: null };
      stat.shown += 1;
      stat.mistakes += correct ? 0 : 1;
      stat.correctStreak = correct ? stat.correctStreak + 1 : 0;
      stat.lastCorrect = correct;
      state.stats[key] = stat;
    });

    state.totalAnswered += exam.questionIds.length;
    state.correctAnswered += score;
    const previous = state.examProgress[String(ticketNumber)] || {
      attempts: 0, bestScore: 0, lastScore: 0, passed: false,
    };
    state.examProgress[String(ticketNumber)] = {
      attempts: Number(previous.attempts) + 1,
      bestScore: Math.max(Number(previous.bestScore), score),
      lastScore: score,
      passed: Boolean(previous.passed || score >= Number(content.tickets.passing_score)),
      lastCompletedAt: new Date(finishedAt).toISOString(),
    };
    const result = {
      version: Number(content.tickets.version),
      ticketId: ticketNumber,
      questionIds: exam.questionIds.map(Number),
      answers,
      score,
      passed: score >= Number(content.tickets.passing_score),
      timedOut,
      durationSeconds: Math.min(
        Number(content.tickets.duration_minutes) * 60,
        Math.max(0, Math.round((finishedAt - Date.parse(exam.startedAt)) / 1000)),
      ),
      completedAt: new Date(finishedAt).toISOString(),
    };
    state.lastExamResult = result;
    state.activeExam = null;
    store.write(state);
    finishing = false;
    renderResult(result);
  }

  function renderResult(result) {
    clearInterval(timer);
    const wrong = result.questionIds.filter((id) => {
      const question = questionsById.get(Number(id));
      return result.answers[String(id)] !== question.correct_option;
    });
    const topicResults = content.topics.map((topic) => {
      const ids = result.questionIds.filter((id) => topic.question_ids.includes(Number(id)));
      if (!ids.length) return null;
      const correct = ids.filter((id) => result.answers[String(id)] === questionsById.get(Number(id)).correct_option).length;
      return `<div class="exam-topic-result"><span>${store.escapeHtml(topic.name)}</span><strong>${correct}/${ids.length}</strong></div>`;
    }).filter(Boolean).join("");
    const mistakes = wrong.map((id, index) => {
      const question = questionsById.get(Number(id));
      const selectedLabel = result.answers[String(id)] || null;
      const selected = question.options.find((option) => option.label === selectedLabel);
      const correct = question.options.find((option) => option.label === question.correct_option);
      return `<details class="exam-mistake">
        <summary><span>${index + 1}</span>${store.escapeHtml(question.question)}</summary>
        <div>
          <p class="mistake-selected"><strong>Tu respuesta:</strong> ${selected ? `${store.escapeHtml(selected.label)}. ${store.escapeHtml(selected.text)}` : "Sin responder"}</p>
          <p class="mistake-correct"><strong>Correcta:</strong> ${store.escapeHtml(correct.label)}. ${store.escapeHtml(correct.text)}</p>
        </div>
      </details>`;
    }).join("");
    const resultClass = result.passed ? "passed" : "failed";
    root.innerHTML = `<div class="exam-simple-head"><a class="back-link" href="/simulacros">← Todos los simulacros</a></div>
      <section class="exam-result-card ${resultClass}">
        <span class="eyebrow">Simulacro ${ticketNumber}</span>
        <div class="exam-result-score"><strong>${Number(result.score)}/40</strong><span>${result.passed ? "Aprobado" : "No aprobado"}</span></div>
        <p>${result.timedOut ? "El tiempo terminó. " : ""}${wrong.length ? `${wrong.length} respuestas incorrectas.` : "Todas las respuestas son correctas."} Tiempo: ${formatDuration(Number(result.durationSeconds))}.</p>
        <div class="exam-result-actions">
          <button id="repeat-exam" class="primary-button" type="button">Repetir simulacro</button>
          <a class="ghost-button" href="/simulacros">Ver todos</a>
        </div>
      </section>
      <section class="exam-result-section"><h2>Resultado por tema</h2><div class="exam-topic-results">${topicResults}</div></section>
      <section class="exam-result-section"><h2>${wrong.length ? `Errores · ${wrong.length}` : "Sin errores"}</h2>${mistakes || '<p class="exam-perfect-copy">Dominaste todas las preguntas de este simulacro.</p>'}</section>`;
    document.querySelector("#repeat-exam").addEventListener("click", startExam);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  if (activeExamMatches()) renderExam(false);
  else renderStart();
});
