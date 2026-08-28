(() => {
  "use strict";

  const KEY = "practica-b-progress-v1";
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const authenticated = document.body.dataset.authenticated === "true";
  const username = document.body.dataset.username || null;
  let syncTimer = null;
  let contentPromise = null;

  function freshState() {
    return {
      version: 1,
      owner: null,
      updatedAt: new Date().toISOString(),
      totalAnswered: 0,
      correctAnswered: 0,
      streak: 0,
      bestStreak: 0,
      stats: {},
      retryQueue: [],
      favoriteIds: [],
      deck: [],
      deckIndex: 0,
      currentQuestionId: null,
      lastQuestionId: null,
      examProgress: {},
      activeExam: null,
      lastExamResult: null,
    };
  }

  function normalize(value) {
    if (!value || value.version !== 1 || typeof value.stats !== "object") return freshState();
    const favoriteIds = Array.isArray(value.favoriteIds)
      ? [...new Set(value.favoriteIds.map(Number).filter(Number.isFinite))]
      : [];
    const examProgress = value.examProgress && typeof value.examProgress === "object"
      ? value.examProgress
      : {};
    return {
      ...freshState(),
      ...value,
      stats: value.stats || {},
      retryQueue: Array.isArray(value.retryQueue) ? value.retryQueue : [],
      favoriteIds,
      examProgress,
      activeExam: value.activeExam && typeof value.activeExam === "object" ? value.activeExam : null,
      lastExamResult: value.lastExamResult && typeof value.lastExamResult === "object" ? value.lastExamResult : null,
    };
  }

  function read() {
    try { return normalize(JSON.parse(localStorage.getItem(KEY))); }
    catch (_) { return freshState(); }
  }

  function write(state, { sync = true } = {}) {
    state.updatedAt = new Date().toISOString();
    if (authenticated) state.owner = username;
    localStorage.setItem(KEY, JSON.stringify(state));
    window.dispatchEvent(new CustomEvent("practica:progress", { detail: state }));
    if (authenticated && sync) scheduleSync(state);
    return state;
  }

  function clear() {
    localStorage.removeItem(KEY);
  }

  async function upload(state) {
    const response = await fetch("/api/progress", {
      method: "PUT",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify(state),
    });
    if (!response.ok) throw new Error("No se pudo sincronizar el progreso");
  }

  function scheduleSync(state) {
    clearTimeout(syncTimer);
    syncTimer = setTimeout(() => upload(state).catch(() => {}), 250);
  }

  async function initializeSync() {
    let local = read();
    if (!authenticated) return local;
    try {
      const response = await fetch("/api/progress", { headers: { "Accept": "application/json" } });
      if (!response.ok) return local;
      const data = await response.json();
      if (data.progress) {
        const remote = normalize(data.progress);
        const localBelongsToUser = local.owner === username;
        if (localBelongsToUser && Date.parse(local.updatedAt) > Date.parse(remote.updatedAt)) {
          await upload(local);
        } else {
          remote.owner = username;
          localStorage.setItem(KEY, JSON.stringify(remote));
          local = remote;
        }
      } else {
        local.owner = username;
        write(local, { sync: false });
        await upload(local);
      }
    } catch (_) {
      // The local copy remains usable when the network is unavailable.
    }
    return local;
  }

  function loadContent() {
    if (!contentPromise) {
      contentPromise = Promise.all([
        fetch("/static/data/questions.json").then((response) => response.json()),
        fetch("/static/data/topics.json").then((response) => response.json()),
        fetch("/static/data/exam_tickets.json").then((response) => response.json()),
      ]).then(([questions, topics, tickets]) => ({
        questions: questions.questions.filter((question) => question.correct_option !== null),
        metadata: questions.metadata,
        topics: topics.topics,
        tickets,
      }));
    }
    return contentPromise;
  }

  function questionStatus(state, questionId) {
    const stat = state.stats[String(questionId)];
    if (!stat) return "unseen";
    const queued = state.retryQueue.some((item) => Number(item.id) === Number(questionId));
    if (stat.lastCorrect === false || queued) return "gap";
    if ((stat.correctStreak || 0) >= 2) return "mastered";
    return "learning";
  }

  function isFavorite(state, questionId) {
    return state.favoriteIds.some((id) => Number(id) === Number(questionId));
  }

  function toggleFavorite(state, questionId) {
    const id = Number(questionId);
    state.favoriteIds = isFavorite(state, id)
      ? state.favoriteIds.filter((favoriteId) => Number(favoriteId) !== id)
      : [...state.favoriteIds, id];
    return isFavorite(state, id);
  }

  function shuffled(values) {
    const result = [...values];
    for (let index = result.length - 1; index > 0; index -= 1) {
      const swap = Math.floor(Math.random() * (index + 1));
      [result[index], result[swap]] = [result[swap], result[index]];
    }
    return result;
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>'"]/g, (character) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
    })[character]);
  }

  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (form.matches("[data-registration-form]")) {
      form.querySelector('[name="guest_progress"]').value = JSON.stringify(read());
    }
    if (form.matches("[data-clear-local-on-logout]")) clear();
  });

  const ready = initializeSync();
  window.PracticaStore = {
    KEY, authenticated, username, csrf, ready, read, write, clear, freshState,
    loadContent, questionStatus, isFavorite, toggleFavorite, shuffled, escapeHtml,
  };
})();
