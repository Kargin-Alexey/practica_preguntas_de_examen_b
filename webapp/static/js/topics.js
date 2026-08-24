document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const [{ topics }, state] = [await store.loadContent(), store.read()];
  const list = document.querySelector("#topics-list");
  const totals = { mastered: 0, gap: 0, learning: 0, unseen: 0 };

  const summaries = topics.map((topic) => {
    const counts = { mastered: 0, gap: 0, learning: 0, unseen: 0 };
    topic.question_ids.forEach((id) => { counts[store.questionStatus(state, id)] += 1; });
    Object.keys(totals).forEach((key) => { totals[key] += counts[key]; });
    return { topic, counts, total: topic.question_ids.length };
  }).sort((a, b) => b.counts.gap - a.counts.gap || b.counts.learning - a.counts.learning || a.topic.name.localeCompare(b.topic.name));

  document.querySelector("#mastered-total").textContent = totals.mastered;
  document.querySelector("#gaps-total").textContent = totals.gap;
  document.querySelector("#unseen-total").textContent = totals.unseen;

  list.innerHTML = summaries.map(({ topic, counts, total }) => {
    const width = (value) => `${(value / total) * 100}%`;
    const weakLink = counts.gap || counts.learning
      ? `<a class="weak-link" href="/practica?tema=${encodeURIComponent(topic.slug)}&debiles=1">Puntos débiles</a>`
      : "";
    return `<article class="topic-card">
      <div class="topic-card-top">
        <div><h2>${store.escapeHtml(topic.name)}</h2><p>${total} preguntas</p></div>
        ${counts.gap ? `<span class="topic-gap-count">${counts.gap} con errores</span>` : ""}
      </div>
      <div class="progress-bar" aria-label="Progreso del tema">
        <span class="bar-mastered" style="width:${width(counts.mastered)}"></span>
        <span class="bar-learning" style="width:${width(counts.learning)}"></span>
        <span class="bar-gap" style="width:${width(counts.gap)}"></span>
        <span class="bar-unseen" style="width:${width(counts.unseen)}"></span>
      </div>
      <div class="topic-legend"><span>${counts.mastered} dominadas</span><span>${counts.learning} aprendiendo</span><span>${counts.unseen} sin ver</span></div>
      <div class="topic-actions">
        <a href="/temas/${encodeURIComponent(topic.slug)}">Ver detalle</a>
        <div><a class="practice-topic-link" href="/practica?tema=${encodeURIComponent(topic.slug)}">Practicar tema</a>${weakLink}</div>
      </div>
    </article>`;
  }).join("");
});
