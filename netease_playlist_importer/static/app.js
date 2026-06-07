const fileInput = document.querySelector("#fileInput");
const pasteText = document.querySelector("#pasteText");
const pasteMode = document.querySelector("#pasteMode");
const playlistName = document.querySelector("#playlistName");
const replaceToggle = document.querySelector("#replaceToggle");
const analyzeBtn = document.querySelector("#analyzeBtn");
const importBtn = document.querySelector("#importBtn");
const stageText = document.querySelector("#stageText");
const progressText = document.querySelector("#progressText");
const progressBar = document.querySelector("#progressBar");
const resultBlock = document.querySelector("#resultBlock");
const totalCount = document.querySelector("#totalCount");
const matchedCount = document.querySelector("#matchedCount");
const uniqueCount = document.querySelector("#uniqueCount");
const unmatchedCount = document.querySelector("#unmatchedCount");
const unmatchedList = document.querySelector("#unmatchedList");
const verifyList = document.querySelector("#verifyList");
const excelTab = document.querySelector("#excelTab");
const pasteTab = document.querySelector("#pasteTab");
const excelPane = document.querySelector("#excelPane");
const pastePane = document.querySelector("#pastePane");

let analysisJobId = null;
let analysisResult = null;
let inputMode = "excel";

function setInputMode(mode) {
  inputMode = mode;
  const excel = mode === "excel";
  excelTab.classList.toggle("active", excel);
  pasteTab.classList.toggle("active", !excel);
  excelPane.classList.toggle("active", excel);
  pastePane.classList.toggle("active", !excel);
  stageText.textContent = excel ? "等待文件" : "等待粘贴";
}

function setProgress(stage, progress) {
  stageText.textContent = stage || "等待";
  progressText.textContent = `${progress || 0}%`;
  progressBar.style.width = `${progress || 0}%`;
}

function setBusy(isBusy) {
  analyzeBtn.disabled = isBusy;
  importBtn.disabled = isBusy || !analysisResult;
}

function readFileAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "请求失败");
  return data;
}

async function pollJob(jobId) {
  for (;;) {
    const response = await fetch(`/api/job?id=${encodeURIComponent(jobId)}`);
    const job = await response.json();
    if (!response.ok) throw new Error(job.error || "任务不存在");
    setProgress(job.stage, job.progress);
    if (job.status === "done") return job.result;
    if (job.status === "error") throw new Error(job.error || "任务失败");
    await new Promise((resolve) => setTimeout(resolve, 900));
  }
}

function renderAnalysis(result) {
  analysisResult = result;
  totalCount.textContent = result.trackCount;
  matchedCount.textContent = result.matchedCount;
  uniqueCount.textContent = result.uniqueCount;
  unmatchedCount.textContent = result.unmatched.length;

  resultBlock.classList.remove("empty");
  resultBlock.innerHTML = `
    <div><span class="ok">匹配完成</span>，可导入 ${result.uniqueCount} 首。网易云会按输入顺序显示。</div>
    <div>未匹配的歌曲会留在下方，导入时不会强行加入错误结果。</div>
  `;

  if (!result.unmatched.length) {
    unmatchedList.className = "list muted";
    unmatchedList.textContent = "全部匹配成功";
  } else {
    unmatchedList.className = "list";
    unmatchedList.innerHTML = result.unmatched
      .map(
        (item) => `
          <div class="item">
            <strong>${escapeHtml(item.song)} - ${escapeHtml(item.artist)}</strong>
            <span>${escapeHtml(item.reason || "结果不够可靠")}</span>
          </div>
        `,
      )
      .join("");
  }
  importBtn.disabled = false;
}

function renderImport(result) {
  const isAppendCheck = result.orderScope === "new_tracks_at_top";
  const okText = isAppendCheck ? "新增歌曲顺序一致，位于歌单顶部" : "和输入顺序一致";
  const badText = isAppendCheck ? "新增歌曲顺序需要复查" : "需要复查";
  const addedCount = result.added ?? result.trackCount;

  resultBlock.classList.remove("empty");
  resultBlock.innerHTML = `
    <div><span class="ok">导入完成</span>：${escapeHtml(result.playlistName)}，当前 ${result.trackCount} 首。</div>
    <div>顺序核对：${result.orderMatches ? `<span class="ok">${okText}</span>` : `<span class="bad">${badText}</span>`}</div>
  `;

  verifyList.className = "list";
  verifyList.innerHTML = `
    <div class="item"><strong>歌单 ID</strong><span>${result.playlistId}</span></div>
    <div class="item"><strong>本次写入</strong><span>${addedCount}</span></div>
    <div class="item"><strong>当前总数</strong><span>${result.trackCount}</span></div>
    <div class="item"><strong>开头几首</strong><span>${result.first.map((t) => `${t.name} - ${t.artists}`).join(" / ")}</span></div>
    <div class="item"><strong>末尾几首</strong><span>${result.last.map((t) => `${t.name} - ${t.artists}`).join(" / ")}</span></div>
  `;
}

function currentOrderedIds() {
  return (analysisResult?.orderedIds || []).filter((id) => Number.isFinite(Number(id))).map(Number);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function startAnalyze() {
  analysisJobId = null;
  analysisResult = null;
  importBtn.disabled = true;

  if (inputMode === "excel") {
    const file = fileInput.files?.[0];
    if (!file) throw new Error("请先选择 Excel 文件。");
    setProgress("读取文件", 2);
    const fileData = await readFileAsDataURL(file);
    return postJson("/api/analyze", { filename: file.name, fileData });
  }

  const text = pasteText.value.trim();
  if (!text) throw new Error("请先粘贴歌曲文本。");
  setProgress("读取粘贴内容", 2);
  return postJson("/api/analyze-text", { text, mode: pasteMode.value });
}

excelTab.addEventListener("click", () => setInputMode("excel"));
pasteTab.addEventListener("click", () => setInputMode("paste"));

analyzeBtn.addEventListener("click", async () => {
  try {
    setBusy(true);
    const { jobId } = await startAnalyze();
    analysisJobId = jobId;
    const result = await pollJob(jobId);
    renderAnalysis(result);
  } catch (error) {
    resultBlock.classList.remove("empty");
    resultBlock.innerHTML = `<span class="bad">${escapeHtml(error.message)}</span>`;
  } finally {
    setBusy(false);
  }
});

importBtn.addEventListener("click", async () => {
  if (!analysisJobId) return;
  try {
    setBusy(true);
    setProgress("准备导入", 1);
    const { jobId } = await postJson("/api/import", {
      analysisJobId,
      playlistName: playlistName.value || "Imported Playlist",
      replace: replaceToggle.checked,
      orderedIds: currentOrderedIds(),
    });
    const result = await pollJob(jobId);
    renderImport(result);
  } catch (error) {
    resultBlock.classList.remove("empty");
    resultBlock.innerHTML = `<span class="bad">${escapeHtml(error.message)}</span>`;
  } finally {
    setBusy(false);
  }
});
