import { renderQuiz } from "./quiz.js";
import { renderReading } from "./reading.js";

const title = document.querySelector("#lesson-title");
const blocks = document.querySelector("#lesson-blocks");
const loadStatus = document.querySelector("#load-status");
const reloadButton = document.querySelector("#reload-lesson");
const progress = document.querySelector("#lesson-progress");
const progressLabel = document.querySelector("#progress-label");
const progressBar = document.querySelector("#progress-bar");
const sessionPath = "/api" + window.location.pathname;

async function request(path = "", data) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  const response = await fetch(sessionPath + path, options);
  if (!response.ok) {
    throw new Error(`Session request failed (${response.status})`);
  }
  return response.json();
}

async function loadLesson() {
  if (reloadButton.hasAttribute("aria-disabled")) {
    return;
  }
  reloadButton.setAttribute("aria-disabled", "true");
  loadStatus.textContent = "教材を読み込んでいます…";

  try {
    const session = await request();
    const material = session.material;
    const answers = new Map(session.answers.map(answer => [answer.question_id, answer]));
    const completed = new Set([...answers.keys(), ...session.completed_reading_ids]);

    function updateProgress() {
      const total = material.blocks.length;
      progressBar.value = completed.size;
      progressLabel.textContent = completed.size === total
        ? `学習完了（${total} / ${total}）`
        : `学習の進捗 ${completed.size} / ${total}`;
    }

    async function save(action, id, data) {
      const result = await request(`/${action}/${id}`, data);
      completed.add(id);
      updateProgress();
      return result;
    }

    const content = document.createDocumentFragment();
    for (const block of material.blocks) {
      if (block.type === "quiz") {
        content.append(renderQuiz(block, answers.get(block.id),
          choiceId => save("answers", block.id, { choice_id: choiceId })));
      } else if (block.type === "reading") {
        content.append(renderReading(block, completed.has(block.id),
          () => save("readings", block.id, {})));
      }
    }

    title.textContent = material.title;
    document.title = material.title;
    blocks.replaceChildren(content);
    progressBar.max = material.blocks.length;
    updateProgress();
    progress.hidden = false;
    loadStatus.textContent = "";
    if (document.activeElement === reloadButton) {
      title.tabIndex = -1;
      title.focus();
    }
    reloadButton.hidden = true;
  } catch {
    loadStatus.textContent = "教材を読み込めませんでした。もう一度お試しください。";
    reloadButton.hidden = false;
  } finally {
    reloadButton.removeAttribute("aria-disabled");
  }
}

reloadButton.addEventListener("click", loadLesson);
loadLesson();
