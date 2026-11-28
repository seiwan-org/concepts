const filters = document.querySelector("#library-filters");
const status = document.querySelector("#library-status");
const heading = document.querySelector("#library-view-title");
const content = document.querySelector("#library-content");
const materialsNav = document.querySelector("#show-materials");
const trashNav = document.querySelector("#show-trash");
const deleteDialog = document.querySelector("#delete-dialog");

const kinds = { quiz: "クイズ", reading: "読み物" };
const states = { not_started: "未着手", in_progress: "学習中", completed: "完了" };

let timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
let dateFormat;
let timeFormat;
let query = new URLSearchParams();
let view = "materials";
let material;
let pending = false;
let deletionPreview;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(label, activate, className = "library-button") {
  const node = element("button", label, className);
  node.type = "button";
  node.addEventListener("click", activate);
  return node;
}

function dateLabel(timestamp, withTime = false) {
  if (!timestamp) return "不明";
  return (withTime ? timeFormat : dateFormat).format(new Date(timestamp));
}

function showTimezone() {
  const options = { timeZone: timezone, dateStyle: "medium" };
  dateFormat = new Intl.DateTimeFormat("ja-JP", options);
  timeFormat = new Intl.DateTimeFormat("ja-JP", { ...options, timeStyle: "short" });
  document.querySelector("#library-timezone").textContent = `（${timezone}）`;
}

async function request(path, data) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const error = new Error();
    error.status = response.status;
    error.field = body.error?.field;
    throw error;
  }
  return response.json();
}

function libraryRequest(path, data) {
  return request("/library/api" + path, data);
}

function announce(message, error = false) {
  status.textContent = message;
  status.classList.toggle("error", error);
}

async function run(action) {
  if (pending) return;
  pending = true;
  content.setAttribute("aria-busy", "true");
  try {
    await action();
  } catch (error) {
    if (error.status === 404 || error.status === 409) {
      await refresh();
      announce("対象の状態が変わりました。表示を確認して、もう一度お試しください。", true);
    } else {
      announce("操作を完了できませんでした。もう一度お試しください。", true);
    }
  } finally {
    content.removeAttribute("aria-busy");
    pending = false;
  }
}

function materialPath(item) {
  return `/materials/${item.material_version_id}`;
}

function sessionPath(attempt) {
  return `/sessions/${attempt.session_id}`;
}

function openAttempt(item, action) {
  return run(async () => {
    const attempt = await libraryRequest(`${materialPath(item)}/${action}`, {});
    window.location.assign(attempt.url);
  });
}

function showView(next, item) {
  return run(async () => {
    view = next;
    material = item;
    filters.hidden = view !== "materials";
    for (const [name, nav] of [["materials", materialsNav], ["trash", trashNav]]) {
      if (view === name) nav.setAttribute("aria-current", "page");
      else nav.removeAttribute("aria-current");
    }
    heading.textContent = { materials: "教材一覧", attempts: "挑戦履歴", trash: "ゴミ箱" }[view];
    heading.hidden = false;
    content.replaceChildren();
    heading.focus();
    await refresh();
  });
}

async function getMaterials() {
  if (query.has("studied_from") || query.has("studied_through")) {
    query.set("timezone", timezone);
  }
  try {
    return (await libraryRequest(`/materials?${query}`)).materials;
  } catch (error) {
    // Some Python installations lack the IANA database used by the browser.
    if (error.status !== 400 || error.field !== "$.timezone" || timezone === "UTC") throw error;
    timezone = "UTC";
    showTimezone();
    query.set("timezone", timezone);
    return (await libraryRequest(`/materials?${query}`)).materials;
  }
}

async function refresh(message = "") {
  announce("読み込んでいます…");
  const focusWasInList = content.contains(document.activeElement);
  try {
    if (view === "materials") {
      const items = await getMaterials();
      renderMaterials(items);
      announce(`${message}教材 ${items.length} 件`);
    } else if (view === "attempts") {
      const { attempts } = await libraryRequest(`${materialPath(material)}/attempts`);
      renderAttempts(attempts);
      announce(`${message}挑戦 ${attempts.length} 件`);
    } else {
      const { materials, attempts } = await libraryRequest("/trash");
      renderTrash(materials, attempts);
      announce(`${message}教材 ${materials.length} 件・挑戦 ${attempts.length} 件`);
    }
  } catch (error) {
    content.replaceChildren(button("再読み込み", () => run(() => refresh(message))));
    const detail = error.status === 404 && view === "attempts"
      ? "この教材の履歴を表示できません。教材一覧を確認してください。"
      : "一覧を読み込めませんでした。";
    announce(message + detail, true);
  }
  if (focusWasInList) heading.focus();
}

function row(title, description, selectionLabel) {
  const item = element("li", undefined, "library-row");
  const checkLabel = element("label", undefined, "library-checkbox");
  const checkbox = element("input");
  checkbox.type = "checkbox";
  checkLabel.append(checkbox, element("span", selectionLabel, "visually-hidden"));
  const main = element("div", undefined, "library-row-main");
  main.append(element("h3", title), element("p", description, "library-meta"));
  const actions = element("div", undefined, "library-actions");
  item.append(checkLabel, main, actions);
  return { item, checkbox, actions };
}

function selectionToolbar(rows, actions) {
  const toolbar = element("div", undefined, "library-actions library-toolbar");
  const counter = element("span", "0 件選択");
  const allLabel = element("label", undefined, "library-checkbox");
  const all = element("input");
  all.type = "checkbox";
  all.disabled = rows.length === 0;
  allLabel.append(all, "すべて選択");
  const buttons = actions.map(([label, callback, className]) =>
    button(label, () => {
      const selection = { material_ids: [], session_ids: [] };
      for (const { checkbox, value, key } of rows) {
        if (checkbox.checked) selection[key].push(value);
      }
      callback(selection);
    }, className));
  function update() {
    const count = rows.filter(({ checkbox }) => checkbox.checked).length;
    all.checked = count > 0 && count === rows.length;
    all.indeterminate = count > 0 && count < rows.length;
    counter.textContent = `${count} 件選択`;
    for (const control of buttons) control.disabled = count === 0;
  }
  for (const { checkbox } of rows) checkbox.addEventListener("change", update);
  all.addEventListener("change", () => {
    for (const { checkbox } of rows) checkbox.checked = all.checked;
    update();
  });
  toolbar.append(allLabel, counter, ...buttons);
  update();
  return toolbar;
}

function rowList(rows, emptyMessage) {
  if (rows.length === 0) return element("p", emptyMessage, "block library-empty");
  const list = element("ul", undefined, "library-rows");
  list.append(...rows.map(({ item }) => item));
  return list;
}

function changeTrash(action, selection, message) {
  return run(async () => {
    await libraryRequest(`/trash/${action}`, selection);
    await refresh(message);
  });
}

const moveToTrash = ["ゴミ箱へ移動", selection => changeTrash("move", selection, "ゴミ箱へ移動しました。")];

function renderMaterials(items) {
  const rows = items.map(item => {
    const { title, status, last_studied_at, attempt_count, saved_at } = item;
    const info = [
      item.kinds.map(kind => kinds[kind]).join(" / "),
      states[status],
      `最終学習日 ${dateLabel(last_studied_at)}`,
      `挑戦 ${attempt_count} 件`,
    ];
    if (saved_at) info.push("保存済み");
    const result = row(title, info.join("・"), `${title}を選択`);
    if (item.continue_session_id || status === "not_started") {
      const label = status === "in_progress" ? "続きから" : "学習を始める";
      result.actions.append(button(label, () => openAttempt(item, "resume"), "action"));
    }
    result.actions.append(
      button("履歴を見る", () => showView("attempts", item)),
      button("もう一度", () => openAttempt(item, "retry")),
      button(saved_at ? "保存を解除" : "保存", () => run(async () => {
        await libraryRequest(`${materialPath(item)}/saved`, { saved: !saved_at });
        await refresh(saved_at ? "保存を解除しました。" : "保存しました。");
      })),
    );
    return { ...result, key: "material_ids", value: item.material_version_id };
  });
  const empty = query.size ? "条件に一致する教材がありません。" : "教材がありません。";
  content.replaceChildren(selectionToolbar(rows, [moveToTrash]), rowList(rows, empty));
}

function disclosure(label, load) {
  const details = element("details", undefined, "library-details");
  const summary = element("summary", label);
  const body = element("div");
  let loading = false;
  let loaded = false;
  async function populate() {
    if (loading || loaded) return;
    loading = true;
    const notice = element("p", "読み込んでいます…");
    notice.setAttribute("role", "status");
    const restoreFocus = body.contains(document.activeElement);
    body.replaceChildren(notice);
    try {
      body.replaceChildren(await load());
      loaded = true;
    } catch {
      notice.textContent = "結果を読み込めませんでした。";
      body.append(button("再読み込み", populate));
    } finally {
      loading = false;
      if (restoreFocus && details.open) summary.focus();
    }
  }
  details.append(summary, body);
  details.addEventListener("toggle", () => {
    if (details.open) populate();
  });
  return details;
}

async function attemptResult(attempt) {
  const path = sessionPath(attempt);
  const result = await request("/api" + path);
  const wrong = result.answers.filter(answer => !answer.correct);
  const questions = new Map(result.material.blocks.map(block => [block.id, block]));
  const detail = element("div");
  detail.append(element("p",
    `正解 ${result.answers.length - wrong.length} 件・誤答 ${wrong.length} 件・読了 ${result.completed_reading_ids.length} 件`));
  for (const answer of wrong) {
    const question = questions.get(answer.question_id);
    detail.append(disclosure(question.question, async () => {
      const data = await libraryRequest(`${path}/questions/${encodeURIComponent(answer.question_id)}`);
      const choice = id => data.choices.find(item => item.id === id).text;
      const feedback = element("div", undefined, "feedback incorrect");
      feedback.append(
        element("p", `選んだ回答　${choice(data.choice_id)}`),
        element("p", `正解　${choice(data.correct_choice_id)}`),
        element("p", data.explanation),
      );
      return feedback;
    }));
  }
  return detail;
}

function renderAttempts(attempts) {
  const rows = attempts.map((attempt, index) => {
    const title = `挑戦 ${attempts.length - index}`;
    const info = [
      states[attempt.status],
      `開始 ${dateLabel(attempt.started_at, true)}`,
      `最終学習 ${dateLabel(attempt.last_studied_at, true)}`,
      `進捗 ${attempt.answered_count + attempt.completed_reading_count} / ${attempt.block_count}`,
    ].join("・");
    const result = row(title, info, `${title}を選択`);
    const link = element("a", "この挑戦を開く");
    link.href = sessionPath(attempt);
    result.actions.append(link);
    result.item.append(disclosure("結果・誤答を見る", () => attemptResult(attempt)));
    return { ...result, key: "session_ids", value: attempt.session_id };
  });
  content.replaceChildren(
    element("p", material.title, "library-material-title"),
    selectionToolbar(rows, [moveToTrash]),
    rowList(rows, "挑戦履歴がありません。"),
  );
}

function renderTrash(materials, attempts) {
  const materialRows = materials.map(item => ({
    ...row(item.title, `移動日 ${dateLabel(item.trashed_at, true)}・挑戦 ${item.attempt_count} 件`,
      `${item.title}の教材を選択`),
    key: "material_ids",
    value: item.material_version_id,
  }));
  const attemptRows = attempts.map(item => ({
    ...row(item.title, `開始 ${dateLabel(item.started_at, true)}・移動日 ${dateLabel(item.trashed_at, true)}`,
      `${item.title}の挑戦（開始 ${dateLabel(item.started_at, true)}）を選択`),
    key: "session_ids",
    value: item.session_id,
  }));
  const restore = ["復元", selection => changeTrash("restore", selection, "復元しました。")];
  content.replaceChildren(
    selectionToolbar([...materialRows, ...attemptRows], [restore, ["完全に削除", confirmDeletion, "library-button danger"]]),
    element("h3", "教材", "library-group-title"),
    rowList(materialRows, "ゴミ箱に教材はありません。"),
    element("h3", "個別の挑戦履歴", "library-group-title"),
    rowList(attemptRows, "ゴミ箱に個別の挑戦履歴はありません。"),
  );
}

function confirmDeletion(selection) {
  return run(async () => {
    deletionPreview = await libraryRequest("/trash/preview", selection);
    document.querySelector("#delete-count").textContent =
      `削除される挑戦は合計 ${deletionPreview.attempt_count} 件です。削除後は復元できません。`;
    document.querySelector("#delete-targets").replaceChildren(
      ...deletionPreview.materials.map(item => element("li",
        `${item.title}（${item.delete_material ? "教材と挑戦" : "挑戦のみ"} ${item.attempt_count} 件）`)),
    );
    deleteDialog.returnValue = "";
    deleteDialog.showModal();
  });
}

deleteDialog.addEventListener("close", () => {
  const preview = deletionPreview;
  deletionPreview = undefined;
  if (deleteDialog.returnValue === "delete") {
    run(async () => {
      await libraryRequest("/trash/delete", preview);
      await refresh("完全に削除しました。");
    });
  }
});

materialsNav.addEventListener("click", () => showView("materials"));
trashNav.addEventListener("click", () => showView("trash"));
filters.addEventListener("submit", event => {
  event.preventDefault();
  run(async () => {
    const data = new FormData(filters);
    const from = data.get("studied_from");
    const through = data.get("studied_through");
    if (from && through && from > through) {
      announce("終了日は開始日以降にしてください。", true);
      filters.elements.studied_through.focus();
      return;
    }
    query = new URLSearchParams([...data].filter(([, value]) => value.trim() !== ""));
    await refresh();
  });
});
document.querySelector("#clear-filters").addEventListener("click", () => run(async () => {
  filters.reset();
  query = new URLSearchParams();
  await refresh();
}));
window.addEventListener("pageshow", event => {
  if (event.persisted) run(() => refresh());
});

showTimezone();
heading.textContent = "教材一覧";
heading.hidden = false;
run(() => refresh());
