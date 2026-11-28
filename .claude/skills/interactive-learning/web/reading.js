const dialog = document.querySelector("#term-dialog");
const title = dialog.querySelector("#term-title");
const definition = dialog.querySelector("#term-definition");
const example = dialog.querySelector("#term-example");
const exampleText = example.querySelector("p");
let activeTerm;

dialog.addEventListener("close", () => {
  activeTerm?.focus();
  activeTerm = undefined;
});

function showTerm(button, term) {
  activeTerm = button;
  title.textContent = button.textContent;
  definition.textContent = term.definition;
  example.hidden = term.example === undefined;
  exampleText.textContent = term.example ?? "";
  dialog.showModal();
}

export function renderReading(block, isCompleted, saveReading) {
  const section = document.createElement("section");
  section.className = "block reading";

  const heading = document.createElement("h2");
  heading.id = `reading-${block.id}`;
  heading.tabIndex = -1;
  heading.textContent = block.heading;
  section.setAttribute("aria-labelledby", heading.id);
  section.append(heading);

  const terms = new Map((block.terms ?? []).map(term => [term.id, term]));
  for (const paragraph of block.paragraphs) {
    const text = document.createElement("p");
    for (const part of paragraph) {
      if (part.term_id === undefined) {
        text.append(part.text);
      } else {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "term";
        button.textContent = part.text;
        button.setAttribute("aria-haspopup", "dialog");
        button.addEventListener("click", () => showTerm(button, terms.get(part.term_id)));
        text.append(button);
      }
    }
    section.append(text);
  }

  const actions = document.createElement("div");
  actions.className = "actions";
  const finish = document.createElement("button");
  finish.type = "button";
  finish.className = "action";
  finish.textContent = "読了にする";
  actions.append(finish);

  const status = document.createElement("p");
  status.className = "feedback";
  status.setAttribute("role", "status");
  section.append(actions, status);

  function showCompleted() {
    finish.textContent = "読了済み";
    finish.setAttribute("aria-disabled", "true");
  }

  if (isCompleted) {
    showCompleted();
  } else {
    finish.addEventListener("click", async () => {
      if (finish.hasAttribute("aria-disabled")) {
        return;
      }
      finish.setAttribute("aria-disabled", "true");
      status.className = "feedback";
      status.textContent = "読了を保存しています…";
      try {
        await saveReading();
        showCompleted();
        status.textContent = "読了を保存しました。";
      } catch {
        status.className = "feedback error";
        status.textContent = "読了を保存できませんでした。もう一度お試しください。";
        finish.removeAttribute("aria-disabled");
      }
    });
  }

  return section;
}
