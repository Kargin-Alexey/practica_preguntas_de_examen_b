document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const state = store.read();
  const statuses = Object.keys(state.stats).map((id) => store.questionStatus(state, id));
  const accuracy = state.totalAnswered ? Math.round((state.correctAnswered / state.totalAnswered) * 100) : 0;
  document.querySelector("#accuracy-value").textContent = `${accuracy}%`;
  document.querySelector("#profile-answered").textContent = `${state.totalAnswered} preguntas`;
  document.querySelector("#profile-streak").textContent = `Racha actual: ${state.streak}`;
  document.querySelector("#profile-correct").textContent = state.correctAnswered;
  document.querySelector("#profile-best").textContent = state.bestStreak;
  document.querySelector("#profile-gaps").textContent = statuses.filter((status) => status === "gap").length;
  document.querySelector("#profile-mastered").textContent = statuses.filter((status) => status === "mastered").length;
  const examResults = Object.values(state.examProgress);
  const passedExams = examResults.filter((result) => result.passed).length;
  const examAttempts = examResults.reduce((total, result) => total + Number(result.attempts || 0), 0);
  document.querySelector("#profile-exams").textContent = `${passedExams} de 23 aprobados`;
  document.querySelector("#profile-exam-attempts").textContent = examAttempts
    ? `${examAttempts} ${examAttempts === 1 ? "intento realizado" : "intentos realizados"}`
    : "Todavía no realizaste ningún examen";

  document.querySelector("#reset-progress").addEventListener("click", () => {
    if (!confirm("¿Borrar todo tu progreso? Esta acción no se puede deshacer.")) return;
    store.write(store.freshState());
    location.reload();
  });
});
