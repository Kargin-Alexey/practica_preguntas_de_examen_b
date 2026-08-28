document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const state = store.read();
  const practiceLabel = document.querySelector("#practice-label");
  const progressCopy = document.querySelector("#home-progress-copy");
  const favoritesCopy = document.querySelector("#home-favorites-copy");
  const examsCopy = document.querySelector("#home-exams-copy");
  const favorites = state.favoriteIds.length;
  favoritesCopy.textContent = favorites
    ? `${favorites} ${favorites === 1 ? "pregunta guardada" : "preguntas guardadas"}`
    : "Todavía no guardaste preguntas";
  const completedExams = Object.values(state.examProgress).filter((ticket) => Number(ticket.attempts) > 0).length;
  const passedExams = Object.values(state.examProgress).filter((ticket) => ticket.passed).length;
  if (state.activeExam) examsCopy.textContent = `Simulacro ${state.activeExam.ticketId} en curso`;
  else if (completedExams) examsCopy.textContent = `${passedExams} aprobados · ${completedExams} realizados`;
  if (state.totalAnswered > 0) {
    practiceLabel.textContent = "Continuar práctica";
    const gaps = Object.keys(state.stats).filter((id) => store.questionStatus(state, id) === "gap").length;
    progressCopy.textContent = `${state.totalAnswered} respondidas · ${gaps} para repasar`;
  }
});
