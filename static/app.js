// LeadLens front end. Plain JavaScript, no frameworks.
// Talks to the Python API with fetch() and builds the page from the JSON.

const fileInput = document.getElementById("file");
const importButton = document.getElementById("import-button");
const report = document.getElementById("report");
const searchForm = document.getElementById("search-form");
const queryInput = document.getElementById("query");
const message = document.getElementById("message");
const results = document.getElementById("results");
const count = document.getElementById("count");
const clearButton = document.getElementById("clear-button");

// Make an element with text. textContent (never innerHTML) means a lead
// whose name contains HTML is shown as text instead of being run.
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function scoreCell(score) {
  const cell = el("td", undefined, "score");
  if (score === undefined) return cell;
  const percent = Math.max(0, Math.min(100, Math.round(score * 100)));
  cell.append(el("div", percent + "%"));
  const bar = el("div", undefined, "bar");
  const fill = el("span");
  fill.style.width = percent + "%";
  bar.append(fill);
  cell.append(bar);
  return cell;
}

function showLeads(leads) {
  results.replaceChildren(...leads.map((lead) => {
    const row = el("tr");
    row.append(
      scoreCell(lead.score),
      el("td", lead.name),
      el("td", lead.title),
      el("td", lead.company),
      el("td", lead.industry),
      el("td", lead.email),
    );
    return row;
  }));
}

function showReport(summary) {
  const items = [
    ["kept", "added", summary.kept],
    ["dropped", "duplicates removed", summary.duplicates],
    ["dropped", "invalid emails", summary.invalid_email],
    ["dropped", "missing names", summary.missing_name],
  ];
  report.replaceChildren(...items.map(([kind, label, value]) => {
    const box = el("div", undefined, kind);
    box.append(el("b", String(value)), document.createTextNode(label));
    return box;
  }));
  report.hidden = false;
}

async function loadAll() {
  const leads = await fetch("/leads?limit=200").then((r) => r.json());
  showLeads(leads);
  count.textContent = leads.length === 200 ? "Showing first 200 leads" : leads.length + " leads";
  message.textContent = leads.length ? "" : "No leads yet. Import sample_leads.csv to try it.";
}

importButton.addEventListener("click", async () => {
  const file = fileInput.files[0];
  if (!file) {
    message.textContent = "Choose a CSV file first.";
    return;
  }
  importButton.disabled = true;
  importButton.textContent = "Working...";
  try {
    const response = await fetch("/import", {
      method: "POST",
      headers: { "Content-Type": "text/csv" },
      body: await file.text(),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Import failed.");
    showReport(data);
    await loadAll();
  } catch (error) {
    message.textContent = error.message;
  } finally {
    importButton.disabled = false;
    importButton.textContent = "Import and clean";
  }
});

searchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = queryInput.value.trim();
  if (!query) {
    await loadAll();
    return;
  }
  const response = await fetch("/search?limit=15&q=" + encodeURIComponent(query));
  const data = await response.json();
  if (!response.ok) {
    message.textContent = data.detail || "Search failed.";
    return;
  }
  showLeads(data);
  message.textContent = data.length ? "Best matches for \"" + query + "\"" : "Nothing to search yet.";
});

clearButton.addEventListener("click", async () => {
  await fetch("/leads", { method: "DELETE" });
  report.hidden = true;
  await loadAll();
});

loadAll();
