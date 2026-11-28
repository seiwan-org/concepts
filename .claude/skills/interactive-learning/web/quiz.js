export function renderQuiz(block, answer, saveAnswer) {
  const form = document.createElement("form");
  form.className = "block quiz";

  const fieldset = document.createElement("fieldset");
  const question = document.createElement("legend");
  question.id = `question-${block.id}`;
  question.textContent = block.question;
  fieldset.append(question);
  form.setAttribute("aria-labelledby", question.id);

  const choices = document.createElement("div");
  choices.className = "choices";
  const radios = new Map();
  for (const choice of block.choices) {
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "choice";
    radio.value = choice.id;
    radio.required = true;

    const label = document.createElement("label");
    label.className = "choice";
    const text = document.createElement("span");
    text.textContent = choice.text;
    label.append(radio, text);
    choices.append(label);
    radios.set(choice.id, radio);
  }
  fieldset.append(choices);
  form.append(fieldset);

  const actions = document.createElement("div");
  actions.className = "actions";
  const submit = document.createElement("button");
  submit.type = "submit";
  submit.className = "action";
  submit.textContent = "回答を確定";
  submit.disabled = true;
  actions.append(submit);

  if (block.reading_id) {
    const link = document.createElement("a");
    link.href = `#reading-${block.reading_id}`;
    link.textContent = "関連する読み物へ";
    actions.append(link);
  }

  const status = document.createElement("div");
  status.className = "feedback";
  status.setAttribute("role", "status");
  form.append(actions, status);

  function showAnswer(result) {
    radios.get(result.choice_id).checked = true;
    fieldset.disabled = true;
    submit.textContent = "回答済み";
    submit.setAttribute("aria-disabled", "true");
    status.className = `feedback ${result.correct ? "correct" : "incorrect"}`;
    const verdict = document.createElement("strong");
    verdict.textContent = result.correct ? "正解" : "不正解";
    const explanation = document.createElement("p");
    explanation.textContent = result.explanation;
    status.replaceChildren(verdict, explanation);
  }

  if (answer) {
    showAnswer(answer);
  } else {
    fieldset.addEventListener("change", () => {
      submit.disabled = false;
    });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (submit.hasAttribute("aria-disabled")) {
        return;
      }
      const choiceId = new FormData(form).get("choice");
      submit.setAttribute("aria-disabled", "true");
      fieldset.disabled = true;
      status.className = "feedback";
      status.textContent = "回答を保存しています…";
      try {
        showAnswer(await saveAnswer(choiceId));
      } catch {
        status.className = "feedback error";
        status.textContent = "回答を保存できませんでした。もう一度お試しください。";
        fieldset.disabled = false;
        submit.removeAttribute("aria-disabled");
      }
    });
  }

  return form;
}
