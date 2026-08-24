document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const content = await store.loadContent();
  const state = store.read();
  const questionsById = new Map(content.questions.map((question) => [Number(question.id), question]));
  const params = new URLSearchParams(location.search);
  const topicSlug = params.get("tema");
  const weakOnly = params.get("debiles") === "1";
  const favoritesOnly = params.get("favoritos") === "1";
  const topic = topicSlug ? content.topics.find((item) => item.slug === topicSlug) : null;
  const scopedMode = Boolean(topicSlug || weakOnly || favoritesOnly);

  let pool = topicSlug
    ? (topic ? topic.question_ids.map(Number).filter((id) => questionsById.has(id)) : [])
    : [...questionsById.keys()];
  if (weakOnly) {
    pool = pool.filter((id) => ["gap", "learning"].includes(store.questionStatus(state, id)));
  }
  if (favoritesOnly) {
    pool = pool.filter((id) => store.isFavorite(state, id));
  }

  let modeDeck = scopedMode ? store.shuffled(pool) : null;
  let modeIndex = 0;
  let currentQuestion = null;

  const card = document.querySelector("#question-card");
  const feedback = document.querySelector("#practice-feedback");
  const nextButton = document.querySelector("#next-question");
  const answeredCount = document.querySelector("#answered-count");
  const modeLabel = document.querySelector("#practice-mode");

  function updateModeLabel() {
    if (topicSlug && !topic) {
      modeLabel.textContent = "Tema no encontrado";
      return;
    }
    let label = "Práctica general";
    if (topic) label = topic.name;
    if (weakOnly) label = topic ? `Repaso · ${topic.name}` : "Puntos débiles";
    if (favoritesOnly) label = topic ? `Favoritas · ${topic.name}` : "Preguntas favoritas";
    if (scopedMode) label += ` · ${pool.length}`;
    modeLabel.textContent = label;
  }

  function pickNext() {
    if (!pool.length) return null;
    const dueIndex = state.retryQueue.findIndex((item) =>
      Number(item.dueAt) <= state.totalAnswered && pool.includes(Number(item.id))
    );
    if (dueIndex >= 0) {
      const [due] = state.retryQueue.splice(dueIndex, 1);
      return Number(due.id);
    }

    if (scopedMode) {
      if (modeIndex >= modeDeck.length) {
        modeDeck = store.shuffled(pool);
        modeIndex = 0;
      }
      let id = Number(modeDeck[modeIndex++]);
      if (id === state.lastQuestionId && modeDeck.length > 1) {
        if (modeIndex >= modeDeck.length) modeIndex = 0;
        id = Number(modeDeck[modeIndex++]);
      }
      return id;
    }

    const deckValid = state.deck.length && state.deck.every((id) => questionsById.has(Number(id)));
    if (!deckValid || state.deckIndex >= state.deck.length) {
      state.deck = store.shuffled(pool);
      state.deckIndex = 0;
    }
    let id = Number(state.deck[state.deckIndex++]);
    if (id === state.lastQuestionId && state.deckIndex < state.deck.length) {
      id = Number(state.deck[state.deckIndex++]);
    }
    return id;
  }

  function imageUrl(question) {
    if (!question.image) return "";
    return `/static/questions/${question.image.split("/").pop()}`;
  }

  function renderEmptyState() {
    currentQuestion = null;
    state.currentQuestionId = null;
    store.write(state);
    feedback.hidden = true;
    nextButton.hidden = true;
    let title = "No hay preguntas disponibles";
    let copy = "Probá con otro modo de práctica.";
    if (topicSlug && !topic) {
      title = "Tema no encontrado";
      copy = "Elegí un tema disponible en el mapa.";
    } else if (favoritesOnly) {
      title = "Todavía no guardaste preguntas";
      copy = "Marcá con una estrella las preguntas que quieras practicar por separado.";
    } else if (weakOnly) {
      title = "No hay preguntas para repasar";
      copy = "Cuando aparezcan errores o preguntas en aprendizaje, las vas a encontrar acá.";
    }
    card.innerHTML = `<div class="practice-empty">
      <span class="empty-star" aria-hidden="true">☆</span>
      <h2>${title}</h2>
      <p>${copy}</p>
      <div class="practice-empty-actions">
        <a class="primary-button" href="/practica">Práctica general</a>
        <a class="ghost-button" href="/temas">Ver temas</a>
      </div>
    </div>`;
  }

  function updateFavoriteButton() {
    const button = card.querySelector("[data-favorite]");
    if (!button || !currentQuestion) return;
    const favorite = store.isFavorite(state, currentQuestion.id);
    button.classList.toggle("active", favorite);
    button.setAttribute("aria-pressed", String(favorite));
    button.setAttribute("aria-label", favorite ? "Quitar de favoritas" : "Agregar a favoritas");
    button.title = favorite ? "Quitar de favoritas" : "Agregar a favoritas";
    button.querySelector("span").textContent = favorite ? "★" : "☆";
  }

  function toggleFavorite() {
    const favorite = store.toggleFavorite(state, currentQuestion.id);
    store.write(state);
    updateFavoriteButton();
    if (favoritesOnly && !favorite) {
      pool = pool.filter((id) => Number(id) !== Number(currentQuestion.id));
      modeDeck = store.shuffled(pool);
      modeIndex = 0;
      updateModeLabel();
    }
  }

  function renderQuestion() {
    feedback.hidden = true;
    nextButton.hidden = true;
    answeredCount.textContent = state.totalAnswered;
    updateModeLabel();
    const id = pickNext();
    if (id === null) {
      renderEmptyState();
      return;
    }
    currentQuestion = questionsById.get(id);
    state.currentQuestionId = id;
    state.lastQuestionId = id;
    store.write(state);

    const image = currentQuestion.image
      ? `<img class="question-image" src="${imageUrl(currentQuestion)}" alt="Imagen de la pregunta" loading="eager">`
      : "";
    const answers = currentQuestion.options.map((option) => `
      <button class="answer-button" type="button" data-answer="${store.escapeHtml(option.label)}">
        <span class="answer-label">${store.escapeHtml(option.label)}</span>
        <span class="answer-text">${store.escapeHtml(option.text)}</span>
      </button>`).join("");
    card.innerHTML = `
      <div class="question-card-top">
        <div class="question-meta"><span>${store.escapeHtml(currentQuestion.section)}</span><span>Fuente: pág. ${currentQuestion.source_page}</span></div>
        <button class="favorite-button" type="button" data-favorite aria-pressed="false"><span aria-hidden="true">☆</span></button>
      </div>
      <h2>${store.escapeHtml(currentQuestion.question)}</h2>
      ${image}<div class="answer-list">${answers}</div>`;
    updateFavoriteButton();
    card.querySelector("[data-favorite]").addEventListener("click", toggleFavorite);
    card.querySelectorAll("[data-answer]").forEach((button) => button.addEventListener("click", answer));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function answer(event) {
    const selected = event.currentTarget.dataset.answer;
    const correct = selected === currentQuestion.correct_option;
    card.querySelectorAll("[data-answer]").forEach((button) => {
      button.disabled = true;
      if (button.dataset.answer === currentQuestion.correct_option) button.classList.add("correct");
      if (!correct && button.dataset.answer === selected) button.classList.add("wrong");
    });

    state.totalAnswered += 1;
    state.correctAnswered += correct ? 1 : 0;
    state.streak = correct ? state.streak + 1 : 0;
    state.bestStreak = Math.max(state.bestStreak, state.streak);
    const key = String(currentQuestion.id);
    const stat = state.stats[key] || { shown: 0, mistakes: 0, correctStreak: 0, lastCorrect: null };
    stat.shown += 1;
    stat.mistakes += correct ? 0 : 1;
    stat.correctStreak = correct ? stat.correctStreak + 1 : 0;
    stat.lastCorrect = correct;
    state.stats[key] = stat;
    state.retryQueue = state.retryQueue.filter((item) => Number(item.id) !== Number(currentQuestion.id));

    if (!correct) {
      const delay = 10 + Math.floor(Math.random() * 11);
      state.retryQueue.push({ id: Number(currentQuestion.id), dueAt: state.totalAnswered + delay });
      feedback.textContent = `Incorrecto. Esta pregunta volverá dentro de ${delay} preguntas.`;
      feedback.className = "practice-feedback bad";
    } else {
      feedback.textContent = "¡Correcto!";
      feedback.className = "practice-feedback good";
    }
    state.currentQuestionId = null;
    store.write(state);
    answeredCount.textContent = state.totalAnswered;
    feedback.hidden = false;
    nextButton.hidden = false;
    nextButton.focus({ preventScroll: true });
  }

  nextButton.addEventListener("click", renderQuestion);
  renderQuestion();
});
