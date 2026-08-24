document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const state = store.read();
  const practiceLabel = document.querySelector("#practice-label");
  const progressCopy = document.querySelector("#home-progress-copy");
  const favoritesCopy = document.querySelector("#home-favorites-copy");
  const favorites = state.favoriteIds.length;
  favoritesCopy.textContent = favorites
    ? `${favorites} ${favorites === 1 ? "pregunta guardada" : "preguntas guardadas"}`
    : "Todavía no guardaste preguntas";
  if (state.totalAnswered > 0) {
    practiceLabel.textContent = "Continuar práctica";
    const gaps = Object.keys(state.stats).filter((id) => store.questionStatus(state, id) === "gap").length;
    progressCopy.textContent = `${state.totalAnswered} respondidas · ${gaps} para repasar`;
  }
});
