document.addEventListener("DOMContentLoaded", async () => {
  const store = window.PracticaStore;
  await store.ready;
  const content = await store.loadContent();
  const state = store.read();
  const root = document.querySelector("#topic-detail");
  const topic = content.topics.find((item) => item.slug === root.dataset.topicSlug);
  if (!topic) {
    root.innerHTML = '<div class="topic-detail-card"><h1>Tema no encontrado</h1><a href="/temas">Volver al mapa</a></div>';
    return;
  }
  const counts = { mastered: 0, gap: 0, learning: 0, unseen: 0 };
  topic.question_ids.forEach((id) => { counts[store.questionStatus(state, id)] += 1; });
  root.innerHTML = `<article class="topic-detail-card">
    <a class="back-link" href="/temas">← Volver al mapa</a>
    <span class="eyebrow">Tema</span>
    <h1>${store.escapeHtml(topic.name)}</h1>
    <p>${store.escapeHtml(topic.description)}</p>
    <div class="stat-grid">
      <div><strong>${counts.mastered}</strong><span>Dominadas</span></div>
      <div><strong>${counts.gap}</strong><span>Con errores</span></div>
      <div><strong>${counts.learning}</strong><span>En aprendizaje</span></div>
      <div><strong>${counts.unseen}</strong><span>Sin practicar</span></div>
    </div>
    <div class="topic-detail-actions">
      <a class="primary-button" href="/practica?tema=${encodeURIComponent(topic.slug)}">Practicar este tema</a>
      ${(counts.gap || counts.learning) ? `<a class="ghost-button" href="/practica?tema=${encodeURIComponent(topic.slug)}&debiles=1">Repasar puntos débiles</a>` : ""}
    </div>
  </article>`;
});
