document.addEventListener("DOMContentLoaded", () => {
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]")?.value;

  // Avisos com a identidade visual do QTS (marrom, dourado, azul e branco).
  function avisoQTS(mensagem, tipo = "info", confirmar = false) {
    return new Promise(resolve => {
      let modal = document.getElementById("qts-aviso-modal");
      if (!modal) {
        modal = document.createElement("div");
        modal.id = "qts-aviso-modal";
        modal.innerHTML = `
          <div class="qts-aviso-backdrop">
            <section class="qts-aviso-card" role="alertdialog" aria-modal="true" aria-labelledby="qts-aviso-titulo">
              <div class="qts-aviso-faixa"></div>
              <div class="qts-aviso-conteudo">
                <div class="qts-aviso-icone" aria-hidden="true">!</div>
                <h2 id="qts-aviso-titulo">Sistema QTS</h2>
                <p id="qts-aviso-mensagem"></p>
                <div class="qts-aviso-acoes">
                  <button type="button" class="qts-aviso-cancelar">Cancelar</button>
                  <button type="button" class="qts-aviso-ok">Entendi</button>
                </div>
              </div>
            </section>
          </div>`;
        const style = document.createElement("style");
        style.textContent = `
          #qts-aviso-modal .qts-aviso-backdrop{position:fixed;inset:0;z-index:99999;background:rgba(22,19,17,.58);display:flex;align-items:center;justify-content:center;padding:18px}
          #qts-aviso-modal .qts-aviso-card{width:min(100%,460px);background:#fff;border:1px solid #e2d8c8;border-radius:14px;overflow:hidden;box-shadow:0 18px 55px rgba(0,0,0,.28);font-family:inherit;color:#292421}
          #qts-aviso-modal .qts-aviso-faixa{height:6px;background:#c98c25}
          #qts-aviso-modal[data-tipo="erro"] .qts-aviso-faixa{background:#a52a2a}
          #qts-aviso-modal[data-tipo="sucesso"] .qts-aviso-faixa{background:#16834a}
          #qts-aviso-modal .qts-aviso-conteudo{padding:24px}
          #qts-aviso-modal .qts-aviso-icone{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;background:#f5ead6;color:#8b5a12;font-weight:800;font-size:22px;margin-bottom:12px}
          #qts-aviso-modal[data-tipo="erro"] .qts-aviso-icone{background:#f8e8e8;color:#a52a2a}
          #qts-aviso-modal[data-tipo="sucesso"] .qts-aviso-icone{background:#e4f4ea;color:#16834a}
          #qts-aviso-modal h2{font-size:19px;margin:0 0 10px;color:#292421}
          #qts-aviso-modal p{font-size:15px;line-height:1.55;margin:0;color:#514943;overflow-wrap:anywhere}
          #qts-aviso-modal .qts-aviso-acoes{display:flex;justify-content:flex-end;gap:10px;margin-top:24px;flex-wrap:wrap}
          #qts-aviso-modal button{font:inherit;font-weight:700;border-radius:8px;padding:10px 18px;cursor:pointer;border:1px solid #d2c5b4;background:#fff;color:#292421}
          #qts-aviso-modal .qts-aviso-ok{background:#292421;color:#fff;border-color:#292421}
          #qts-aviso-modal button:focus-visible{outline:3px solid #c98c25;outline-offset:2px}
          @media(max-width:480px){#qts-aviso-modal .qts-aviso-conteudo{padding:20px}#qts-aviso-modal .qts-aviso-acoes button{flex:1}}
        `;
        document.head.appendChild(style);
        document.body.appendChild(modal);
      }
      modal.dataset.tipo = tipo;
      modal.querySelector("#qts-aviso-mensagem").textContent = mensagem;
      modal.querySelector("#qts-aviso-titulo").textContent = tipo === "erro" ? "Atenção" : tipo === "sucesso" ? "Concluído" : "Sistema QTS";
      modal.querySelector(".qts-aviso-icone").textContent = tipo === "erro" ? "!" : tipo === "sucesso" ? "✓" : "i";
      const cancel = modal.querySelector(".qts-aviso-cancelar");
      const ok = modal.querySelector(".qts-aviso-ok");
      cancel.style.display = confirmar ? "inline-block" : "none";
      ok.textContent = confirmar ? "Confirmar" : "Entendi";
      modal.style.display = "block";
      const fechar = valor => {
        modal.style.display = "none";
        ok.removeEventListener("click", onOk);
        cancel.removeEventListener("click", onCancel);
        modal.removeEventListener("click", onBackdrop);
        document.removeEventListener("keydown", onKey);
        resolve(valor);
      };
      const onOk = () => fechar(true);
      const onCancel = () => fechar(false);
      const onBackdrop = e => { if (e.target === modal.querySelector(".qts-aviso-backdrop")) fechar(false); };
      const onKey = e => { if (e.key === "Escape") fechar(false); };
      ok.addEventListener("click", onOk);
      cancel.addEventListener("click", onCancel);
      modal.addEventListener("click", onBackdrop);
      document.addEventListener("keydown", onKey);
      ok.focus();
    });
  }

  function atualizarComoMarcada(btn, aulaId) {
    const cell = btn.closest("td");
    const disciplina = document.querySelector(".qts-sheet .sheet-toolbar p")?.textContent?.trim() || "Disciplina";
    const professor = document.querySelector(".hero-user strong")?.textContent?.trim() || "Instrutor";
    cell.classList.remove("available", "occupied", "confirmed");
    cell.classList.add("mine");
    cell.innerHTML = `
      <div class="lesson-cell">
        <span class="cell-status mine">MINHA MARCAÇÃO</span>
        <strong>${disciplina}</strong>
        <small>${professor}</small>
        <button type="button" class="unmark-cell" data-url="/professor/desmarcar/${aulaId}/">Desmarcar</button>
      </div>`;
    ligarDesmarcacao(cell.querySelector(".unmark-cell"));
  }

  function atualizarComoLivre(btn) {
    const cell = btn.closest("td");
    const horario = cell.querySelector(".time-cell");
    cell.classList.remove("mine", "occupied", "confirmed");
    cell.classList.add("available");
    const aula = btn.closest(".lesson-cell");
    const horarioId = btn.dataset.horario || cell.dataset.horario;
    const data = cell.dataset.data;
    cell.innerHTML = `
      <button type="button" class="mark-cell" data-horario="${horarioId}" data-data="${data}" data-disciplina="${document.querySelector(".qts-sheet")?.dataset.disciplina || ""}" data-turma="${document.querySelector(".qts-sheet")?.dataset.turma || ""}">
        <span>＋</span><strong>Marcar aula</strong><small>50 min</small>
      </button>`;
    ligarMarcacao(cell.querySelector(".mark-cell"));
  }

  function ligarMarcacao(btn) {
    if (!btn) return;
    btn.addEventListener("click", async () => {
      const disciplina = btn.dataset.disciplina;
      const data = btn.dataset.data;
      const horario = btn.dataset.horario;
      if (!disciplina) {
        avisoQTS("Sua disciplina ainda não foi definida pela Gestão.", "erro");
        return;
      }
      btn.disabled = true;
      try {
        const fd = new FormData();
        fd.append("disciplina", disciplina);
        fd.append("turma", btn.dataset.turma || document.querySelector(".qts-sheet")?.dataset.turma || "");
        fd.append("horario", horario);
        fd.append("data", data);
        fd.append("csrfmiddlewaretoken", csrf);
        const response = await fetch("/professor/marcar/", {method:"POST",body:fd,headers:{"X-Requested-With":"XMLHttpRequest"}});
        const result = await response.json();
        if (result.ok) {
          atualizarComoMarcada(btn, result.aula_id);
        } else {
          avisoQTS(result.erro || "Não foi possível registrar a aula.", "erro");
          btn.disabled = false;
        }
      } catch (error) {
        avisoQTS("Não foi possível comunicar com o servidor. Tente novamente.", "erro");
        btn.disabled = false;
      }
    });
  }

  function ligarDesmarcacao(btn) {
    if (!btn) return;
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const response = await fetch(btn.dataset.url, {
          method:"POST",
          headers:{
            "X-Requested-With":"XMLHttpRequest",
            "X-CSRFToken": csrf
          }
        });
        const result = await response.json();
        if (result.ok) {
          const cell = btn.closest("td");
          const data = cell.dataset.data;
          const horario = cell.dataset.horario;
          cell.classList.remove("mine","occupied","confirmed");
          cell.classList.add("available");
          const disciplina = document.querySelector(".qts-sheet")?.dataset.disciplina || "";
          cell.innerHTML = `
            <button type="button" class="mark-cell" data-horario="${horario}" data-data="${data}" data-disciplina="${disciplina}" data-turma="${document.querySelector(".qts-sheet")?.dataset.turma || ""}">
              <span>＋</span><strong>Marcar aula</strong><small>50 min</small>
            </button>`;
          ligarMarcacao(cell.querySelector(".mark-cell"));
        } else {
          avisoQTS(result.erro || "Não foi possível retirar a marcação.", "erro");
          btn.disabled = false;
        }
      } catch (error) {
        avisoQTS("Não foi possível comunicar com o servidor. Tente novamente.", "erro");
        btn.disabled = false;
      }
    });
  }

  document.querySelectorAll(".mark-cell").forEach(ligarMarcacao);
  document.querySelectorAll(".unmark-cell").forEach(ligarDesmarcacao);
});