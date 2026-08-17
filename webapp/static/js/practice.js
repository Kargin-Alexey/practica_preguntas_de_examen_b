document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const content = await store.loadContent();
  const state = store.read();
  const questionsById = new Map(content.questions.map((question) => [Number(question.id), question]));
  const params = new URLSearchParams(location.search);
  const topicSlug = params.get("tema");
  const weakOnly = params.get("debiles") === "1";
  const topic = topicSlug ? content.topics.find((item) => item.slug === topicSlug) : null;
  let pool = topic ? topic.question_ids.map(Number).filter((id) => questionsById.has(id)) : [...questionsById.keys()];
  if (weakOnly) {
    const weak = pool.filter((id) => ["gap", "learning"].includes(store.questionStatus(state, id)));
    if (weak.length) pool = weak;
  }
  let modeDeck = topic ? store.shuffled(pool) : null;
  let modeIndex = 0;
  let currentQuestion = null;

  const card = document.querySelector("#question-card");
  const feedback = document.querySelector("#practice-feedback");
  const nextButton = document.querySelector("#next-question");
  const answeredCount = document.querySelector("#answered-count");
  const modeLabel = document.querySelector("#practice-mode");
  if (topic) modeLabel.textContent = weakOnly ? `Repaso · ${topic.name}` : topic.name;

  function pickNext() {
    const dueIndex = state.retryQueue.findIndex((item) =>
      Number(item.dueAt) <= state.totalAnswered && pool.includes(Number(item.id))
    );
    if (dueIndex >= 0) {
      const [due] = state.retryQueue.splice(dueIndex, 1);
      return Number(due.id);
    }

    if (topic) {
      if (modeIndex >= modeDeck.length) {
        modeDeck = store.shuffled(pool);
        modeIndex = 0;
      }
      return Number(modeDeck[modeIndex++]);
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

  function renderQuestion() {
    feedback.hidden = true;
    nextButton.hidden = true;
    answeredCount.textContent = state.totalAnswered;
    const id = pickNext();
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
      <div class="question-meta"><span>${store.escapeHtml(currentQuestion.section)}</span><span>Fuente: pág. ${currentQuestion.source_page}</span></div>
      <h2>${store.escapeHtml(currentQuestion.question)}</h2>
      ${image}<div class="answer-list">${answers}</div>`;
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
