document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const content = await store.loadContent();
  const state = store.read();
  const list = document.querySelector("#exam-ticket-list");
  const progress = state.examProgress || {};
  const completed = Object.values(progress).filter((item) => Number(item.attempts) > 0).length;
  const passed = Object.values(progress).filter((item) => item.passed).length;

  document.querySelector("#exams-completed").textContent = completed;
  document.querySelector("#exams-passed").textContent = passed;

  list.innerHTML = content.tickets.tickets.map((ticket) => {
    const number = Number(ticket.number);
    const result = progress[String(number)] || null;
    const active = Number(state.activeExam?.ticketId) === number;
    let status = '<span class="ticket-status untouched">Sin intentos</span>';
    let detail = "40 preguntas · 45 minutos";
    let action = "Empezar";
    if (result) {
      const passedClass = result.passed ? "passed" : "failed";
      status = `<span class="ticket-status ${passedClass}">${result.passed ? "Aprobado" : "En progreso"}</span>`;
      detail = `Mejor: ${Number(result.bestScore)}/40 · ${Number(result.attempts)} ${Number(result.attempts) === 1 ? "intento" : "intentos"}`;
      action = "Repetir";
    }
    if (active) {
      status = '<span class="ticket-status active">En curso</span>';
      const answered = Object.keys(state.activeExam.answers || {}).length;
      detail = `${answered}/40 respondidas`;
      action = "Continuar";
    }
    return `<a class="exam-ticket-card${active ? " is-active" : ""}" href="/simulacros/${number}">
      <span class="ticket-number">${String(number).padStart(2, "0")}</span>
      <span class="ticket-copy"><strong>Simulacro ${number}</strong><small>${detail}</small></span>
      <span class="ticket-action">${action} <span aria-hidden="true">›</span></span>
      ${status}
    </a>`;
  }).join("");

  document.querySelector("#random-ticket").addEventListener("click", () => {
    if (state.activeExam) {
      location.href = `/simulacros/${Number(state.activeExam.ticketId)}`;
      return;
    }
    const pending = content.tickets.tickets.filter((ticket) => !progress[String(ticket.number)]?.passed);
    const candidates = pending.length ? pending : content.tickets.tickets;
    const selected = candidates[Math.floor(Math.random() * candidates.length)];
    location.href = `/simulacros/${Number(selected.number)}`;
  });
});
